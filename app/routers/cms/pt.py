"""
Personal Training Router - Packages, Purchase, Booking
"""
import logging
from datetime import datetime, date, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel, Field

from app.db import get_db_connection
from app.middleware import (
    verify_bearer_token,
    check_permission,
    get_branch_id,
    require_branch_id,
    get_user_branch_scope,
)
from app.services.pt_service import (
    to_time,
    create_pt_booking,
    cancel_pt_booking as svc_cancel_pt_booking,
    resolve_pt_booking,
    move_bookings_to_trainer,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/pt", tags=["CMS - Personal Training"])


# ============== Request Models ==============

class PTPackageCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    session_count: int = Field(..., ge=1)
    session_duration: int = Field(60, ge=30, le=180)
    price: float = Field(..., gt=0)
    valid_days: int = Field(90, ge=1)
    trainer_id: Optional[int] = None


class PTPackageUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    session_count: Optional[int] = Field(None, ge=1)
    session_duration: Optional[int] = Field(None, ge=30, le=180)
    price: Optional[float] = Field(None, gt=0)
    valid_days: Optional[int] = Field(None, ge=1)
    trainer_id: Optional[int] = None


class BookPTForMemberRequest(BaseModel):
    user_id: int
    member_pt_session_id: int
    booking_date: date
    start_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    # Only needed when the package has no fixed trainer
    trainer_id: Optional[int] = None
    notes: Optional[str] = None


class CancelPTBookingRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=255)


class ReassignTrainerRequest(BaseModel):
    trainer_id: int
    # What to do with the package's future `booked` sessions:
    # move = move them to the new trainer (fails with a conflict list if the new
    #        trainer is busy / not in that branch); cancel = cancel + refund them
    future_bookings: str = Field("move", pattern=r"^(move|cancel)$")


# ============== Helper Functions ==============

def _fmt_booking_row(b: dict) -> dict:
    now = datetime.now()
    start_dt = datetime.combine(b["booking_date"], to_time(b["start_time"]))
    end_dt = datetime.combine(b["booking_date"], to_time(b["end_time"]))
    b["booking_date"] = str(b["booking_date"])
    b["start_time"] = start_dt.strftime("%H:%M:%S")
    b["end_time"] = end_dt.strftime("%H:%M:%S")
    for k in ("attended_at", "cancelled_at", "created_at", "updated_at", "package_expire_date"):
        if b.get(k) is not None:
            b[k] = str(b[k])
    is_booked = b.get("status") == "booked"
    b["is_started"] = now >= start_dt
    b["is_past"] = now >= end_dt
    # Staff may cancel any booked session (no window), and resolve once started
    b["can_cancel"] = is_booked
    b["can_resolve"] = is_booked and now >= start_dt
    return b


# ============== Endpoints ==============

@router.get("/packages")
def get_pt_packages(
    trainer_id: Optional[int] = Query(None),
    auth: dict = Depends(verify_bearer_token),
):
    """Get all PT packages. Requires: pt.view"""
    check_permission(auth, "pt.view")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        where_clauses = ["pp.is_active = 1"]
        params = []

        if trainer_id:
            where_clauses.append("(pp.trainer_id = %s OR pp.trainer_id IS NULL)")
            params.append(trainer_id)

        where_sql = " WHERE " + " AND ".join(where_clauses)

        cursor.execute(
            f"""
            SELECT pp.*, u.name as trainer_name
            FROM pt_packages pp
            LEFT JOIN trainers t ON pp.trainer_id = t.id
            LEFT JOIN users u ON t.user_id = u.id
            {where_sql}
            ORDER BY pp.session_count ASC
            """,
            params,
        )
        packages = cursor.fetchall()

        for pkg in packages:
            pkg["price"] = float(pkg["price"]) if pkg.get("price") else 0

        return {
            "success": True,
            "data": packages,
        }

    except Exception as e:
        logger.error(f"Error getting PT packages: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_PT_PACKAGES_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/purchase", deprecated=True)
def purchase_pt_package(auth: dict = Depends(verify_bearer_token)):
    """Legacy endpoint (removed): created a paid PT package for the logged-in staff
    user without payment. Use the CMS POS transaction flow instead."""
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail={
            "error_code": "ENDPOINT_REMOVED",
            "message": "Pembelian paket PT dilakukan melalui menu Transaksi",
        },
    )


