"""
Tanggal Tutup Cabang - libur / tutup sementara (branch_id NULL = semua cabang).

Saat dibuat / diubah: setiap sesi kelas di rentang tsb ditandai dibatalkan
(class_session_cancellations, alasan "Cabang tutup: ..."), booking kelas & PT
yang sudah ada dibatalkan + kuota dikembalikan + member diberi notifikasi,
waitlist diakhiri. Check-in & booking baru ditolak oleh app.services.branch_closure.
"""
import logging
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.db import get_db_connection
from app.middleware import check_permission, verify_bearer_token
from app.routers.cms.memberships import run_with_lock_retry
from app.routers.member.classes import cancel_and_refund_bookings, expire_waitlist
from app.services.branch_closure import closed_reason, fmt_range, lock_branches_for_closure
from app.services.pt_service import cancel_pt_booking
from app.utils.branch_scope import branch_forbidden, ensure_branch_access, get_allowed_branches

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/branches/closures", tags=["CMS - Branch Closures"])

MAX_DAYS = 90


class ClosureRequest(BaseModel):
    branch_id: Optional[int] = None  # None = semua cabang
    start_date: date
    end_date: date
    reason: str = Field(..., min_length=1, max_length=150)


def _http(code: str, message: str, http_status: int = status.HTTP_400_BAD_REQUEST):
    return HTTPException(status_code=http_status, detail={"error_code": code, "message": message})


def _validate(cursor, auth: dict, req: ClosureRequest) -> None:
    if req.end_date < req.start_date:
        raise _http("INVALID_RANGE", "Tanggal selesai harus sama atau setelah tanggal mulai")
    if (req.end_date - req.start_date).days + 1 > MAX_DAYS:
        raise _http("RANGE_TOO_LONG", f"Maksimal {MAX_DAYS} hari per tanggal tutup")
    if req.end_date < date.today():
        raise _http("PAST_DATE", "Tanggal tutup sudah lewat")
    if req.branch_id is None:
        # Semua cabang hanya untuk user yang tidak dibatasi cabang
        if get_allowed_branches(cursor, auth) is not None:
            raise branch_forbidden()
    else:
        cursor.execute("SELECT id FROM branches WHERE id = %s", (req.branch_id,))
        if not cursor.fetchone():
            raise _http("BRANCH_NOT_FOUND", "Cabang tidak ditemukan", status.HTTP_404_NOT_FOUND)
        ensure_branch_access(cursor, auth, req.branch_id)


def _ensure_closure_access(cursor, auth: dict, closure: dict) -> None:
    if closure["branch_id"] is None:
        if get_allowed_branches(cursor, auth) is not None:
            raise branch_forbidden()
    else:
        ensure_branch_access(cursor, auth, closure["branch_id"])


def _branch_where(branch_id: Optional[int], col: str) -> tuple:
    return ("", []) if branch_id is None else (f" AND {col} = %s", [branch_id])


def _future_range(start: date, end: date) -> Optional[tuple]:
    """Bagian rentang yang belum lewat (hari ini ke depan)."""
    start = max(start, date.today())
    return (start, end) if start <= end else None


def _affected(cursor, branch_id: Optional[int], start: date, end: date) -> dict:
    """Jumlah booking aktif (kelas & PT) di rentang tsb."""
    rng = _future_range(start, end)
    if not rng:
        return {"class_bookings": 0, "pt_bookings": 0}
    w_cls, p_cls = _branch_where(branch_id, "cs.branch_id")
    cursor.execute(
        f"""
        SELECT COUNT(*) AS n FROM class_bookings cb
        JOIN class_schedules cs ON cs.id = cb.schedule_id
        WHERE cb.status = 'booked' AND cb.class_date BETWEEN %s AND %s{w_cls}
        """,
        [rng[0], rng[1]] + p_cls,
    )
    n_class = cursor.fetchone()["n"]
    w_pt, p_pt = _branch_where(branch_id, "branch_id")
    cursor.execute(
        f"""
        SELECT COUNT(*) AS n FROM pt_bookings
        WHERE status = 'booked' AND booking_date BETWEEN %s AND %s{w_pt}
        """,
        [rng[0], rng[1]] + p_pt,
    )
    return {"class_bookings": n_class, "pt_bookings": cursor.fetchone()["n"]}


