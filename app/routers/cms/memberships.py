"""
CMS Memberships Router - Admin management of memberships
"""
import logging
from datetime import datetime, date
from typing import Optional

from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel

from app.db import get_db_connection
from app.middleware import verify_bearer_token, check_permission, require_branch_id
from app.tasks.membership_ops import compute_unfreeze_days, set_auto_renew, unfreeze_membership_row

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/memberships", tags=["CMS - Memberships"])


# ============== Request/Response Models ==============

class FreezeMembershipRequest(BaseModel):
    freeze_until: date
    reason: Optional[str] = None


class CancelMembershipRequest(BaseModel):
    reason: Optional[str] = None


# ============== Helper Functions ==============

# Batas default total hari freeze per membership (override lewat settings `max_freeze_days`)
DEFAULT_MAX_FREEZE_DAYS = 30


def cancel_membership_class_bookings(cursor, membership_id: int, reason: str,
                                     until_date: Optional[date] = None,
                                     refund_quota: bool = False) -> tuple:
    """
    Batalkan booking kelas 'booked' yang memakai membership ini dan belum dimulai
    (class_date + start_time >= sekarang). Jika until_date diisi, hanya booking dengan
    class_date < until_date (periode freeze). Jika refund_quota, class_remaining
    dikembalikan (membership akan aktif lagi setelah freeze).
    Return (jumlah booking dibatalkan, set {(schedule_id, class_date)}).

    Lock order: caller sudah memegang lock baris membership. Di sini hanya baris
    class_bookings yang di-lock (FOR UPDATE OF cb) — class_schedules TIDAK di-lock,
    karena booking mengunci class_schedules dulu baru membership (schedule ->
    entitlement). Promosi waitlist (yang mengunci schedule) WAJIB dijalankan setelah
    commit lewat promote_sessions_after_commit.
    """
    now = datetime.now()
    params = [membership_id, now]
    until_sql = ""
    if until_date:
        until_sql = "AND cb.class_date < %s"
        params.append(until_date)
    cursor.execute(
        f"""
        SELECT cb.id, cb.schedule_id, cb.class_date FROM class_bookings cb
        JOIN class_schedules cs ON cs.id = cb.schedule_id
        WHERE cb.membership_id = %s AND cb.access_type = 'membership'
          AND cb.status = 'booked'
          AND TIMESTAMP(cb.class_date, cs.start_time) >= %s
          {until_sql}
        FOR UPDATE OF cb
        """,
        params,
    )
    rows = cursor.fetchall()
    cancelled = 0
    sessions = set()
    for r in rows:
        cursor.execute(
            """
            UPDATE class_bookings
            SET status = 'cancelled', cancelled_at = %s, cancellation_reason = %s, updated_at = %s
            WHERE id = %s AND status = 'booked'
            """,
            (now, reason[:255], now, r["id"]),
        )
        if cursor.rowcount == 1:
            cancelled += 1
            sessions.add((r["schedule_id"], r["class_date"]))
    if refund_quota and cancelled:
        cursor.execute(
            """
            UPDATE member_memberships SET class_remaining = class_remaining + %s
            WHERE id = %s AND class_remaining IS NOT NULL
            """,
            (cancelled, membership_id),
        )
    return cancelled, sessions


def promote_sessions_waitlist(conn, cursor, sessions) -> dict:
    """Promosikan waitlist untuk tiap (schedule_id, class_date) di transaksi caller
    (caller yang commit). Dipanggil SETELAH transaksi utama (pembatalan/freeze/refund)
    di-commit, di transaksi tersendiri.

    - Error lock MySQL (1213 deadlock / 1205 lock wait timeout) DI-RAISE ULANG supaya
      caller bisa rollback + retry (transaksi sudah tidak utuh).
    - Error lain hanya dicatat; perubahan sesi yang gagal di-rollback ke savepoint
      sehingga tidak ada promosi setengah jadi.
    Return {"promoted": n, "failed": n} (dulu None; caller lama boleh mengabaikannya).
    """
    from app.routers.member.classes import promote_waitlist, is_retryable_lock_error

    summary = {"promoted": 0, "failed": 0}
    # Urutan tetap (schedule_id, class_date) agar dua proses tidak saling mengunci silang
    for schedule_id, class_date in sorted(sessions):
        cursor.execute("SAVEPOINT wl_sessions")
        try:
            res = promote_waitlist(conn, cursor, schedule_id, class_date)
            cursor.execute("RELEASE SAVEPOINT wl_sessions")
            summary["promoted"] += len(res.get("promoted", []))
        except Exception as e:  # noqa: BLE001
            if is_retryable_lock_error(e):
                raise
            try:
                cursor.execute("ROLLBACK TO SAVEPOINT wl_sessions")
            except Exception:  # noqa: BLE001
                # Transaksi sudah tidak bisa dipulihkan -> biarkan caller rollback
                raise e
            summary["failed"] += 1
            logger.warning(f"Promosi waitlist gagal (schedule {schedule_id}, {class_date}): {e}")
    return summary