@router.post("/book", deprecated=True)
def book_pt_session(auth: dict = Depends(verify_bearer_token)):
    """Legacy endpoint (removed): booked for the logged-in staff user without
    deducting a session. Use POST /api/cms/pt/book-for-member."""
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail={
            "error_code": "ENDPOINT_REMOVED",
            "message": "Gunakan Book PT untuk Member",
        },
    )


@router.delete("/book/{booking_id}")
def cancel_pt_booking(
    booking_id: int,
    reason: Optional[str] = Query(None, max_length=255),
    branch_id: Optional[int] = Depends(get_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """Cancel a PT booking (CMS staff).

    Decision #5: staff cancel has NO cancel window and always refunds the
    session. Also works for past, still-`booked` sessions (resolving them).
    """
    check_permission(auth, "pt.manage")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        where_branch = " AND branch_id = %s" if branch_id else ""
        params = [booking_id]
        if branch_id:
            params.append(branch_id)
        cursor.execute(
            f"SELECT * FROM pt_bookings WHERE id = %s {where_branch}",
            tuple(params),
        )
        booking = cursor.fetchone()

        if not booking:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "BOOKING_NOT_FOUND", "message": "Booking tidak ditemukan"},
            )
        if booking["status"] != "booked":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"error_code": "BOOKING_ALREADY_PROCESSED", "message": "Booking sudah diproses"},
            )

        if not svc_cancel_pt_booking(cursor, booking_id, reason=reason or "Dibatalkan staff", refund=True):
            conn.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"error_code": "BOOKING_ALREADY_PROCESSED", "message": "Booking sudah diproses"},
            )

        conn.commit()

        return {
            "success": True,
            "message": "Booking PT berhasil dibatalkan, sesi dikembalikan",
        }

    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error cancelling PT booking: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "CANCEL_PT_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/my-sessions")
