"""
CMS Memberships Router - Admin management of memberships
"""
import logging
import uuid
from datetime import datetime, date, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel, Field

from app.db import get_db_connection
from app.middleware import verify_bearer_token, check_permission, require_branch_id
from app.tasks.membership_ops import unfreeze_membership_row

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/memberships", tags=["CMS - Memberships"])


# ============== Request/Response Models ==============

class FreezeMembershipRequest(BaseModel):
    freeze_until: date
    reason: Optional[str] = None


class CancelMembershipRequest(BaseModel):
    reason: Optional[str] = None


class CreateMembershipRequest(BaseModel):
    user_id: int
    package_id: int
    payment_method: str = Field(..., pattern=r"^(cash|transfer|qris|card|ewallet)$")
    auto_renew: bool = False
    notes: Optional[str] = None


# ============== Helper Functions ==============

def generate_membership_code():
    """Generate unique membership code"""
    return f"MBR-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


def generate_transaction_code(branch_code: str = ""):
    """Generate unique transaction code with branch code"""
    prefix = f"TRX-{branch_code}-" if branch_code else "TRX-"
    return f"{prefix}{datetime.now().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:4].upper()}"


def cancel_membership_class_bookings(cursor, membership_id: int, reason: str,
                                     until_date: Optional[date] = None, refund_quota: bool = False) -> int:
    """
    Batalkan booking kelas 'booked' yang memakai membership ini dan belum dimulai
    (class_date + start_time >= sekarang). Jika until_date diisi, hanya booking dengan
    class_date < until_date (periode freeze). Jika refund_quota, class_remaining
    dikembalikan (membership akan aktif lagi setelah freeze). Return jumlah booking.
    """
    now = datetime.now()
    params = [membership_id, now]
    until_sql = ""
    if until_date:
        until_sql = "AND cb.class_date < %s"
        params.append(until_date)
    cursor.execute(
        f"""
        SELECT cb.id FROM class_bookings cb
        JOIN class_schedules cs ON cs.id = cb.schedule_id
        WHERE cb.membership_id = %s AND cb.access_type = 'membership'
          AND cb.status = 'booked'
          AND TIMESTAMP(cb.class_date, cs.start_time) >= %s
          {until_sql}
        FOR UPDATE
        """,
        params,
    )
    ids = [r["id"] for r in cursor.fetchall()]
    cancelled = 0
    for bid in ids:
        cursor.execute(
            """
            UPDATE class_bookings
            SET status = 'cancelled', cancelled_at = %s, cancellation_reason = %s, updated_at = %s
            WHERE id = %s AND status = 'booked'
            """,
            (now, reason[:255], now, bid),
        )
        cancelled += cursor.rowcount
    if refund_quota and cancelled:
        cursor.execute(
            """
            UPDATE member_memberships SET class_remaining = class_remaining + %s
            WHERE id = %s AND class_remaining IS NOT NULL
            """,
            (cancelled, membership_id),
        )
    return cancelled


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
                   mp.include_classes, mp.class_quota,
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