def promote_sessions_after_commit(conn, cursor, sessions, context: str) -> dict:
    """Promosi waitlist setelah transaksi utama di-commit: satu transaksi per sesi,
    retry saat deadlock/lock timeout. Kegagalan TIDAK membatalkan aksi utama
    (sudah commit), hanya dicatat di log."""
    from app.routers.member.classes import is_retryable_lock_error

    summary = {"promoted": 0, "failed": 0}
    for session in sorted(sessions):
        for attempt in range(3):
            try:
                res = promote_sessions_waitlist(conn, cursor, {session})
                conn.commit()
                summary["promoted"] += res["promoted"]
                summary["failed"] += res["failed"]
                break
            except Exception as e:  # noqa: BLE001
                try:
                    conn.rollback()
                except Exception:  # noqa: BLE001
                    pass
                if attempt < 2 and is_retryable_lock_error(e):
                    continue
                summary["failed"] += 1
                logger.error(
                    f"Promosi waitlist setelah {context} gagal (sesi {session}): {e}", exc_info=True,
                )
                break
    return summary


def run_with_lock_retry(conn, fn, attempts: int = 3):
    """Jalankan fn() (berisi transaksi utama + commit); rollback + ulangi saat deadlock /
    lock wait timeout (mis. member membatalkan booking bersamaan dengan freeze)."""
    from app.routers.member.classes import is_retryable_lock_error

    for attempt in range(attempts):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            if attempt < attempts - 1 and is_retryable_lock_error(e):
                conn.rollback()
                continue
            raise


# ============== Endpoints ==============