def get_my_pt_sessions(
    status_filter: Optional[str] = Query(None, alias="status"),
    auth: dict = Depends(verify_bearer_token),
    branch_id: Optional[int] = Depends(get_branch_id),
):
    """Get my PT sessions"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        user_id = auth["user_id"]

        where_clauses = ["mps.user_id = %s"]
        params = [user_id]

        if status_filter:
            where_clauses.append("mps.status = %s")
            params.append(status_filter)

        where_sql = " WHERE " + " AND ".join(where_clauses)

        cursor.execute(
            f"""
            SELECT mps.*, pp.name as package_name, pp.session_duration,
                   u.name as trainer_name, u.phone as trainer_phone
            FROM member_pt_sessions mps
            JOIN pt_packages pp ON mps.pt_package_id = pp.id
            JOIN trainers t ON mps.trainer_id = t.id
            JOIN users u ON t.user_id = u.id
            {where_sql}
            ORDER BY mps.created_at DESC
            """,
            params,
        )
        sessions = cursor.fetchall()

        # Get bookings for each session
        for session in sessions:
            booking_where = ["pb.member_pt_session_id = %s"]
            booking_params = [session["id"]]

            if branch_id:
                booking_where.append("pb.branch_id = %s")
                booking_params.append(branch_id)

            booking_where_sql = " WHERE " + " AND ".join(booking_where)

            cursor.execute(
                f"""
                SELECT pb.*, b.name as branch_name
                FROM pt_bookings pb
                LEFT JOIN branches b ON pb.branch_id = b.id
                {booking_where_sql}
                ORDER BY pb.booking_date DESC, pb.start_time DESC
                """,
                booking_params,
            )
            session["bookings"] = cursor.fetchall()

        return {
            "success": True,
            "data": sessions,
        }

    except Exception as e:
        logger.error(f"Error getting PT sessions: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_PT_SESSIONS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/member-sessions")
def get_member_pt_sessions(
    user_id: int = Query(...),
    status_filter: Optional[str] = Query(None, alias="status"),
    auth: dict = Depends(verify_bearer_token),
):
    """Get PT packages for a specific member (CMS).

    status=active returns only packages usable today (active, not past
    expire_date); expired-by-date packages are reported as `expired`.
    """
    check_permission(auth, "pt.view")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        where_clauses = ["mps.user_id = %s"]
        params = [user_id]

        if status_filter == "active":
            where_clauses.append("mps.status = 'active' AND mps.expire_date >= CURDATE()")
        elif status_filter == "expired":
            where_clauses.append("(mps.status = 'expired' OR (mps.status = 'active' AND mps.expire_date < CURDATE()))")
        elif status_filter:
            where_clauses.append("mps.status = %s")
            params.append(status_filter)

        where_sql = " WHERE " + " AND ".join(where_clauses)

        cursor.execute(
            f"""
            SELECT mps.id, mps.user_id, mps.pt_package_id, mps.transaction_id, mps.trainer_id,
                   mps.total_sessions, mps.used_sessions, mps.remaining_sessions,
                   mps.start_date, mps.expire_date, mps.created_at, mps.updated_at,
                   CASE WHEN mps.status = 'active' AND mps.expire_date < CURDATE()
                        THEN 'expired' ELSE mps.status END AS status,
                   pp.name as package_name, COALESCE(pp.session_duration, 60) AS session_duration,
                   u.name as trainer_name,
                   (SELECT COUNT(*) FROM pt_bookings pb
                    WHERE pb.member_pt_session_id = mps.id AND pb.status = 'booked') AS booked_sessions
            FROM member_pt_sessions mps
            JOIN pt_packages pp ON mps.pt_package_id = pp.id
            LEFT JOIN trainers t ON mps.trainer_id = t.id
            LEFT JOIN users u ON t.user_id = u.id
            {where_sql}
            ORDER BY mps.expire_date ASC, mps.id ASC
            """,
            params,
        )
        sessions = cursor.fetchall()

        return {
            "success": True,
            "data": sessions,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting member PT sessions: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_MEMBER_PT_SESSIONS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


def _trainer_branch_ids(cursor, trainer_id: Optional[int]) -> set:
    if not trainer_id:
        return set()
    cursor.execute("SELECT branch_id FROM trainer_branches WHERE trainer_id = %s", (trainer_id,))
    return {row["branch_id"] for row in cursor.fetchall()}


def _ensure_reassign_branch_scope(cursor, auth: dict, old_trainer_id: Optional[int],
                                  new_trainer_id: int, future_bookings: list) -> None:
    """
    Pemanggil yang dibatasi cabang (staff / role custom) hanya boleh reassign
    bila trainer lama & baru bertugas di cabangnya, dan semua jadwal mendatang
    paket ini ada di cabangnya.
    """
    scope = get_user_branch_scope(auth["user_id"], cursor)
    if not scope.get("restricted"):
        return
    allowed = set(scope.get("allowed") or [])
    forbidden = HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={"error_code": "BRANCH_FORBIDDEN", "message": "Anda tidak memiliki akses ke cabang trainer / jadwal ini"},
    )
    if not (_trainer_branch_ids(cursor, new_trainer_id) & allowed):
        raise forbidden
    if old_trainer_id and not (_trainer_branch_ids(cursor, old_trainer_id) & allowed):
        raise forbidden
    if any(b["branch_id"] not in allowed for b in future_bookings):
        raise forbidden


@router.post("/member-sessions/{member_pt_session_id}/reassign-trainer")
def reassign_member_pt_trainer(
    member_pt_session_id: int,
    request: ReassignTrainerRequest,
    auth: dict = Depends(verify_bearer_token),
):
    """Reassign a member's PT package to another trainer (CMS).

    Future `booked` sessions of this package are moved to the new trainer
    (rejected with a conflict list if the new trainer is busy or not assigned
    to the booking's branch) or cancelled + refunded (future_bookings=cancel).
    """
    check_permission(auth, "pt.manage")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            "SELECT * FROM member_pt_sessions WHERE id = %s FOR UPDATE",
            (member_pt_session_id,),
        )
        pkg = cursor.fetchone()
        if not pkg:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "PT_SESSION_NOT_FOUND", "message": "Paket PT member tidak ditemukan"},
            )
        if pkg["status"] == "expired" or pkg["expire_date"] < date.today():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"error_code": "PT_EXPIRED", "message": "Paket PT member sudah expired"},
            )
        if pkg["trainer_id"] == request.trainer_id:
            return {"success": True, "message": "Trainer tidak berubah"}

        cursor.execute(
            """
            SELECT t.id, u.name FROM trainers t JOIN users u ON t.user_id = u.id
            WHERE t.id = %s AND t.is_active = 1 FOR UPDATE OF t
            """,
            (request.trainer_id,),
        )
        new_trainer = cursor.fetchone()
        if not new_trainer:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "TRAINER_NOT_FOUND", "message": "Trainer tujuan tidak ditemukan atau tidak aktif"},
            )

        cursor.execute(
            """
            SELECT id, user_id, branch_id, booking_date, start_time, end_time FROM pt_bookings
            WHERE member_pt_session_id = %s AND status = 'booked'
              AND TIMESTAMP(booking_date, start_time) > NOW()
            ORDER BY booking_date, start_time
            FOR UPDATE
            """,
            (member_pt_session_id,),
        )
        future = cursor.fetchall()

        # Staff / role terbatas cabang: hanya boleh reassign di cabangnya sendiri
        _ensure_reassign_branch_scope(cursor, auth, pkg["trainer_id"], request.trainer_id, future)

        moved = cancelled = 0
        if future and request.future_bookings == "move":
            conflicts = move_bookings_to_trainer(cursor, future, request.trainer_id)
            if conflicts:
                conn.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "error_code": "REASSIGN_CONFLICT",
                        "message": "Sebagian jadwal tidak bisa dipindahkan ke trainer baru. Pilih batalkan jadwal atau ubah jadwal dulu.",
                        "conflicts": conflicts,
                    },
                )
            moved = len(future)
        elif future:
            for b in future:
                if svc_cancel_pt_booking(cursor, b["id"], reason="Trainer diganti oleh staff", refund=True):
                    cancelled += 1

        cursor.execute(
            "UPDATE member_pt_sessions SET trainer_id = %s, updated_at = %s WHERE id = %s",
            (request.trainer_id, datetime.now(), member_pt_session_id),
        )
        conn.commit()

        msg = f"Trainer paket PT diganti ke {new_trainer['name']}"
        if moved:
            msg += f", {moved} jadwal dipindahkan"
        if cancelled:
            msg += f", {cancelled} jadwal dibatalkan & sesi dikembalikan"
        return {
            "success": True,
            "message": msg,
            "data": {"moved_bookings": moved, "cancelled_bookings": cancelled},
        }

    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error reassigning PT trainer: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "REASSIGN_TRAINER_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/bookings")
def list_pt_bookings(
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status", pattern=r"^(booked|attended|no_show|cancelled|unresolved)$"),
    trainer_id: Optional[int] = Query(None),
    user_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None, max_length=100),
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    branch_id: Optional[int] = Depends(get_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """List PT bookings of ALL members (CMS "Sesi PT").

    Branch-filtered, with date range (default: 7 days ago .. 30 days ahead),
    status filter (`unresolved` = still booked after its end time), trainer /
    member filters and joined member/trainer/package names.
    """
    check_permission(auth, "pt.view")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        today = date.today()
        if not date_from:
            date_from = today - timedelta(days=7)
        if not date_to:
            date_to = today + timedelta(days=30)

        where = ["pb.booking_date BETWEEN %s AND %s"]
        params = [date_from, date_to]
        if branch_id:
            where.append("pb.branch_id = %s")
            params.append(branch_id)
        if status_filter == "unresolved":
            where.append("pb.status = 'booked' AND TIMESTAMP(pb.booking_date, pb.end_time) < NOW()")
        elif status_filter:
            where.append("pb.status = %s")
            params.append(status_filter)
        if trainer_id:
            where.append("pb.trainer_id = %s")
            params.append(trainer_id)
        if user_id:
            where.append("pb.user_id = %s")
            params.append(user_id)
        if search:
            where.append("(u_member.name LIKE %s OR u_member.email LIKE %s OR u_member.phone LIKE %s)")
            like = f"%{search}%"
            params.extend([like, like, like])
        where_sql = " WHERE " + " AND ".join(where)

        base_from = """
            FROM pt_bookings pb
            JOIN users u_member ON pb.user_id = u_member.id
            JOIN trainers t ON pb.trainer_id = t.id
            JOIN users u_trainer ON t.user_id = u_trainer.id
            JOIN member_pt_sessions mps ON pb.member_pt_session_id = mps.id
            JOIN pt_packages pp ON mps.pt_package_id = pp.id
            LEFT JOIN branches b ON pb.branch_id = b.id
        """

        cursor.execute(f"SELECT COUNT(*) AS total {base_from} {where_sql}", params)
        total = cursor.fetchone()["total"]

        offset = (page - 1) * limit
        cursor.execute(
            f"""
            SELECT pb.id, pb.branch_id, pb.member_pt_session_id, pb.user_id, pb.trainer_id,
                   pb.booking_date, pb.start_time, pb.end_time, pb.status, pb.notes,
                   pb.attended_at, pb.cancelled_at, pb.cancellation_reason, pb.created_at,
                   u_member.name AS member_name, u_member.email AS member_email,
                   u_member.phone AS member_phone,
                   u_trainer.name AS trainer_name,
                   pp.name AS package_name,
                   mps.remaining_sessions, mps.expire_date AS package_expire_date,
                   mps.status AS package_status,
                   b.name AS branch_name
            {base_from}
            {where_sql}
            ORDER BY pb.booking_date ASC, pb.start_time ASC, pb.id ASC
            LIMIT %s OFFSET %s
            """,
            params + [limit, offset],
        )
        bookings = [_fmt_booking_row(b) for b in cursor.fetchall()]

        return {
            "success": True,
            "data": bookings,
            "pagination": {
                "page": page,
                "limit": limit,
                "total": total,
                "total_pages": (total + limit - 1) // limit,
            },
            "filters": {"date_from": str(date_from), "date_to": str(date_to)},
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error listing PT bookings: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "LIST_PT_BOOKINGS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


# ============== CMS Endpoints ==============

@router.post("/packages", status_code=status.HTTP_201_CREATED)
def create_pt_package(request: PTPackageCreate, auth: dict = Depends(verify_bearer_token)):
    """Create a new PT package (CMS)"""
    check_permission(auth, "pt.package")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Validate trainer if specified
        if request.trainer_id:
            cursor.execute("SELECT id FROM trainers WHERE id = %s AND is_active = 1", (request.trainer_id,))
            if not cursor.fetchone():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={"error_code": "TRAINER_NOT_FOUND", "message": "Trainer tidak ditemukan"},
                )

        cursor.execute(
            """
            INSERT INTO pt_packages
            (name, description, session_count, session_duration, price, valid_days, trainer_id, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                request.name,
                request.description,
                request.session_count,
                request.session_duration,
                request.price,
                request.valid_days,
                request.trainer_id,
                datetime.now(),
            ),
        )
        conn.commit()

        return {
            "success": True,
            "message": "Paket PT berhasil dibuat",
            "data": {"id": cursor.lastrowid},
        }

    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error creating PT package: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "CREATE_PT_PACKAGE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.put("/packages/{package_id}")
