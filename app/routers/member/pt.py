"""
Member PT Router - Personal Training for members
"""
import json
import logging
from datetime import datetime, date, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel, Field

from app.db import get_db_connection
from app.middleware import verify_bearer_token, get_branch_id, require_branch_id
from app.services.pt_service import (
    get_setting_int,
    create_pt_booking,
    cancel_pt_booking as svc_cancel_pt_booking,
    booking_start_dt,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/pt", tags=["Member - Personal Training"])


# ============== Request Models ==============

class BookPTRequest(BaseModel):
    # Preferred package; the server falls back to the valid package (for this
    # trainer) that expires first if this one is expired / used up.
    pt_session_id: Optional[int] = None
    # Must match the package's trainer (unless the package has no trainer).
    trainer_id: Optional[int] = None
    booking_date: date
    start_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    notes: Optional[str] = None


# ============== Endpoints ==============

@router.get("/packages")
def get_pt_packages(auth: dict = Depends(verify_bearer_token)):
    """Get available PT packages"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT id, name, description, session_count, price, valid_days
            FROM pt_packages
            WHERE is_active = 1
            ORDER BY price ASC
            """
        )
        packages = cursor.fetchall()

        for p in packages:
            p["price"] = float(p["price"]) if p.get("price") else 0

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


@router.get("/my-sessions")
def get_my_pt_sessions(auth: dict = Depends(verify_bearer_token)):
    """Get my PT session balance"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT mps.*, pp.name as package_name, COALESCE(pp.session_duration, 60) as session_duration,
                   t.user_id as trainer_user_id,
                   u.name as trainer_name,
                   (SELECT file_path FROM images
                    WHERE category = 'pt'
                      AND reference_id = t.id
                    ORDER BY sort_order ASC, id ASC
                    LIMIT 1) as trainer_image
            FROM member_pt_sessions mps
            JOIN pt_packages pp ON mps.pt_package_id = pp.id
            LEFT JOIN trainers t ON mps.trainer_id = t.id
            LEFT JOIN users u ON t.user_id = u.id
            WHERE mps.user_id = %s AND mps.status = 'active'
              AND mps.expire_date >= CURDATE()
            ORDER BY mps.expire_date ASC, mps.id ASC
            """,
            (auth["user_id"],),
        )
        sessions = cursor.fetchall()
        booking_advance_days = get_setting_int(cursor, "pt_booking_advance_days", 14)

        total_remaining = sum(s["remaining_sessions"] for s in sessions)

        # Aggregate per trainer
        per_trainer = {}
        for s in sessions:
            tid = s.get("trainer_id")
            if tid is None:
                continue
            if tid not in per_trainer:
                expire_dt = s.get("expire_date")
                per_trainer[tid] = {
                    "trainer_id": tid,
                    "trainer_name": s.get("trainer_name") or "Trainer",
                    "trainer_image": s.get("trainer_image"),
                    "package_name": s.get("package_name"),
                    "remaining_sessions": 0,
                    "expire_date": expire_dt.isoformat() if expire_dt else None,
                }
            per_trainer[tid]["remaining_sessions"] += s["remaining_sessions"]
            # Keep the earliest expire_date
            current_expire = per_trainer[tid].get("expire_date")
            new_expire = s.get("expire_date")
            if new_expire:
                new_expire_str = new_expire.isoformat() if hasattr(new_expire, 'isoformat') else str(new_expire)
                if current_expire is None or new_expire_str < current_expire:
                    per_trainer[tid]["expire_date"] = new_expire_str

        return {
            "success": True,
            "data": {
                "sessions": sessions,
                "total_remaining": total_remaining,
                "per_trainer": list(per_trainer.values()),
                "booking_advance_days": booking_advance_days,
            },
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


@router.get("/trainers")
def get_available_trainers(
    specialization: Optional[str] = Query(None),
    include_stats: bool = Query(False),
    limit: int = Query(10, ge=1, le=50),
    branch_id: Optional[int] = Depends(get_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """Get available trainers"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        where_clause = "t.is_active = 1"
        params = []
        join_clause = ""

        if branch_id:
            join_clause = " JOIN trainer_branches tb ON t.id = tb.trainer_id AND tb.branch_id = %s"
            params.append(branch_id)

        if specialization:
            where_clause += " AND t.specialization LIKE %s"
            params.append(f"%{specialization}%")

        # Always include total_bookings for rating calculation
        order_by = "total_bookings DESC, u.name ASC" if include_stats else "u.name ASC"
        cursor.execute(
            f"""
            SELECT t.id, t.specialization, t.bio, t.certifications,
                   u.name, u.email, u.phone, u.avatar as profile_photo,
                   (SELECT file_path FROM images
                    WHERE category = 'pt'
                      AND reference_id = t.id
                    ORDER BY sort_order ASC, id ASC
                    LIMIT 1) as image,
                   COUNT(pb.id) as total_bookings
            FROM trainers t
            {join_clause}
            JOIN users u ON t.user_id = u.id
            LEFT JOIN pt_bookings pb
                   ON pb.trainer_id = t.id
                   AND pb.status IN ('booked', 'attended')
            WHERE {where_clause}
            GROUP BY t.id, t.specialization, t.bio, t.certifications, u.name, u.email, u.phone, u.avatar
            ORDER BY {order_by}
            LIMIT %s
            """,
            params + [limit],
        )
        trainers = cursor.fetchall()

        for t in trainers:
            if t.get("certifications"):
                t["certifications"] = json.loads(t["certifications"]) if isinstance(t["certifications"], str) else t["certifications"]

        return {
            "success": True,
            "data": trainers,
        }

    except Exception as e:
        logger.error(f"Error getting trainers: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_TRAINERS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/trainers/{trainer_id}/availability")
def get_trainer_availability(
    trainer_id: int,
    date_from: date = Query(default_factory=date.today),
    date_to: Optional[date] = Query(None),
    branch_id: Optional[int] = Depends(get_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """Get trainer availability for booking.

    Booked slots are checked across ALL branches (a trainer cannot be in two
    places at once) - same rule as the booking endpoint. Also returns the
    member's own PT bookings so the app can grey out slots they can't take.
    """
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        if not date_to:
            date_to = date_from + timedelta(days=7)
        if date_to < date_from:
            date_to = date_from
        # Cap range to avoid huge scans
        if (date_to - date_from).days > 62:
            date_to = date_from + timedelta(days=62)

        # Check trainer exists
        cursor.execute(
            "SELECT t.id, u.name FROM trainers t JOIN users u ON t.user_id = u.id WHERE t.id = %s AND t.is_active = 1",
            (trainer_id,),
        )
        trainer = cursor.fetchone()
        if not trainer:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "TRAINER_NOT_FOUND", "message": "Trainer tidak ditemukan"},
            )

        def _group(rows):
            grouped = {}
            for slot in rows:
                grouped.setdefault(str(slot["booking_date"]), []).append({
                    "start_time": str(slot["start_time"]),
                    "end_time": str(slot["end_time"]),
                })
            return grouped

        # Trainer's booked slots - all branches
        cursor.execute(
            """
            SELECT booking_date, start_time, end_time
            FROM pt_bookings
            WHERE trainer_id = %s AND booking_date BETWEEN %s AND %s
              AND status IN ('booked', 'attended')
            ORDER BY booking_date, start_time
            """,
            (trainer_id, date_from, date_to),
        )
        booked_by_date = _group(cursor.fetchall())

        # Member's own PT bookings (any trainer / branch)
        cursor.execute(
            """
            SELECT booking_date, start_time, end_time
            FROM pt_bookings
            WHERE user_id = %s AND booking_date BETWEEN %s AND %s
              AND status IN ('booked', 'attended')
            ORDER BY booking_date, start_time
            """,
            (auth["user_id"], date_from, date_to),
        )
        my_by_date = _group(cursor.fetchall())

        # Is the trainer assigned to the requested branch?
        in_branch = True
        if branch_id:
            cursor.execute(
                "SELECT id FROM trainer_branches WHERE trainer_id = %s AND branch_id = %s",
                (trainer_id, branch_id),
            )
            in_branch = cursor.fetchone() is not None

        return {
            "success": True,
            "data": {
                "trainer": trainer,
                "booked_slots": booked_by_date,
                "my_booked_slots": my_by_date,
                "trainer_in_branch": in_branch,
                "booking_advance_days": get_setting_int(cursor, "pt_booking_advance_days", 14),
                "date_range": {
                    "from": str(date_from),
                    "to": str(date_to),
                },
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting trainer availability: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_AVAILABILITY_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/book")
def book_pt_session(request: BookPTRequest, branch_id: int = Depends(require_branch_id), auth: dict = Depends(verify_bearer_token)):
    """Book a PT session.

    Server-side rules: package picked/validated server-side (valid = active,
    sessions left, expire_date >= booking date; earliest expiry first), trainer
    derived from the package, duration from pt_packages.session_duration,
    pt_booking_advance_days enforced, no past start times, overlap checks for
    trainer (all branches) + member, atomic deduction.
    """
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        result = create_pt_booking(
            cursor,
            user_id=auth["user_id"],
            branch_id=branch_id,
            booking_date=request.booking_date,
            start_time_str=request.start_time,
            requested_package_id=request.pt_session_id,
            trainer_id=request.trainer_id,
            notes=request.notes,
            enforce_advance_days=True,
            subject="Kamu",
        )
        conn.commit()

        return {
            "success": True,
            "message": "Booking PT berhasil",
            "data": result,
        }

    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error booking PT: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "BOOK_PT_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/my-bookings")
def get_my_pt_bookings(
    status_filter: Optional[str] = Query(None, alias="status"),
    upcoming_only: bool = Query(True),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    auth: dict = Depends(verify_bearer_token),
):
    """Get my PT bookings"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        where_clauses = ["pb.user_id = %s"]
        params = [auth["user_id"]]

        if status_filter and status_filter != "all":
            where_clauses.append("pb.status = %s")
            params.append(status_filter)
        elif not status_filter:
            where_clauses.append("pb.status = 'booked'")

        if upcoming_only:
            where_clauses.append("pb.booking_date >= %s")
            params.append(date.today())

        where_sql = " WHERE " + " AND ".join(where_clauses)

        # Count
        cursor.execute(f"SELECT COUNT(*) as total FROM pt_bookings pb{where_sql}", params)
        total = cursor.fetchone()["total"]

        # Get data
        offset = (page - 1) * limit
        cursor.execute(
            f"""
            SELECT pb.*, u.name as trainer_name,
                   (SELECT file_path FROM images
                    WHERE category = 'pt'
                      AND reference_id = t.id
                    ORDER BY sort_order ASC, id ASC
                    LIMIT 1) as trainer_image,
                   br.name as branch_name, br.code as branch_code
            FROM pt_bookings pb
            JOIN trainers t ON pb.trainer_id = t.id
            JOIN users u ON t.user_id = u.id
            LEFT JOIN branches br ON pb.branch_id = br.id
            {where_sql}
            ORDER BY pb.booking_date ASC, pb.start_time ASC
            LIMIT %s OFFSET %s
            """,
            params + [limit, offset],
        )
        bookings = cursor.fetchall()

        for b in bookings:
            b["start_time"] = str(b["start_time"])
            b["end_time"] = str(b["end_time"])

        return {
            "success": True,
            "data": bookings,
            "pagination": {
                "page": page,
                "limit": limit,
                "total": total,
                "total_pages": (total + limit - 1) // limit,
            },
        }

    except Exception as e:
        logger.error(f"Error getting PT bookings: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_PT_BOOKINGS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.delete("/book/{booking_id}")
def cancel_pt_booking(booking_id: int, auth: dict = Depends(verify_bearer_token)):
    """Cancel a PT booking (member) - cancel window (pt_cancel_hours) applies."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Get booking
        cursor.execute(
            """
            SELECT * FROM pt_bookings
            WHERE id = %s AND user_id = %s AND status = 'booked'
            """,
            (booking_id, auth["user_id"]),
        )
        booking = cursor.fetchone()

        if not booking:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "BOOKING_NOT_FOUND", "message": "Booking tidak ditemukan"},
            )

        # Check cancel window
        cancel_hours = get_setting_int(cursor, "pt_cancel_hours", 2)
        if datetime.now() > booking_start_dt(booking) - timedelta(hours=cancel_hours):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error_code": "CANCEL_TOO_LATE",
                    "message": f"Pembatalan harus dilakukan minimal {cancel_hours} jam sebelum sesi PT",
                },
            )

        # Cancel (conditional) + refund + re-activate package if needed
        if not svc_cancel_pt_booking(cursor, booking_id, reason="Dibatalkan member", refund=True):
            conn.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"error_code": "BOOKING_ALREADY_PROCESSED", "message": "Booking sudah diproses"},
            )

        conn.commit()

        return {
            "success": True,
            "message": "Booking berhasil dibatalkan, sesi dikembalikan",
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


@router.post("/purchase", deprecated=True)
def purchase_pt_package(auth: dict = Depends(verify_bearer_token)):
    """Legacy endpoint (removed): it activated a paid PT package without any payment.

    PT packages must be bought through the shop checkout
    (POST /api/member/transactions) so payment is verified first.
    """
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail={
            "error_code": "ENDPOINT_REMOVED",
            "message": "Pembelian paket PT dilakukan melalui menu Shop",
        },
    )