@router.get("")
def get_all_memberships(
    user_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    auth: dict = Depends(verify_bearer_token),
):
    """Get all memberships with filters"""
    check_permission(auth, "member.view")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        where_clauses = []
        params = []

        if user_id:
            where_clauses.append("mm.user_id = %s")
            params.append(user_id)

        if status_filter:
            where_clauses.append("mm.status = %s")
            params.append(status_filter)

        if search:
            where_clauses.append("(u.name LIKE %s OR u.email LIKE %s OR mm.membership_code LIKE %s)")
            search_term = f"%{search}%"
            params.extend([search_term, search_term, search_term])

        where_sql = " WHERE " + " AND ".join(where_clauses) if where_clauses else ""

        # Count total
        cursor.execute(
            f"""
            SELECT COUNT(*) as total
            FROM member_memberships mm
            JOIN users u ON mm.user_id = u.id
            {where_sql}
            """,
            params
        )
        total = cursor.fetchone()["total"]

        # Get data
        offset = (page - 1) * limit
        cursor.execute(
            f"""
            SELECT mm.*, mp.name as package_name, mp.package_type, mp.price,
                   mp.include_classes, mp.class_quota, mp.duration_days,
                   u.name as member_name, u.email as member_email, u.phone as member_phone,
                   (SELECT COUNT(*) FROM class_bookings cb
                    WHERE cb.membership_id = mm.id
                    AND cb.status IN ('booked', 'attended')) as classes_used
            FROM member_memberships mm
            JOIN membership_packages mp ON mm.package_id = mp.id
            JOIN users u ON mm.user_id = u.id
            {where_sql}
            ORDER BY mm.created_at DESC
            LIMIT %s OFFSET %s
            """,
            params + [limit, offset],
        )
        memberships = cursor.fetchall()

        for m in memberships:
            m["price"] = float(m["price"]) if m.get("price") else 0
            # Calculate remaining days
            if m.get("end_date") and m["status"] == "active":
                remaining_days = (m["end_date"] - date.today()).days
                m["remaining_days"] = max(0, remaining_days)
            else:
                m["remaining_days"] = None

        return {
            "success": True,
            "data": memberships,
            "pagination": {
                "page": page,
                "limit": limit,
                "total": total,
                "total_pages": (total + limit - 1) // limit,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting memberships: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_MEMBERSHIPS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/{membership_id}")
def get_membership_detail(
    membership_id: int,
    auth: dict = Depends(verify_bearer_token),
):
    """Get membership detail"""
    check_permission(auth, "member.view")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT mm.*, mp.name as package_name, mp.package_type, mp.price,
                   mp.duration_days, mp.visit_quota, mp.include_classes, mp.facilities,
                   u.name as member_name, u.email as member_email, u.phone as member_phone
            FROM member_memberships mm
            JOIN membership_packages mp ON mm.package_id = mp.id
            JOIN users u ON mm.user_id = u.id
            WHERE mm.id = %s
            """,
            (membership_id,),
        )
        membership = cursor.fetchone()

        if not membership:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "MEMBERSHIP_NOT_FOUND", "message": "Membership tidak ditemukan"},
            )

        membership["price"] = float(membership["price"]) if membership.get("price") else 0

        if membership.get("facilities"):
            import json
            membership["facilities"] = json.loads(membership["facilities"]) if isinstance(membership["facilities"], str) else membership["facilities"]

        # Get transaction history
        cursor.execute(
            """
            SELECT t.id, t.transaction_code, t.grand_total, t.payment_method,
                   t.payment_status, t.created_at
            FROM transactions t
            JOIN transaction_items ti ON t.id = ti.transaction_id
            WHERE ti.item_type = 'membership' AND ti.item_id = %s
            ORDER BY t.created_at DESC
            """,
            (membership["package_id"],),
        )
        transactions = cursor.fetchall()
        for t in transactions:
            t["grand_total"] = float(t["grand_total"]) if t.get("grand_total") else 0

        membership["transactions"] = transactions

        return {
            "success": True,
            "data": membership,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting membership detail: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_MEMBERSHIP_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("", deprecated=True)
def create_membership(auth: dict = Depends(verify_bearer_token)):
    """Legacy endpoint (dihapus): dulu langsung membuat transaksi `paid` + membership
    `active` tanpa approval/PIN. Penjualan membership oleh staff wajib lewat checkout
    POS (POST /api/cms/transactions/checkout)."""
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail={
            "error_code": "ENDPOINT_REMOVED",
            "message": "Penjualan membership dilakukan melalui checkout POS (menu Transaksi)",
            "redirect": "/api/cms/transactions/checkout",
        },
    )


class AutoRenewRequest(BaseModel):
    enabled: bool


@router.put("/{membership_id}/auto-renew")
def update_auto_renew(membership_id: int, request: AutoRenewRequest, auth: dict = Depends(verify_bearer_token)):
    """Staff menyalakan / mematikan perpanjangan otomatis membership member."""
    check_permission(auth, "member.update")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        data = set_auto_renew(cursor, membership_id, request.enabled)
        conn.commit()
        return {
            "success": True,
            "message": "Auto renew dinyalakan" if request.enabled else "Auto renew dimatikan",
            "data": data,
        }
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error updating auto renew: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "AUTO_RENEW_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/{membership_id}/freeze")
def freeze_membership(
    membership_id: int,
    request: FreezeMembershipRequest,
    auth: dict = Depends(verify_bearer_token)
):
    """Freeze a membership (dibatasi setting `max_freeze_days`, kumulatif per membership)"""
    check_permission(auth, "member.update")
    from app.routers.member.classes import get_int_setting

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        today = date.today()
        if request.freeze_until <= today:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"error_code": "INVALID_DATE", "message": "Tanggal akhir freeze harus setelah hari ini"},
            )
        # Durasi freeze = frozen_until - tanggal frozen_at (sama dengan hitungan unfreeze)
        requested_days = (request.freeze_until - today).days

        def _freeze():
            # Check membership (lock)
            cursor.execute(
                "SELECT * FROM member_memberships WHERE id = %s AND status = 'active' FOR UPDATE",
                (membership_id,),
            )
            membership = cursor.fetchone()

            if not membership:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={"error_code": "MEMBERSHIP_NOT_FOUND", "message": "Membership aktif tidak ditemukan"},
                )

            if membership["start_date"] > today:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"error_code": "MEMBERSHIP_NOT_STARTED", "message": "Membership belum dimulai, tidak bisa dibekukan"},
                )
            if membership["end_date"] and membership["end_date"] < today:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"error_code": "MEMBERSHIP_ENDED", "message": "Membership sudah berakhir"},
                )
            # Freeze melewati masa aktif membuat antrian membership berikutnya
            # mulai berlaku saat "dibekukan" lalu ikut tergeser saat unfreeze
            if membership["end_date"] and request.freeze_until > membership["end_date"]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "error_code": "FREEZE_BEYOND_END",
                        "message": "Tanggal akhir freeze tidak boleh melewati masa aktif membership "
                                   f"({membership['end_date'].strftime('%d-%m-%Y')})",
                    },
                )

            # Batas freeze kumulatif per membership (<= 0 = tanpa batas)
            max_days = get_int_setting(cursor, "max_freeze_days", DEFAULT_MAX_FREEZE_DAYS)
            used_days = int(membership.get("total_frozen_days") or 0)
            if max_days > 0:
                remaining_days = max(0, max_days - used_days)
                if requested_days > remaining_days:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail={
                            "error_code": "FREEZE_LIMIT_EXCEEDED",
                            "message": (
                                f"Durasi freeze {requested_days} hari melebihi batas. "
                                f"Sisa jatah freeze membership ini {remaining_days} hari "
                                f"(maksimal {max_days} hari per membership)."
                                if remaining_days > 0 else
                                f"Jatah freeze membership ini sudah habis "
                                f"(maksimal {max_days} hari per membership)."
                            ),
                            "max_freeze_days": max_days,
                            "used_days": used_days,
                            "remaining_days": remaining_days,
                        },
                    )

            # Freeze (guarded update). Jatah freeze langsung dipakai sebesar durasi yang
            # diminta; unfreeze lebih awal mengembalikan sisa hari yang tidak terpakai.
            now = datetime.now()
            cursor.execute(
                """
                UPDATE member_memberships
                SET status = 'frozen', frozen_at = %s, frozen_until = %s, freeze_reason = %s,
                    total_frozen_days = total_frozen_days + %s, updated_at = %s
                WHERE id = %s AND status = 'active'
                """,
                (now, request.freeze_until, request.reason, requested_days, now, membership_id),
            )
            if cursor.rowcount != 1:
                conn.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={"error_code": "MEMBERSHIP_CHANGED", "message": "Status membership berubah, silakan muat ulang"},
                )

            # Batalkan booking kelas (pakai membership ini) di dalam periode freeze; kuota kelas dikembalikan
            cancelled, sessions = cancel_membership_class_bookings(
                cursor, membership_id,
                reason=f"Membership dibekukan sampai {request.freeze_until.strftime('%d-%m-%Y')}",
                until_date=request.freeze_until,
                refund_quota=True,
            )
            conn.commit()
            return cancelled, sessions, max_days, used_days + requested_days

        cancelled_bookings, sessions, max_days, total_used = run_with_lock_retry(conn, _freeze)

        # Kursi yang lepas -> waitlist, SETELAH freeze ter-commit (transaksi terpisah)
        promotion = promote_sessions_after_commit(conn, cursor, sessions, "freeze membership")

        return {
            "success": True,
            "message": "Membership berhasil dibekukan",
            "data": {
                "frozen_until": str(request.freeze_until),
                "freeze_days": requested_days,
                "total_frozen_days": total_used,
                "remaining_freeze_days": max(0, max_days - total_used) if max_days > 0 else None,
                "cancelled_bookings": cancelled_bookings,
                "waitlist_promoted": promotion["promoted"],
            },
        }

    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error freezing membership: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "FREEZE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/{membership_id}/unfreeze")
def unfreeze_membership(membership_id: int, auth: dict = Depends(verify_bearer_token)):
    """Unfreeze a membership (selalu bisa, tidak dibatasi max_freeze_days)"""
    check_permission(auth, "member.update")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        def _unfreeze():
            # Check membership (lock)
            cursor.execute(
                "SELECT * FROM member_memberships WHERE id = %s AND status = 'frozen' FOR UPDATE",
                (membership_id,),
            )
            membership = cursor.fetchone()

            if not membership:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={"error_code": "MEMBERSHIP_NOT_FOUND", "message": "Membership frozen tidak ditemukan"},
                )

            # Perpanjangan = hari freeze aktual, dibatasi frozen_until - frozen_at
            today = date.today()
            res = unfreeze_membership_row(cursor, membership, today)
            if not res["updated"]:
                conn.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={"error_code": "MEMBERSHIP_CHANGED", "message": "Status membership berubah, silakan muat ulang"},
                )

            # Jatah freeze dipotong penuh saat freeze; unfreeze lebih awal mengembalikan
            # hari yang tidak terpakai (auto-unfreeze malam hari selalu memakai penuh,
            # jadi tidak perlu penyesuaian di job).
            booked_days = compute_unfreeze_days(membership, membership["frozen_until"]) \
                if membership.get("frozen_until") else res["frozen_days"]
            unused_days = max(0, booked_days - res["frozen_days"])
            if unused_days:
                cursor.execute(
                    """
                    UPDATE member_memberships
                    SET total_frozen_days = GREATEST(0, total_frozen_days - %s)
                    WHERE id = %s
                    """,
                    (unused_days, membership_id),
                )
            conn.commit()
            return res, unused_days

        res, unused_days = run_with_lock_retry(conn, _unfreeze)

        return {
            "success": True,
            "message": "Membership berhasil diaktifkan kembali",
            "data": {
                "new_end_date": str(res["new_end_date"]) if res["new_end_date"] else None,
                "frozen_days_added": res["frozen_days"],
                "freeze_days_returned": unused_days,
                "queued_memberships_shifted": res["shifted"],
            },
        }

    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error unfreezing membership: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "UNFREEZE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/{membership_id}/cancel")
def cancel_membership(
    membership_id: int,
    request: Optional[CancelMembershipRequest] = None,
    auth: dict = Depends(verify_bearer_token),
):
    """Cancel a membership (juga membatalkan booking kelas mendatang yang memakai membership ini)"""
    check_permission(auth, "member.update")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        reason = (request.reason.strip() if request and request.reason else "") or "Dibatalkan oleh admin"

        def _cancel():
            # Check membership (lock)
            cursor.execute(
                "SELECT * FROM member_memberships WHERE id = %s AND status IN ('active', 'frozen') FOR UPDATE",
                (membership_id,),
            )
            membership = cursor.fetchone()

            if not membership:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={"error_code": "MEMBERSHIP_NOT_FOUND", "message": "Membership tidak ditemukan"},
                )

            # Cancel (guarded update)
            cursor.execute(
                """
                UPDATE member_memberships
                SET status = 'cancelled', cancelled_at = %s, cancellation_reason = %s,
                    auto_renew = 0, updated_at = %s
                WHERE id = %s AND status IN ('active', 'frozen')
                """,
                (datetime.now(), reason[:255], datetime.now(), membership_id),
            )
            if cursor.rowcount != 1:
                conn.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={"error_code": "MEMBERSHIP_CHANGED", "message": "Status membership berubah, silakan muat ulang"},
                )

            # Batalkan booking kelas mendatang yang memakai membership ini (tanpa refund:
            # membership sudah tidak berlaku)
            result = cancel_membership_class_bookings(cursor, membership_id, reason="Membership dibatalkan")
            conn.commit()
            return result

        cancelled_bookings, sessions = run_with_lock_retry(conn, _cancel)

        # Kursi yang lepas -> waitlist, SETELAH pembatalan ter-commit (transaksi terpisah)
        promotion = promote_sessions_after_commit(conn, cursor, sessions, "pembatalan membership")

        return {
            "success": True,
            "message": "Membership berhasil dibatalkan",
            "data": {
                "cancelled_bookings": cancelled_bookings,
                "waitlist_promoted": promotion["promoted"],
            },
        }

    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error cancelling membership: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "CANCEL_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()
