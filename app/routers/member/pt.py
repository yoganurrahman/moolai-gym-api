"""
Member PT Router - Personal Training for members
"""
import json
import logging
from datetime import datetime, date, time, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel, Field

from app.services.branch_closure import closed_dates
from app.db import get_db_connection
from app.middleware import verify_bearer_token, get_branch_id, require_branch_id
from app.services.pt_service import (
    get_setting_int,
    create_pt_booking,
    cancel_pt_booking as svc_cancel_pt_booking,
    booking_start_dt,
    to_time,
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


# ============== Slot helpers (shared by availability endpoints) ==============

DEFAULT_OPENING = time(6, 0)
DEFAULT_CLOSING = time(22, 0)
SLOT_STEP_MINUTES = 60


def _group_slots(rows):
    """Group booking rows by date -> [{start_time, end_time}] (availability format)."""
    grouped = {}
    for slot in rows:
        grouped.setdefault(str(slot["booking_date"]), []).append({
            "start_time": str(slot["start_time"]),
            "end_time": str(slot["end_time"]),
        })
    return grouped


def _branch_hours(cursor, branch_id: Optional[int]):
    """Opening / closing time of the branch (defaults 06:00-22:00)."""
    opening, closing = DEFAULT_OPENING, DEFAULT_CLOSING
    if branch_id:
        cursor.execute("SELECT opening_time, closing_time FROM branches WHERE id = %s", (branch_id,))
        row = cursor.fetchone()
        if row:
            opening = to_time(row.get("opening_time")) or opening
            closing = to_time(row.get("closing_time")) or closing
    return opening, closing


def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def _free_slots_for_day(day: date, busy: list, *, opening: time, closing: time,
                        duration: int, now: datetime) -> list:
    """Free hourly start times ("HH:MM") on [day].

    A slot is free when [start, start+duration) fits inside opening hours,
    starts in the future and does not overlap any busy (start, end) interval
    (standard overlap test, same as the booking endpoint).
    """
    open_m, close_m = _minutes(opening), _minutes(closing)
    if close_m == 0:
        close_m = 24 * 60
    # Hourly grid starting at the first full hour >= opening
    first = ((open_m + SLOT_STEP_MINUTES - 1) // SLOT_STEP_MINUTES) * SLOT_STEP_MINUTES
    out = []
    start = first
    while start + duration <= min(close_m, 24 * 60):
        end = start + duration
        slot_dt = datetime.combine(day, time(start // 60, start % 60))
        if slot_dt > now and not any(bs < end and be > start for bs, be in busy):
            out.append(f"{start // 60:02d}:{start % 60:02d}")
        start += SLOT_STEP_MINUTES
    return out


# ============== Endpoints ==============

@router.get("/packages")
def get_pt_packages(auth: dict = Depends(verify_bearer_token)):
    """Get available PT packages"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT id, name, description, session_count, price, valid_days,
                   COALESCE(session_duration, 60) AS session_duration, trainer_id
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
        cancel_hours = get_setting_int(cursor, "pt_cancel_hours", 2)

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
                "pt_cancel_hours": cancel_hours,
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
                   COALESCE(t.experience_years, 0) AS experience_years,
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
            GROUP BY t.id, t.specialization, t.bio, t.certifications, t.experience_years,
                     u.name, u.email, u.phone, u.avatar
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


@router.get("/trainers/availability-summary")
def get_trainers_availability_summary(
    date_param: Optional[date] = Query(None, alias="date"),
    days: int = Query(1, ge=1, le=14),
    trainer_id: Optional[int] = Query(None),
    branch_id: Optional[int] = Depends(get_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """Free-slot summary per trainer in the branch for [date, date+days).

    Same rules as the availability endpoint + booking endpoint: hourly slots
    within the branch opening hours, duration = session_duration of the
    member's package for that trainer (soonest-expiring valid one, default 60),
    trainer bookings checked across ALL branches, the member's own PT bookings
    excluded, past start times excluded, dates beyond pt_booking_advance_days
    return no slots. All trainers are computed from one batch of queries.
    """
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        today = date.today()
        date_from = date_param or today
        if date_from < today:
            date_from = today
        date_to = date_from + timedelta(days=days - 1)
        advance_days = get_setting_int(cursor, "pt_booking_advance_days", 14)
        last_bookable = today + timedelta(days=advance_days)
        opening, closing = _branch_hours(cursor, branch_id)

        # Trainers (active, in branch)
        params = []
        join = ""
        where = "t.is_active = 1"
        if branch_id:
            join = " JOIN trainer_branches tb ON tb.trainer_id = t.id AND tb.branch_id = %s"
            params.append(branch_id)
        if trainer_id:
            where += " AND t.id = %s"
            params.append(trainer_id)
        cursor.execute(
            f"""
            SELECT t.id, u.name FROM trainers t{join}
            JOIN users u ON u.id = t.user_id
            WHERE {where}
            ORDER BY u.name ASC
            """,
            params,
        )
        trainers = cursor.fetchall()
        trainer_ids = [t["id"] for t in trainers]

        busy_trainer = {}  # (trainer_id, date) -> [(start_m, end_m)]
        if trainer_ids:
            placeholders = ", ".join(["%s"] * len(trainer_ids))
            cursor.execute(
                f"""
                SELECT trainer_id, booking_date, start_time, end_time
                FROM pt_bookings
                WHERE trainer_id IN ({placeholders})
                  AND booking_date BETWEEN %s AND %s
                  AND status IN ('booked', 'attended')
                """,
                trainer_ids + [date_from, date_to],
            )
            for r in cursor.fetchall():
                busy_trainer.setdefault((r["trainer_id"], r["booking_date"]), []).append(
                    (_minutes(to_time(r["start_time"])), _minutes(to_time(r["end_time"])))
                )

        # Member's own PT bookings (any trainer / branch)
        cursor.execute(
            """
            SELECT booking_date, start_time, end_time FROM pt_bookings
            WHERE user_id = %s AND booking_date BETWEEN %s AND %s
              AND status IN ('booked', 'attended')
            """,
            (auth["user_id"], date_from, date_to),
        )
        busy_me = {}
        for r in cursor.fetchall():
            busy_me.setdefault(r["booking_date"], []).append(
                (_minutes(to_time(r["start_time"])), _minutes(to_time(r["end_time"])))
            )

        # Session duration per trainer from the member's valid packages
        cursor.execute(
            """
            SELECT mps.trainer_id, COALESCE(pp.session_duration, 60) AS session_duration
            FROM member_pt_sessions mps
            JOIN pt_packages pp ON pp.id = mps.pt_package_id
            WHERE mps.user_id = %s AND mps.status = 'active'
              AND mps.used_sessions < mps.total_sessions
              AND mps.expire_date >= CURDATE()
            ORDER BY mps.expire_date ASC, mps.id ASC
            """,
            (auth["user_id"],),
        )
        duration_by_trainer = {}
        any_trainer_duration = None
        for r in cursor.fetchall():
            d = int(r["session_duration"] or 60)
            if r["trainer_id"] is None:
                if any_trainer_duration is None:
                    any_trainer_duration = d
            elif r["trainer_id"] not in duration_by_trainer:
                duration_by_trainer[r["trainer_id"]] = d

        now = datetime.now()
        dates = [date_from + timedelta(days=i) for i in range(days)]
        closed = closed_dates(cursor, branch_id, date_from, date_to)
        result = []
        for t in trainers:
            duration = duration_by_trainer.get(t["id"]) or any_trainer_duration or 60
            per_day = []
            for d in dates:
                if d > last_bookable or d in closed:
                    slots = []
                else:
                    busy = busy_trainer.get((t["id"], d), []) + busy_me.get(d, [])
                    slots = _free_slots_for_day(
                        d, busy, opening=opening, closing=closing, duration=duration, now=now,
                    )
                per_day.append({
                    "date": str(d),
                    "free_slots_count": len(slots),
                    "free_slots": slots,
                    "closed_reason": closed.get(d),
                })
            first = per_day[0]
            result.append({
                "trainer_id": t["id"],
                "trainer_name": t["name"],
                "session_duration": duration,
                "free_slots_count": first["free_slots_count"],
                "next_free_slots": first["free_slots"][:3],
                "days": per_day,
            })

        return {
            "success": True,
            "data": {
                "date": str(date_from),
                "days": days,
                "opening_time": opening.strftime("%H:%M"),
                "closing_time": closing.strftime("%H:%M"),
                "slot_minutes": SLOT_STEP_MINUTES,
                "booking_advance_days": advance_days,
                "trainers": result,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting availability summary: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_AVAILABILITY_SUMMARY_FAILED", "message": str(e)},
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
        booked_by_date = _group_slots(cursor.fetchall())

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
        my_by_date = _group_slots(cursor.fetchall())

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
    history: bool = Query(False),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    auth: dict = Depends(verify_bearer_token),
):
    """Get my PT bookings.

    history=true: finished sessions (attended / no_show / cancelled, or the
    given ?status=), newest first, paged, plus overall `stats` counts.
    `upcoming_only` is ignored in history mode.
    """
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        where_clauses = ["pb.user_id = %s"]
        params = [auth["user_id"]]

        if history:
            if status_filter and status_filter not in ("all", "booked"):
                where_clauses.append("pb.status = %s")
                params.append(status_filter)
            else:
                where_clauses.append("pb.status IN ('attended', 'no_show', 'cancelled')")
        elif status_filter and status_filter != "all":
            where_clauses.append("pb.status = %s")
            params.append(status_filter)
        elif not status_filter:
            where_clauses.append("pb.status = 'booked'")

        if upcoming_only and not history:
            where_clauses.append("pb.booking_date >= %s")
            params.append(date.today())

        where_sql = " WHERE " + " AND ".join(where_clauses)

        # Count
        cursor.execute(f"SELECT COUNT(*) as total FROM pt_bookings pb{where_sql}", params)
        total = cursor.fetchone()["total"]

        # Get data
        offset = (page - 1) * limit
        order_sql = (
            "pb.booking_date DESC, pb.start_time DESC, pb.id DESC"
            if history else "pb.booking_date ASC, pb.start_time ASC"
        )
        cursor.execute(
            f"""
            SELECT pb.*, u.name as trainer_name, pp.name as package_name,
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
            LEFT JOIN member_pt_sessions mps ON pb.member_pt_session_id = mps.id
            LEFT JOIN pt_packages pp ON mps.pt_package_id = pp.id
            {where_sql}
            ORDER BY {order_sql}
            LIMIT %s OFFSET %s
            """,
            params + [limit, offset],
        )
        bookings = cursor.fetchall()

        for b in bookings:
            b["start_time"] = str(b["start_time"])
            b["end_time"] = str(b["end_time"])

        extra = {}
        if history:
            cursor.execute(
                """
                SELECT status, COUNT(*) AS cnt FROM pt_bookings
                WHERE user_id = %s AND status IN ('attended', 'no_show', 'cancelled')
                GROUP BY status
                """,
                (auth["user_id"],),
            )
            counts = {r["status"]: int(r["cnt"]) for r in cursor.fetchall()}
            extra["stats"] = {
                "attended": counts.get("attended", 0),
                "no_show": counts.get("no_show", 0),
                "cancelled": counts.get("cancelled", 0),
            }

        return {
            "success": True,
            **extra,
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
        if not svc_cancel_pt_booking(cursor, booking_id, reason="Dibatalkan member", refund=True,
                                     cancelled_by="member"):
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