def update_pt_package(
    package_id: int, request: PTPackageUpdate, auth: dict = Depends(verify_bearer_token)
):
    """Update a PT package (CMS)"""
    check_permission(auth, "pt.package")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("SELECT id FROM pt_packages WHERE id = %s", (package_id,))
        if not cursor.fetchone():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "PACKAGE_NOT_FOUND", "message": "Paket PT tidak ditemukan"},
            )

        update_fields = []
        params = []

        if request.name is not None:
            update_fields.append("name = %s")
            params.append(request.name)
        if request.description is not None:
            update_fields.append("description = %s")
            params.append(request.description)
        if request.session_count is not None:
            update_fields.append("session_count = %s")
            params.append(request.session_count)
        if request.session_duration is not None:
            update_fields.append("session_duration = %s")
            params.append(request.session_duration)
        if request.price is not None:
            update_fields.append("price = %s")
            params.append(request.price)
        if request.valid_days is not None:
            update_fields.append("valid_days = %s")
            params.append(request.valid_days)
        if request.trainer_id is not None:
            cursor.execute("SELECT id FROM trainers WHERE id = %s AND is_active = 1", (request.trainer_id,))
            if not cursor.fetchone():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={"error_code": "TRAINER_NOT_FOUND", "message": "Trainer tidak ditemukan"},
                )
            update_fields.append("trainer_id = %s")
            params.append(request.trainer_id)

        if not update_fields:
            return {"success": True, "message": "Tidak ada perubahan"}

        update_fields.append("updated_at = %s")
        params.append(datetime.now())
        params.append(package_id)

        cursor.execute(
            f"UPDATE pt_packages SET {', '.join(update_fields)} WHERE id = %s",
            params,
        )
        conn.commit()

        return {
            "success": True,
            "message": "Paket PT berhasil diupdate",
        }

    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error updating PT package: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "UPDATE_PT_PACKAGE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.delete("/packages/{package_id}")