@router.post("")
def create_membership(
    request: CreateMembershipRequest,
    auth: dict = Depends(verify_bearer_token),
    branch_id: int = Depends(require_branch_id),
):
    """Create membership for a user (admin). Requires branch context for transaction."""
    check_permission(auth, "member.create")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Check user exists
        cursor.execute("SELECT id, name FROM users WHERE id = %s AND is_active = 1", (request.user_id,))
        user = cursor.fetchone()
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "USER_NOT_FOUND", "message": "User tidak ditemukan"},
            )

        # Get package details
        cursor.execute(
            "SELECT * FROM membership_packages WHERE id = %s AND is_active = 1",
            (request.package_id,),
        )
        package = cursor.fetchone()

        if not package:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "PACKAGE_NOT_FOUND", "message": "Paket tidak ditemukan"},
            )

        # Decision #2: jika user masih punya membership aktif/frozen, membership baru
        # TIDAK diblokir tetapi diperpanjang — mulai sehari setelah end_date terakhir.
        # Lock baris membership user agar dua pembuatan bersamaan tidak overlap.
        cursor.execute(
            """
            SELECT id, end_date FROM member_memberships
            WHERE user_id = %s AND status IN ('active', 'frozen')
            FOR UPDATE
            """,
            (request.user_id,),
        )
        existing_end_dates = [r["end_date"] for r in cursor.fetchall() if r["end_date"]]
        latest_end = max(existing_end_dates) if existing_end_dates else None
        is_extension = bool(latest_end and latest_end >= date.today())

        # Get tax settings
        cursor.execute("SELECT `key`, `value` FROM settings WHERE `key` IN ('tax_enabled', 'tax_percentage')")
        settings = {row["key"]: row["value"] for row in cursor.fetchall()}
        tax_enabled = settings.get("tax_enabled", "false") == "true"
        tax_percentage = float(settings.get("tax_percentage", "0"))

        # Calculate pricing
        subtotal = float(package["price"])
        tax_amount = subtotal * (tax_percentage / 100) if tax_enabled else 0
        grand_total = subtotal + tax_amount

        # Get branch code for transaction code
        cursor.execute("SELECT code FROM branches WHERE id = %s", (branch_id,))
        branch_row = cursor.fetchone()
        branch_code = branch_row["code"] if branch_row else ""

        # Create transaction
        transaction_code = generate_transaction_code(branch_code)
        cursor.execute(
            """
            INSERT INTO transactions
            (branch_id, transaction_code, user_id, staff_id, subtotal, subtotal_after_discount,
             tax_percentage, tax_amount, grand_total, payment_method, payment_status,
             paid_amount, paid_at, notes, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                branch_id,
                transaction_code,
                request.user_id,
                auth["user_id"],  # staff
                subtotal,
                subtotal,
                tax_percentage if tax_enabled else 0,
                tax_amount,
                grand_total,
                request.payment_method,
                "paid",
                grand_total,
                datetime.now(),
                request.notes,
                datetime.now(),
            ),
        )
        transaction_id = cursor.lastrowid

        # Create transaction item
        cursor.execute(
            """
            INSERT INTO transaction_items
            (transaction_id, item_type, item_id, item_name, quantity, unit_price, subtotal, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                transaction_id,
                "membership",
                package["id"],
                package["name"],
                1,
                subtotal,
                subtotal,
                datetime.now(),
            ),
        )

        # Calculate dates (extend: mulai sehari setelah membership terakhir berakhir)
        start_date = latest_end + timedelta(days=1) if is_extension else date.today()
        end_date = None
        visit_remaining = None

        if package["package_type"] == "visit":
            visit_remaining = package["visit_quota"]
        else:
            end_date = start_date + timedelta(days=package["duration_days"])

        # Create membership
        membership_code = generate_membership_code()
        cursor.execute(
            """
            INSERT INTO member_memberships
            (user_id, package_id, transaction_id, membership_code, start_date, end_date,
             visit_remaining, class_remaining, status, auto_renew, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                request.user_id,
                package["id"],
                transaction_id,
                membership_code,
                start_date,
                end_date,
                visit_remaining,
                package["class_quota"],
                "active",
                1 if request.auto_renew else 0,
                datetime.now(),
            ),
        )
        membership_id = cursor.lastrowid

        conn.commit()

        return {
            "success": True,
            "message": (
                f"Membership berhasil dibuat untuk {user['name']} "
                f"(perpanjangan, mulai {start_date.strftime('%d-%m-%Y')})"
                if is_extension else f"Membership berhasil dibuat untuk {user['name']}"
            ),
            "data": {
                "is_extension": is_extension,
                "membership_id": membership_id,
                "membership_code": membership_code,
                "transaction_id": transaction_id,
                "transaction_code": transaction_code,
                "package_name": package["name"],
                "start_date": str(start_date),
                "end_date": str(end_date) if end_date else None,
                "visit_remaining": visit_remaining,
                "total_paid": grand_total,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error creating membership: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "CREATE_MEMBERSHIP_FAILED", "message": str(e)},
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
    """Freeze a membership"""
    check_permission(auth, "member.update")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        today = date.today()
        if request.freeze_until <= today:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"error_code": "INVALID_DATE", "message": "Tanggal akhir freeze harus setelah hari ini"},
            )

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

        # Freeze (guarded update)
        cursor.execute(
            """
            UPDATE member_memberships
            SET status = 'frozen', frozen_at = %s, frozen_until = %s, freeze_reason = %s, updated_at = %s
            WHERE id = %s AND status = 'active'
            """,
            (datetime.now(), request.freeze_until, request.reason, datetime.now(), membership_id),
        )
        if cursor.rowcount != 1:
            conn.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"error_code": "MEMBERSHIP_CHANGED", "message": "Status membership berubah, silakan muat ulang"},
            )

        # Batalkan booking kelas (pakai membership ini) di dalam periode freeze; kuota kelas dikembalikan
        cancelled_bookings = cancel_membership_class_bookings(
            cursor, membership_id,
            reason=f"Membership dibekukan sampai {request.freeze_until.strftime('%d-%m-%Y')}",
            until_date=request.freeze_until,
            refund_quota=True,
        )
        conn.commit()

        return {
            "success": True,
            "message": "Membership berhasil dibekukan",
            "data": {
                "frozen_until": str(request.freeze_until),
                "cancelled_bookings": cancelled_bookings,
            },
        }

    except HTTPException:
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
    """Unfreeze a membership"""
    check_permission(auth, "member.update")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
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
        res = unfreeze_membership_row(cursor, membership, date.today())
        if not res["updated"]:
            conn.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"error_code": "MEMBERSHIP_CHANGED", "message": "Status membership berubah, silakan muat ulang"},
            )
        frozen_days = res["frozen_days"]
        new_end_date = res["new_end_date"]
        conn.commit()

        return {
            "success": True,
            "message": "Membership berhasil diaktifkan kembali",
            "data": {
                "new_end_date": str(new_end_date) if new_end_date else None,
                "frozen_days_added": frozen_days,
                "queued_memberships_shifted": res["shifted"],
            },
        }

    except HTTPException:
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
        # Check membership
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

        reason = (request.reason.strip() if request and request.reason else "") or "Dibatalkan oleh admin"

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
        cancelled_bookings = cancel_membership_class_bookings(
            cursor, membership_id, reason="Membership dibatalkan",
        )
        conn.commit()

        return {
            "success": True,
            "message": "Membership berhasil dibatalkan",
            "data": {"cancelled_bookings": cancelled_bookings},
        }

    except HTTPException:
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