def _apply(cursor, closure: dict, actor_id: int) -> dict:
    """Tutup sesi kelas + batalkan booking kelas & PT di rentang tanggal tutup."""
    rng = _future_range(closure["start_date"], closure["end_date"])
    if not rng:
        return {"class_bookings": 0, "pt_bookings": 0}
    reason = closed_reason(closure)
    branch_id = closure["branch_id"]

    w_cls, p_cls = _branch_where(branch_id, "cs.branch_id")
    cursor.execute(
        f"""
        SELECT cs.id, cs.branch_id, cs.day_of_week, cs.start_time, ct.name AS class_name
        FROM class_schedules cs JOIN class_types ct ON ct.id = cs.class_type_id
        WHERE cs.is_active = 1{w_cls}
        """,
        p_cls,
    )
    schedules = cursor.fetchall()

    n_class = 0
    d = rng[0]
    while d <= rng[1]:
        dow = (d.weekday() + 1) % 7  # 0 = Minggu (konvensi class_schedules)
        for s in (s for s in schedules if s["day_of_week"] == dow):
            cursor.execute(
                """
                SELECT id, user_id, schedule_id, class_date, access_type, membership_id, class_pass_id
                FROM class_bookings
                WHERE schedule_id = %s AND class_date = %s AND status = 'booked'
                FOR UPDATE
                """,
                (s["id"], d),
            )
            cancelled = cancel_and_refund_bookings(cursor, cursor.fetchall(), reason)
            n_class += cancelled
            expire_waitlist(
                cursor, s["id"], d, reason, notify=True, class_name=s["class_name"],
                start_time=s["start_time"], branch_id=s["branch_id"],
            )
            cursor.execute(
                """
                INSERT INTO class_session_cancellations
                (schedule_id, class_date, reason, cancelled_by, cancelled_bookings, created_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE cancelled_bookings = cancelled_bookings + VALUES(cancelled_bookings)
                """,
                # Sesi yang sudah dibatalkan staff tetap memakai alasan staff
                # (tidak ikut dibuka lagi saat tanggal tutup dihapus)
                (s["id"], d, reason, actor_id, cancelled, datetime.now()),
            )
        d += timedelta(days=1)

    w_pt, p_pt = _branch_where(branch_id, "branch_id")
    cursor.execute(
        f"""
        SELECT id FROM pt_bookings
        WHERE status = 'booked' AND booking_date BETWEEN %s AND %s{w_pt}
        """,
        [rng[0], rng[1]] + p_pt,
    )
    n_pt = sum(
        1 for r in cursor.fetchall()
        if cancel_pt_booking(cursor, r["id"], reason=reason, refund=True, cancelled_by="staff")
    )
    return {"class_bookings": n_class, "pt_bookings": n_pt}


def _release(cursor, closure: dict) -> None:
    """Buka kembali sesi kelas yang ditutup oleh tanggal tutup ini (booking yang
    sudah dibatalkan tetap batal)."""
    w, p = _branch_where(closure["branch_id"], "cs.branch_id")
    cursor.execute(
        f"""
        DELETE scx FROM class_session_cancellations scx
        JOIN class_schedules cs ON cs.id = scx.schedule_id
        WHERE scx.class_date BETWEEN %s AND %s AND scx.reason = %s{w}
        """,
        [closure["start_date"], closure["end_date"], closed_reason(closure)] + p,
    )


def _get(cursor, closure_id: int) -> dict:
    cursor.execute("SELECT * FROM branch_closures WHERE id = %s FOR UPDATE", (closure_id,))
    row = cursor.fetchone()
    if not row:
        raise _http("CLOSURE_NOT_FOUND", "Tanggal tutup tidak ditemukan", status.HTTP_404_NOT_FOUND)
    return row


def _format(row: dict) -> dict:
    out = dict(row)
    for k in ("start_date", "end_date"):
        out[k] = str(row[k])
    for k in ("created_at", "updated_at"):
        if row.get(k):
            out[k] = row[k].isoformat()
    out["range_label"] = fmt_range(row["start_date"], row["end_date"])
    out["days"] = (row["end_date"] - row["start_date"]).days + 1
    return out