def delete_pt_package(package_id: int, auth: dict = Depends(verify_bearer_token)):
    """Delete a PT package (soft delete)"""
    check_permission(auth, "pt.package")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("SELECT id FROM pt_packages WHERE id = %s", (package_id,))
        if not cursor.fetchone():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "PACKAGE_NOT_FOUND", "message": "Paket PT tidak ditemukan"},
            )

        # Check if package is in use by active sessions
        cursor.execute(
            "SELECT COUNT(*) as count FROM member_pt_sessions WHERE pt_package_id = %s AND status = 'active'",
            (package_id,),
        )
        if cursor.fetchone()["count"] > 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error_code": "PACKAGE_IN_USE",
                    "message": "Paket PT sedang digunakan oleh member aktif. Nonaktifkan paket saja.",
                },
            )

        cursor.execute(
            "UPDATE pt_packages SET is_active = 0, updated_at = %s WHERE id = %s",
            (datetime.now(), package_id),
        )
        conn.commit()

        return {
            "success": True,
            "message": "Paket PT berhasil dihapus",
        }

    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error deleting PT package: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "DELETE_PT_PACKAGE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


def _resolve_booking_cms(booking_id: int, new_status: str, auth: dict, branch_id: Optional[int]) -> dict:
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        where_branch = " AND branch_id = %s" if branch_id else ""
        params = [booking_id] + ([branch_id] if branch_id else [])
        cursor.execute(f"SELECT * FROM pt_bookings WHERE id = %s {where_branch}", tuple(params))
        booking = cursor.fetchone()
        if not booking or booking["status"] != "booked":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "BOOKING_NOT_FOUND", "message": "Booking tidak ditemukan atau sudah diproses"},
            )
        resolve_pt_booking(cursor, booking, new_status, by_user_id=auth["user_id"])
        conn.commit()
        return booking
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error resolving PT booking ({new_status}): {e}", exc_info=True)
        code = "MARK_PT_ATTENDANCE_FAILED" if new_status == "attended" else "NO_SHOW_PT_FAILED"
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": code, "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/bookings/{booking_id}/attend")
def mark_pt_attendance(
    booking_id: int,
    branch_id: Optional[int] = Depends(get_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """Mark PT booking as attended (CMS). Allowed any time after the session started."""
    check_permission(auth, "pt.manage")
    _resolve_booking_cms(booking_id, "attended", auth, branch_id)
    return {
        "success": True,
        "message": "Kehadiran PT berhasil dicatat",
    }


@router.post("/bookings/{booking_id}/complete")
def complete_pt_booking(
    booking_id: int,
    branch_id: Optional[int] = Depends(get_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """Alias for attend endpoint - Mark PT booking as attended (CMS)"""
    return mark_pt_attendance(booking_id, branch_id, auth)


@router.post("/bookings/{booking_id}/no-show")
def no_show_pt_booking(
    booking_id: int,
    branch_id: Optional[int] = Depends(get_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """Mark PT booking as no-show (CMS). Session stays consumed (decision #1)."""
    check_permission(auth, "pt.manage")
    _resolve_booking_cms(booking_id, "no_show", auth, branch_id)
    return {
        "success": True,
        "message": "Booking PT ditandai no-show",
    }


# ============== Book PT for Member (CMS) ==============

@router.post("/book-for-member", status_code=status.HTTP_201_CREATED)
def book_pt_for_member(
    request: BookPTForMemberRequest,
    auth: dict = Depends(verify_bearer_token),
    branch_id: int = Depends(require_branch_id),
):
    """Book a PT session on behalf of a member (CMS staff).

    Same rules as member booking (valid package, trainer from package, session
    duration, overlap checks, atomic deduction) except the advance-days limit.
    """
    check_permission(auth, "pt.manage")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("SELECT id, name FROM users WHERE id = %s AND is_active = 1", (request.user_id,))
        member = cursor.fetchone()
        if not member:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "USER_NOT_FOUND", "message": "Member tidak ditemukan"},
            )

        result = create_pt_booking(
            cursor,
            user_id=request.user_id,
            branch_id=branch_id,
            booking_date=request.booking_date,
            start_time_str=request.start_time,
            requested_package_id=request.member_pt_session_id,
            trainer_id=request.trainer_id,
            notes=request.notes,
            enforce_advance_days=False,
            subject="Member",
        )
        conn.commit()

        return {
            "success": True,
            "message": f"Booking PT berhasil untuk {member['name']}",
            "data": result,
        }

    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error booking PT for member: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "BOOK_PT_FOR_MEMBER_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


# ============== Calendar Endpoints ==============

@router.get("/bookings/calendar")
def get_pt_bookings_calendar(
    start_date: date = Query(...),
    end_date: date = Query(...),
    branch_id: Optional[int] = Depends(get_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """Get PT bookings summary grouped by date for calendar view"""
    check_permission(auth, "pt.view")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        branch_filter = ""
        params_summary = [start_date, end_date]
        params_bookings = [start_date, end_date]
        if branch_id:
            branch_filter = " AND pb.branch_id = %s"
            params_summary.append(branch_id)
            params_bookings.append(branch_id)

        # Get booking counts per date
        cursor.execute(
            f"""
            SELECT pb.booking_date,
                   COUNT(*) as total_bookings,
                   SUM(CASE WHEN pb.status = 'booked' THEN 1 ELSE 0 END) as booked_count,
                   SUM(CASE WHEN pb.status = 'attended' THEN 1 ELSE 0 END) as attended_count
            FROM pt_bookings pb
            WHERE pb.booking_date BETWEEN %s AND %s
            AND pb.status != 'cancelled'
            {branch_filter}
            GROUP BY pb.booking_date
            ORDER BY pb.booking_date
            """,
            params_summary,
        )
        date_summary = cursor.fetchall()

        for d in date_summary:
            d["booking_date"] = str(d["booking_date"])

        # Get bookings grouped by date
        cursor.execute(
            f"""
            SELECT pb.booking_date, pb.id as booking_id,
                   pb.start_time, pb.end_time, pb.status,
                   u_member.name as member_name,
                   u_trainer.name as trainer_name
            FROM pt_bookings pb
            JOIN users u_member ON pb.user_id = u_member.id
            JOIN trainers t ON pb.trainer_id = t.id
            JOIN users u_trainer ON t.user_id = u_trainer.id
            WHERE pb.booking_date BETWEEN %s AND %s
            AND pb.status != 'cancelled'
            {branch_filter}
            ORDER BY pb.booking_date, pb.start_time
            """,
            params_bookings,
        )
        bookings_raw = cursor.fetchall()

        bookings_by_date = {}
        for b in bookings_raw:
            d = str(b["booking_date"])
            b["booking_date"] = d
            b["start_time"] = str(b["start_time"])
            b["end_time"] = str(b["end_time"])
            if d not in bookings_by_date:
                bookings_by_date[d] = []
            bookings_by_date[d].append(b)

        return {
            "success": True,
            "data": {
                "date_summary": date_summary,
                "bookings_by_date": bookings_by_date,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting PT bookings calendar: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_PT_CALENDAR_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/bookings/date/{booking_date}")
def get_pt_bookings_by_date(
    booking_date: date,
    branch_id: Optional[int] = Depends(get_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """Get detailed PT bookings for a specific date"""
    check_permission(auth, "pt.view")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        branch_filter = ""
        params = [booking_date]
        if branch_id:
            branch_filter = " AND pb.branch_id = %s"
            params.append(branch_id)

        cursor.execute(
            f"""
            SELECT pb.id, pb.booking_date, pb.start_time, pb.end_time,
                   pb.status, pb.notes, pb.attended_at,
                   u_member.name as member_name, u_member.email as member_email,
                   u_member.phone as member_phone,
                   u_trainer.name as trainer_name,
                   t.id as trainer_id, t.specialization,
                   pp.name as package_name,
                   b.name as branch_name
            FROM pt_bookings pb
            JOIN users u_member ON pb.user_id = u_member.id
            JOIN trainers t ON pb.trainer_id = t.id
            JOIN users u_trainer ON t.user_id = u_trainer.id
            JOIN member_pt_sessions mps ON pb.member_pt_session_id = mps.id
            JOIN pt_packages pp ON mps.pt_package_id = pp.id
            LEFT JOIN branches b ON pb.branch_id = b.id
            WHERE pb.booking_date = %s
            AND pb.status != 'cancelled'
            {branch_filter}
            ORDER BY pb.start_time ASC
            """,
            params,
        )
        bookings = cursor.fetchall()

        for b in bookings:
            b["booking_date"] = str(b["booking_date"])
            b["start_time"] = str(b["start_time"])
            b["end_time"] = str(b["end_time"])
            if b.get("attended_at"):
                b["attended_at"] = str(b["attended_at"])

        return {
            "success": True,
            "data": bookings,
            "date": str(booking_date),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting PT bookings by date: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_PT_DATE_BOOKINGS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()