@router.get("")
def list_closures(
    include_past: bool = Query(False),
    auth: dict = Depends(verify_bearer_token),
):
    """Tanggal tutup (default: yang belum lewat), cabang yang bisa diakses + semua cabang."""
    check_permission(auth, "branch.view")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        where, params = ["1=1"], []
        if not include_past:
            where.append("bc.end_date >= CURDATE()")
        allowed = get_allowed_branches(cursor, auth)
        if allowed is not None:
            ids = allowed or [0]
            where.append(f"(bc.branch_id IS NULL OR bc.branch_id IN ({','.join(['%s'] * len(ids))}))")
            params += ids
        cursor.execute(
            f"""
            SELECT bc.*, b.name AS branch_name, u.name AS created_by_name
            FROM branch_closures bc
            LEFT JOIN branches b ON b.id = bc.branch_id
            LEFT JOIN users u ON u.id = bc.created_by
            WHERE {' AND '.join(where)}
            ORDER BY bc.start_date, bc.id
            """,
            params,
        )
        return {"success": True, "data": [_format(r) for r in cursor.fetchall()]}
    finally:
        cursor.close()
        conn.close()


@router.post("/preview")
def preview_closure(request: ClosureRequest, auth: dict = Depends(verify_bearer_token)):
    """Jumlah booking yang akan dibatalkan bila tanggal tutup ini disimpan."""
    check_permission(auth, "branch.closure")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        _validate(cursor, auth, request)
        return {"success": True, "data": _affected(cursor, request.branch_id, request.start_date, request.end_date)}
    finally:
        cursor.close()
        conn.close()


def _save(closure_id: Optional[int], request: ClosureRequest, auth: dict) -> dict:
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        _validate(cursor, auth, request)
        reason = request.reason.strip()

        def _tx():
            cid = closure_id
            # Gerbang: booking / check-in baru di cabang ini menunggu sampai selesai
            branch_ids = {request.branch_id}
            if cid is not None:
                cursor.execute("SELECT branch_id FROM branch_closures WHERE id = %s", (cid,))
                prev = cursor.fetchone()
                if prev:
                    branch_ids.add(prev["branch_id"])
            lock_branches_for_closure(cursor, branch_ids)
            if cid is None:
                cursor.execute(
                    """
                    INSERT INTO branch_closures (branch_id, start_date, end_date, reason, created_by)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (request.branch_id, request.start_date, request.end_date, reason, auth["user_id"]),
                )
                cid = cursor.lastrowid
            else:
                old = _get(cursor, cid)
                _ensure_closure_access(cursor, auth, old)
                _release(cursor, old)
                cursor.execute(
                    """
                    UPDATE branch_closures SET branch_id = %s, start_date = %s, end_date = %s, reason = %s
                    WHERE id = %s
                    """,
                    (request.branch_id, request.start_date, request.end_date, reason, cid),
                )
            row = _get(cursor, cid)
            result = _apply(cursor, row, auth["user_id"])
            conn.commit()
            return row, result

        # Banyak baris dikunci (booking, kuota) → ulangi bila kena deadlock
        closure, counts = run_with_lock_retry(conn, _tx)

        total = counts["class_bookings"] + counts["pt_bookings"]
        msg = "Tanggal tutup disimpan"
        if total:
            msg += f". {total} booking dibatalkan & kuota dikembalikan"
        return {"success": True, "message": msg, "data": {**_format(closure), **{"cancelled": counts}}}
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error saving branch closure: {e}", exc_info=True)
        raise _http("SAVE_CLOSURE_FAILED", str(e), status.HTTP_500_INTERNAL_SERVER_ERROR)
    finally:
        cursor.close()
        conn.close()


@router.post("", status_code=status.HTTP_201_CREATED)
def create_closure(request: ClosureRequest, auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "branch.closure")
    return _save(None, request, auth)


@router.put("/{closure_id}")
def update_closure(closure_id: int, request: ClosureRequest, auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "branch.closure")
    return _save(closure_id, request, auth)


@router.delete("/{closure_id}")
def delete_closure(closure_id: int, auth: dict = Depends(verify_bearer_token)):
    """Hapus tanggal tutup: sesi kelas dibuka lagi (booking yang sudah batal tetap batal)."""
    check_permission(auth, "branch.closure")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT branch_id FROM branch_closures WHERE id = %s", (closure_id,))
        prev = cursor.fetchone()
        if prev:
            lock_branches_for_closure(cursor, {prev["branch_id"]})
        closure = _get(cursor, closure_id)
        _ensure_closure_access(cursor, auth, closure)
        _release(cursor, closure)
        cursor.execute("DELETE FROM branch_closures WHERE id = %s", (closure_id,))
        conn.commit()
        return {"success": True, "message": "Tanggal tutup dihapus"}
    except HTTPException:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()
