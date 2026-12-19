"""
Member Classes Router - Class schedules and booking for members
"""
import logging
import uuid
from datetime import datetime, date, timedelta, time as dtime
from typing import Optional

from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel, Field
from pymysql.err import IntegrityError, OperationalError

from app.db import get_db_connection
from app.middleware import verify_bearer_token, get_branch_id, require_branch_id

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/classes", tags=["Member - Classes"])


# ============== Request Models ==============

class BookClassRequest(BaseModel):
    schedule_id: int
    class_date: date


class PurchaseClassPassRequest(BaseModel):
    class_package_id: int
    payment_method: str = Field(..., pattern=r"^(cash|transfer|qris|card|ewallet)$")


# ============== Helper Functions ==============

def _generate_transaction_code():
    return f"TRX-{datetime.now().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:4].upper()}"


# ============== Shared class-booking helpers (also used by CMS router) ==============
#
# Seat rule (single source of truth): a booking occupies a seat while its status
# is booked, attended or no_show. Only cancelled bookings free the seat.
OCCUPYING_STATUSES_SQL = "('booked', 'attended', 'no_show')"


def to_time(value):
    """Normalise a MySQL TIME (timedelta) / 'HH:MM[:SS]' string into datetime.time."""
    if isinstance(value, timedelta):
        return (datetime.min + value).time()
    if isinstance(value, str):
        parts = [int(p) for p in value.split(":")]
        while len(parts) < 3:
            parts.append(0)
        return dtime(parts[0], parts[1], parts[2])
    return value


def class_start_datetime(class_date: date, start_time) -> datetime:
    return datetime.combine(class_date, to_time(start_time))


def dow_sunday0(d: date) -> int:
    """Python weekday (0=Mon) -> schedule convention (0=Sun..6=Sat)."""
    return (d.weekday() + 1) % 7


def get_int_setting(cursor, key: str, default: int) -> int:
    cursor.execute("SELECT value FROM settings WHERE `key` = %s", (key,))
    row = cursor.fetchone()
    try:
        if row and row.get("value") not in (None, ""):
            return int(row["value"])
    except (TypeError, ValueError):
        pass
    return default


def lock_schedule(cursor, schedule_id: int):
    """Lock the schedule row (serialises every seat/credit change for this class)."""
    cursor.execute(
        """
        SELECT cs.*, ct.name AS class_name, ct.is_active AS class_type_active
        FROM class_schedules cs
        JOIN class_types ct ON cs.class_type_id = ct.id
        WHERE cs.id = %s
        FOR UPDATE OF cs
        """,
        (schedule_id,),
    )
    return cursor.fetchone()


def count_occupied_seats(cursor, schedule_id: int, class_date: date) -> int:
    cursor.execute(
        f"""
        SELECT COUNT(*) AS cnt FROM class_bookings
        WHERE schedule_id = %s AND class_date = %s AND status IN {OCCUPYING_STATUSES_SQL}
        """,
        (schedule_id, class_date),
    )
    return int(cursor.fetchone()["cnt"])


def _bad_request(code: str, message: str, http_status=status.HTTP_400_BAD_REQUEST):
    return HTTPException(status_code=http_status, detail={"error_code": code, "message": message})


def validate_booking_window(cursor, schedule: dict, class_date: date):
    """Same rules for member and staff bookings: right weekday, not past, not started,
    and not beyond `class_booking_advance_days`."""
    if dow_sunday0(class_date) != schedule["day_of_week"]:
        raise _bad_request("INVALID_DATE", "Tanggal tidak sesuai dengan jadwal kelas")
    today = date.today()
    if class_date < today:
        raise _bad_request("PAST_DATE", "Tidak bisa booking kelas yang sudah lewat")
    if datetime.now() >= class_start_datetime(class_date, schedule["start_time"]):
        raise _bad_request("CLASS_STARTED", "Kelas sudah dimulai, tidak bisa booking")
    max_advance_days = get_int_setting(cursor, "class_booking_advance_days", 7)
    if class_date > today + timedelta(days=max_advance_days):
        raise _bad_request("TOO_FAR_ADVANCE", f"Booking maksimal H-{max_advance_days}")


def list_class_access_options(cursor, user_id: int, class_type_id: Optional[int],
                              class_date: date, lock: bool = False):
    """Valid class-access sources for `user_id` on `class_date`, in consumption order.

    Membership: status active, package include_classes=1, the membership period covers
      the class date (start_date <= class_date <= end_date; a future-start membership
      created by an extension purchase therefore only covers classes in its own period),
      not expired today, and class quota left (NULL = unlimited).
    Class pass: status active, classes left, expire_date >= today and >= class_date,
      and package class_type_id NULL (all types) or equal to the class type.
    """
    options = []
    lock_mm = " FOR UPDATE OF mm" if lock else ""
    cursor.execute(
        f"""
        SELECT mm.id, mm.class_remaining, mm.start_date, mm.end_date,
               mp.name AS package_name
        FROM member_memberships mm
        JOIN membership_packages mp ON mm.package_id = mp.id
        WHERE mm.user_id = %s AND mm.status = 'active' AND mp.include_classes = 1
          AND mm.start_date <= %s
          AND (mm.end_date IS NULL OR (mm.end_date >= %s AND mm.end_date >= CURDATE()))
          AND (mm.class_remaining IS NULL OR mm.class_remaining > 0)
        ORDER BY (mm.class_remaining IS NULL) DESC, mm.end_date ASC, mm.id ASC
        {lock_mm}
        """,
        (user_id, class_date, class_date),
    )
    for m in cursor.fetchall():
        options.append({
            "access_type": "membership",
            "id": m["id"],
            "name": m["package_name"],
            "unlimited": m["class_remaining"] is None,
            "remaining": m["class_remaining"],
            "valid_until": str(m["end_date"]) if m["end_date"] else None,
            "class_type_id": None,
        })

    type_clause = ""
    params = [user_id, class_date]
    if class_type_id is not None:
        type_clause = " AND (cp.class_type_id IS NULL OR cp.class_type_id = %s)"
        params.append(class_type_id)
    lock_mcp = " FOR UPDATE OF mcp" if lock else ""
    cursor.execute(
        f"""
        SELECT mcp.id, mcp.total_classes, mcp.used_classes, mcp.expire_date,
               (mcp.total_classes - mcp.used_classes) AS remaining,
               cp.name AS package_name, cp.class_type_id
        FROM member_class_passes mcp
        JOIN class_packages cp ON mcp.class_package_id = cp.id
        WHERE mcp.user_id = %s AND mcp.status = 'active'
          AND mcp.used_classes < mcp.total_classes
          AND mcp.expire_date >= CURDATE() AND mcp.expire_date >= %s
          {type_clause}
        ORDER BY (cp.class_type_id IS NULL) ASC, mcp.expire_date ASC, mcp.id ASC
        {lock_mcp}
        """,
        params,
    )
    for p in cursor.fetchall():
        options.append({
            "access_type": "class_pass",
            "id": p["id"],
            "name": p["package_name"],
            "unlimited": False,
            "remaining": int(p["remaining"]),
            "total": p["total_classes"],
            "valid_until": str(p["expire_date"]) if p["expire_date"] else None,
            "class_type_id": p["class_type_id"],
        })
    return options


def consume_access(cursor, option: dict) -> bool:
    """Deduct one class credit with a guarded UPDATE. Returns False if it lost a race."""
    if option["access_type"] == "membership":
        if option["unlimited"]:
            return True
        cursor.execute(
            "UPDATE member_memberships SET class_remaining = class_remaining - 1 "
            "WHERE id = %s AND status = 'active' AND class_remaining > 0",
            (option["id"],),
        )
        return cursor.rowcount == 1
    cursor.execute(
        "UPDATE member_class_passes SET used_classes = used_classes + 1 "
        "WHERE id = %s AND status = 'active' AND used_classes < total_classes",
        (option["id"],),
    )
    return cursor.rowcount == 1


def refund_booking_credit(cursor, booking: dict):
    """Give back the credit a booking consumed (membership quota or class pass)."""
    if booking.get("access_type") == "membership" and booking.get("membership_id"):
        # Unlimited memberships (class_remaining NULL) have nothing to refund.
        cursor.execute(
            "UPDATE member_memberships SET class_remaining = class_remaining + 1 "
            "WHERE id = %s AND class_remaining IS NOT NULL",
            (booking["membership_id"],),
        )
    elif booking.get("access_type") == "class_pass" and booking.get("class_pass_id"):
        cursor.execute(
            """
            UPDATE member_class_passes
            SET used_classes = used_classes - 1,
                status = CASE WHEN status = 'completed' AND expire_date >= CURDATE()
                              THEN 'active' ELSE status END
            WHERE id = %s AND used_classes > 0
            """,
            (booking["class_pass_id"],),
        )


def cancel_and_refund_bookings(cursor, bookings, reason: str) -> int:
    """Cancel (status booked only, guarded) and refund each booking. Returns count."""
    cancelled = 0
    now = datetime.now()
    for b in bookings:
        cursor.execute(
            """
            UPDATE class_bookings
            SET status = 'cancelled', cancelled_at = %s, cancellation_reason = %s, updated_at = %s
            WHERE id = %s AND status = 'booked'
            """,
            (now, (reason or "")[:255] or None, now, b["id"]),
        )
        if cursor.rowcount == 1:
            refund_booking_credit(cursor, b)
            cancelled += 1
    return cancelled


def lock_future_booked(cursor, where_sql: str, params) -> list:
    """Lock `booked` bookings whose class has not started yet, filtered by where_sql."""
    cursor.execute(
        f"""
        SELECT cb.id, cb.user_id, cb.schedule_id, cb.class_date, cb.access_type,
               cb.membership_id, cb.class_pass_id
        FROM class_bookings cb
        JOIN class_schedules cs ON cb.schedule_id = cs.id
        WHERE cb.status = 'booked'
          AND TIMESTAMP(cb.class_date, cs.start_time) > NOW()
          AND {where_sql}
        FOR UPDATE OF cb
        """,
        params,
    )
    return cursor.fetchall()


def get_cancelled_sessions(cursor, schedule_ids, date_from: date, date_to: date) -> dict:
    """{(schedule_id, 'YYYY-MM-DD'): reason} for sessions cancelled by staff."""
    if not schedule_ids:
        return {}
    placeholders = ",".join(["%s"] * len(schedule_ids))
    cursor.execute(
        f"""
        SELECT schedule_id, class_date, reason FROM class_session_cancellations
        WHERE schedule_id IN ({placeholders}) AND class_date BETWEEN %s AND %s
        """,
        list(schedule_ids) + [date_from, date_to],
    )
    return {(r["schedule_id"], str(r["class_date"])): r["reason"] for r in cursor.fetchall()}


def perform_class_booking(conn, cursor, *, user_id: int, schedule_id: int, class_date: date,
                          branch_id: Optional[int] = None, preferred_access: Optional[dict] = None,
                          for_staff: bool = False) -> dict:
    """Book one seat in one transaction (schedule row locked, credit rows locked,
    guarded updates). Caller must commit. Raises HTTPException on business errors."""
    subject = "Member" if for_staff else "Kamu"

    schedule = lock_schedule(cursor, schedule_id)
    if not schedule or not schedule["is_active"] or not schedule["class_type_active"]:
        raise _bad_request("SCHEDULE_NOT_FOUND", "Jadwal kelas tidak ditemukan", status.HTTP_404_NOT_FOUND)

    if branch_id and schedule["branch_id"] != branch_id:
        raise _bad_request(
            "BRANCH_MISMATCH",
            "Jadwal kelas ini berada di cabang lain. Pilih cabang yang sesuai terlebih dahulu.",
        )

    validate_booking_window(cursor, schedule, class_date)

    if get_cancelled_sessions(cursor, [schedule_id], class_date, class_date):
        raise _bad_request("SESSION_CANCELLED", "Sesi kelas ini dibatalkan oleh studio")

    # Plain read: same user/schedule/date is already serialised by the schedule lock and
    # the unique key catches anything else (a locking read here would take gap locks and
    # deadlock with the same member booking another schedule concurrently).
    cursor.execute(
        """
        SELECT id, status FROM class_bookings
        WHERE user_id = %s AND schedule_id = %s AND class_date = %s
        """,
        (user_id, schedule_id, class_date),
    )
    existing = cursor.fetchone()
    if existing and existing["status"] != "cancelled":
        raise _bad_request(
            "ALREADY_BOOKED",
            "Member sudah booking kelas ini" if for_staff else "Anda sudah booking kelas ini",
        )
    reactivate_id = existing["id"] if existing else None

    new_start, new_end = schedule["start_time"], schedule["end_time"]
    cursor.execute(
        """
        SELECT cb.id, ct.name AS class_name
        FROM class_bookings cb
        JOIN class_schedules cs ON cb.schedule_id = cs.id
        JOIN class_types ct ON cs.class_type_id = ct.id
        WHERE cb.user_id = %s AND cb.class_date = %s AND cb.status != 'cancelled'
          AND cb.schedule_id != %s
          AND cs.start_time < %s AND cs.end_time > %s
        """,
        (user_id, class_date, schedule_id, new_end, new_start),
    )
    overlap = cursor.fetchone()
    if overlap:
        raise _bad_request(
            "CLASS_TIME_CONFLICT",
            f"{subject} sudah memiliki kelas '{overlap['class_name']}' pada waktu tersebut",
        )

    cursor.execute(
        """
        SELECT pb.id FROM pt_bookings pb
        WHERE pb.user_id = %s AND pb.booking_date = %s AND pb.status IN ('booked', 'attended')
          AND pb.start_time < %s AND pb.end_time > %s
        """,
        (user_id, class_date, new_end, new_start),
    )
    if cursor.fetchone():
        raise _bad_request("PT_TIME_CONFLICT", f"{subject} sudah memiliki sesi PT pada waktu tersebut")

    if count_occupied_seats(cursor, schedule_id, class_date) >= schedule["capacity"]:
        raise _bad_request("CLASS_FULL", "Kelas sudah penuh")

    options = list_class_access_options(cursor, user_id, schedule["class_type_id"], class_date, lock=True)
    if preferred_access:
        options = [
            o for o in options
            if o["access_type"] == preferred_access.get("access_type")
            and o["id"] == preferred_access.get("id")
        ]
        if not options:
            raise _bad_request(
                "INVALID_ACCESS",
                "Akses yang dipilih tidak berlaku untuk kelas ini (habis, kedaluwarsa, atau beda tipe kelas)",
            )

    chosen = None
    for opt in options:
        if consume_access(cursor, opt):
            chosen = opt
            break
    if not chosen:
        raise _bad_request(
            "NO_CLASS_ACCESS",
            "Member tidak memiliki akses kelas yang berlaku untuk jadwal ini (membership/class pass)"
            if for_staff else
            "Anda tidak memiliki akses kelas yang berlaku untuk kelas ini. "
            "Silakan beli class pass atau upgrade membership.",
        )

    membership_id = chosen["id"] if chosen["access_type"] == "membership" else None
    class_pass_id = chosen["id"] if chosen["access_type"] == "class_pass" else None
    now = datetime.now()
    if reactivate_id:
        cursor.execute(
            """
            UPDATE class_bookings
            SET branch_id = %s, access_type = %s, membership_id = %s, class_pass_id = %s,
                status = 'booked', booked_at = %s, cancelled_at = NULL, cancellation_reason = NULL,
                attended_at = NULL, completed_by = NULL, updated_at = %s
            WHERE id = %s AND status = 'cancelled'
            """,
            (schedule["branch_id"], chosen["access_type"], membership_id, class_pass_id,
             now, now, reactivate_id),
        )
        if cursor.rowcount != 1:
            raise _bad_request(
                "ALREADY_BOOKED",
                "Member sudah booking kelas ini" if for_staff else "Anda sudah booking kelas ini",
            )
        booking_id = reactivate_id
    else:
        cursor.execute(
            """
            INSERT INTO class_bookings
            (branch_id, user_id, schedule_id, class_date, access_type, membership_id, class_pass_id,
             status, booked_at, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'booked', %s, %s)
            """,
            (schedule["branch_id"], user_id, schedule_id, class_date, chosen["access_type"],
             membership_id, class_pass_id, now, now),
        )
        booking_id = cursor.lastrowid

    return {
        "booking_id": booking_id,
        "class_name": schedule["class_name"],
        "class_date": str(class_date),
        "start_time": str(schedule["start_time"]),
        "room": schedule["room"],
        "access_type": chosen["access_type"],
        "access_name": chosen["name"],
    }


def is_duplicate_key_error(e: Exception) -> bool:
    return isinstance(e, IntegrityError) and bool(e.args) and e.args[0] == 1062


def is_retryable_lock_error(e: Exception) -> bool:
    """InnoDB deadlock (1213) / lock wait timeout (1205): safe to retry the whole transaction."""
    return isinstance(e, OperationalError) and bool(e.args) and e.args[0] in (1213, 1205)


# ============== Endpoints ==============

@router.get("/types")
def get_class_types(
    include_stats: bool = Query(False),
    limit: int = Query(10, ge=1, le=50),
    auth: dict = Depends(verify_bearer_token)
):
    """Get all available class types with optional popularity stats"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        if include_stats:
            # Enhanced query with booking statistics for popularity ranking
            cursor.execute(
                """
                SELECT
                    ct.id, ct.name, ct.description, ct.default_duration,
                    ct.color,
                    (SELECT file_path FROM images
                     WHERE category = 'class'
                       AND reference_id = ct.id
                     ORDER BY sort_order ASC, id ASC
                     LIMIT 1) as image,
                    COUNT(cb.id) as total_bookings
                FROM class_types ct
                LEFT JOIN class_schedules cs ON ct.id = cs.class_type_id
                LEFT JOIN class_bookings cb ON cs.id = cb.schedule_id
                    AND cb.status IN ('booked', 'attended', 'no_show')
                WHERE ct.is_active = 1
                GROUP BY ct.id, ct.name, ct.description, ct.default_duration, ct.color
                ORDER BY total_bookings DESC, ct.name ASC
                LIMIT %s
                """,
                (limit,)
            )
        else:
            # Original simple query (backward compatible)
            cursor.execute(
                """
                SELECT id, name, description, default_duration, color,
                       (SELECT file_path FROM images
                        WHERE category = 'class'
                          AND reference_id = class_types.id
                          AND is_active = 1
                        ORDER BY sort_order ASC, id ASC
                        LIMIT 1) as image
                FROM class_types
                WHERE is_active = 1
                ORDER BY name ASC
                """
            )

        class_types = cursor.fetchall()

        return {
            "success": True,
            "data": class_types,
        }

    except Exception as e:
        logger.error(f"Error getting class types: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_CLASS_TYPES_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/types/{class_type_id}")
def get_class_type_detail(
    class_type_id: int,
    branch_id: Optional[int] = Depends(get_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """Get class type detail with images, upcoming schedules, and user access info"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # 1. Get class type
        cursor.execute(
            """
            SELECT id, name, description, default_duration, color
            FROM class_types
            WHERE id = %s AND is_active = 1
            """,
            (class_type_id,),
        )
        class_type = cursor.fetchone()
        if not class_type:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "CLASS_TYPE_NOT_FOUND", "message": "Kelas tidak ditemukan"},
            )

        # 2. Get all images
        cursor.execute(
            """
            SELECT file_path, title, sort_order
            FROM images
            WHERE category = 'class' AND reference_id = %s AND is_active = 1
            ORDER BY sort_order ASC, id ASC
            """,
            (class_type_id,),
        )
        images = cursor.fetchall()

        # 3. Get upcoming schedules within the booking window (class_booking_advance_days)
        advance_days = get_int_setting(cursor, "class_booking_advance_days", 7)
        date_from = date.today()
        date_to = date_from + timedelta(days=advance_days)

        where_clauses = ["cs.is_active = 1", "cs.class_type_id = %s"]
        params = [class_type_id]

        if branch_id:
            where_clauses.append("cs.branch_id = %s")
            params.append(branch_id)

        where_sql = " WHERE " + " AND ".join(where_clauses)

        cursor.execute(
            f"""
            SELECT cs.id, cs.day_of_week, cs.start_time, cs.end_time,
                   cs.capacity, cs.room,
                   u.name as trainer_name,
                   br.name as branch_name, br.code as branch_code
            FROM class_schedules cs
            LEFT JOIN trainers t ON cs.trainer_id = t.id
            LEFT JOIN users u ON t.user_id = u.id
            LEFT JOIN branches br ON cs.branch_id = br.id
            {where_sql}
            ORDER BY cs.day_of_week ASC, cs.start_time ASC
            """,
            params,
        )
        schedules = cursor.fetchall()

        # Collect all schedule IDs for batch queries
        schedule_ids = [s["id"] for s in schedules]

        # Batch: booking counts per (schedule_id, class_date)
        booking_counts = {}
        user_bookings = {}
        if schedule_ids:
            placeholders = ",".join(["%s"] * len(schedule_ids))

            cursor.execute(
                f"""
                SELECT schedule_id, class_date, COUNT(*) as booked
                FROM class_bookings
                WHERE schedule_id IN ({placeholders})
                  AND class_date BETWEEN %s AND %s
                  AND status IN ('booked', 'attended', 'no_show')
                GROUP BY schedule_id, class_date
                """,
                schedule_ids + [date_from, date_to],
            )
            for row in cursor.fetchall():
                key = (row["schedule_id"], str(row["class_date"]))
                booking_counts[key] = row["booked"]

            # Batch: user's bookings
            cursor.execute(
                f"""
                SELECT id, schedule_id, class_date
                FROM class_bookings
                WHERE user_id = %s
                  AND schedule_id IN ({placeholders})
                  AND class_date BETWEEN %s AND %s
                  AND status != 'cancelled'
                """,
                [auth["user_id"]] + schedule_ids + [date_from, date_to],
            )
            for row in cursor.fetchall():
                key = (row["schedule_id"], str(row["class_date"]))
                user_bookings[key] = row["id"]

        cancelled_sessions = get_cancelled_sessions(cursor, schedule_ids, date_from, date_to)

        # Build schedule list with dates
        upcoming = []
        current_date = date_from
        while current_date <= date_to:
            day_of_week_sunday = (current_date.weekday() + 1) % 7

            for schedule in schedules:
                if schedule["day_of_week"] == day_of_week_sunday:
                    key = (schedule["id"], str(current_date))
                    booked = booking_counts.get(key, 0)
                    user_booking_id = user_bookings.get(key)
                    capacity = schedule["capacity"]

                    # Class already started (booking closed)
                    is_past = datetime.now() >= class_start_datetime(current_date, schedule["start_time"])
                    is_full = booked >= capacity
                    is_cancelled = key in cancelled_sessions

                    upcoming.append({
                        "id": schedule["id"],
                        "class_date": str(current_date),
                        "start_time": str(schedule["start_time"]),
                        "end_time": str(schedule["end_time"]),
                        "trainer_name": schedule["trainer_name"],
                        "branch_name": schedule["branch_name"],
                        "branch_code": schedule["branch_code"],
                        "room": schedule["room"],
                        "capacity": capacity,
                        "booked_count": booked,
                        "available_slots": max(0, capacity - booked),
                        "is_full": is_full,
                        "is_booked": user_booking_id is not None,
                        "booking_id": user_booking_id,
                        "is_past": is_past,
                        "is_cancelled": is_cancelled,
                        "is_bookable": (
                            not is_past and not is_full and not is_cancelled and user_booking_id is None
                        ),
                    })

            current_date += timedelta(days=1)

        # 4. Check user access (same rules as booking: validity dates, include_classes,
        #    quota/remaining, class pass type restriction)
        options = list_class_access_options(cursor, auth["user_id"], class_type_id, date.today())
        has_membership_access = any(o["access_type"] == "membership" for o in options)
        class_pass_remaining = sum(o["remaining"] for o in options if o["access_type"] == "class_pass")

        access_info = {
            "has_membership_access": has_membership_access,
            "has_class_pass": class_pass_remaining > 0,
            "class_pass_remaining": class_pass_remaining,
            "has_any_access": has_membership_access or class_pass_remaining > 0,
        }

        return {
            "success": True,
            "data": {
                "class_type": class_type,
                "images": images,
                "upcoming_schedules": upcoming,
                "access_info": access_info,
                "booking_advance_days": advance_days,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting class type detail: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_CLASS_TYPE_DETAIL_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/schedules")
def get_class_schedules(
    class_type_id: Optional[int] = Query(None),
    date_from: date = Query(default_factory=date.today),
    date_to: Optional[date] = Query(None),
    branch_id: Optional[int] = Depends(get_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """Get class schedules with availability info"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Default to 7 days range
        if not date_to:
            date_to = date_from + timedelta(days=7)

        where_clauses = ["cs.is_active = 1", "ct.is_active = 1"]
        params = []
        advance_days = get_int_setting(cursor, "class_booking_advance_days", 7)
        last_bookable_date = date.today() + timedelta(days=advance_days)

        if class_type_id:
            where_clauses.append("cs.class_type_id = %s")
            params.append(class_type_id)

        if branch_id:
            where_clauses.append("cs.branch_id = %s")
            params.append(branch_id)

        where_sql = " WHERE " + " AND ".join(where_clauses)

        cursor.execute(
            f"""
            SELECT cs.*,
                   ct.name as class_name, ct.description as class_description, ct.color,
                   COALESCE(
                       (SELECT file_path FROM images
                        WHERE category = 'class' AND reference_id = ct.id AND is_active = 1
                        ORDER BY sort_order ASC, id ASC LIMIT 1),
                       ct.image
                   ) as class_image,
                   u.name as trainer_name,
                   br.name as branch_name, br.code as branch_code
            FROM class_schedules cs
            JOIN class_types ct ON cs.class_type_id = ct.id
            LEFT JOIN trainers t ON cs.trainer_id = t.id
            LEFT JOIN users u ON t.user_id = u.id
            LEFT JOIN branches br ON cs.branch_id = br.id
            {where_sql}
            ORDER BY cs.day_of_week ASC, cs.start_time ASC
            """,
            params,
        )
        schedules = cursor.fetchall()
        cancelled_sessions = get_cancelled_sessions(
            cursor, [s["id"] for s in schedules], date_from, date_to
        )

        # Build schedule list with dates
        result = []
        current_date = date_from
        while current_date <= date_to:
            day_of_week = current_date.weekday()
            # Convert to Sunday=0 format
            day_of_week_sunday = (day_of_week + 1) % 7

            for schedule in schedules:
                if schedule["day_of_week"] == day_of_week_sunday:
                    # Get booking count for this date
                    cursor.execute(
                        """
                        SELECT COUNT(*) as booked
                        FROM class_bookings
                        WHERE schedule_id = %s AND class_date = %s AND status IN ('booked', 'attended', 'no_show')
                        """,
                        (schedule["id"], current_date),
                    )
                    booked = cursor.fetchone()["booked"]

                    # Check if user already booked
                    cursor.execute(
                        """
                        SELECT id FROM class_bookings
                        WHERE user_id = %s AND schedule_id = %s AND class_date = %s AND status != 'cancelled'
                        """,
                        (auth["user_id"], schedule["id"], current_date),
                    )
                    user_booking = cursor.fetchone()

                    # Class already started (booking closed)
                    is_past = datetime.now() >= class_start_datetime(current_date, schedule["start_time"])
                    is_full = booked >= schedule["capacity"]
                    is_cancelled = (schedule["id"], str(current_date)) in cancelled_sessions

                    schedule_copy = {
                        "id": schedule["id"],
                        "class_type_id": schedule["class_type_id"],
                        "class_name": schedule["class_name"],
                        "class_description": schedule["class_description"],
                        "class_image": schedule["class_image"],
                        "color": schedule["color"],
                        "trainer_name": schedule["trainer_name"],
                        "branch_name": schedule["branch_name"],
                        "branch_code": schedule["branch_code"],
                        "start_time": str(schedule["start_time"]),
                        "end_time": str(schedule["end_time"]),
                        "room": schedule["room"],
                        "capacity": schedule["capacity"],
                        "class_date": str(current_date),
                        "booked_count": booked,
                        "available_slots": max(0, schedule["capacity"] - booked),
                        "is_full": is_full,
                        "is_booked": user_booking is not None,
                        "booking_id": user_booking["id"] if user_booking else None,
                        "is_past": is_past,
                        "is_cancelled": is_cancelled,
                        "is_bookable": (
                            not is_past and not is_full and not is_cancelled and user_booking is None
                            and current_date <= last_bookable_date
                        ),
                    }
                    result.append(schedule_copy)

            current_date += timedelta(days=1)

        return {
            "success": True,
            "data": result,
        }

    except Exception as e:
        logger.error(f"Error getting schedules: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_SCHEDULES_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/my-passes")
def get_my_class_passes(auth: dict = Depends(verify_bearer_token)):
    """Get my active class passes with remaining quota"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT mcp.*, cp.name as package_name
            FROM member_class_passes mcp
            JOIN class_packages cp ON mcp.class_package_id = cp.id
            WHERE mcp.user_id = %s AND mcp.status = 'active' AND mcp.expire_date >= CURDATE()
            ORDER BY mcp.expire_date ASC
            """,
            (auth["user_id"],),
        )
        passes = cursor.fetchall()

        total_remaining = sum(p["remaining_classes"] for p in passes)

        return {
            "success": True,
            "data": {
                "passes": passes,
                "total_remaining": total_remaining,
            },
        }

    except Exception as e:
        logger.error(f"Error getting class passes: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_CLASS_PASSES_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/book")
def book_class(
    request: BookClassRequest,
    auth: dict = Depends(verify_bearer_token),
    branch_id: Optional[int] = Depends(get_branch_id),
):
    """Book a class (seat + credit consumed atomically; must match the selected branch)"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        for attempt in range(3):
            try:
                result = perform_class_booking(
                    conn, cursor,
                    user_id=auth["user_id"],
                    schedule_id=request.schedule_id,
                    class_date=request.class_date,
                    branch_id=branch_id,
                )
                conn.commit()
                break
            except Exception as e:
                if attempt < 2 and is_retryable_lock_error(e):
                    conn.rollback()
                    continue
                raise

        return {
            "success": True,
            "message": "Booking berhasil",
            "data": result,
        }

    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        if is_duplicate_key_error(e):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"error_code": "ALREADY_BOOKED", "message": "Anda sudah booking kelas ini"},
            )
        logger.error(f"Error booking class: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "BOOK_CLASS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.delete("/book/{booking_id}")
def cancel_booking(booking_id: int, auth: dict = Depends(verify_bearer_token)):
    """Cancel a class booking (member, respects class_cancel_hours window)"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        user_id = auth["user_id"]

        cursor.execute(
            """
            SELECT cb.*, cs.start_time
            FROM class_bookings cb
            JOIN class_schedules cs ON cb.schedule_id = cs.id
            WHERE cb.id = %s AND cb.user_id = %s AND cb.status = 'booked'
            FOR UPDATE OF cb
            """,
            (booking_id, user_id),
        )
        booking = cursor.fetchone()

        if not booking:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "BOOKING_NOT_FOUND", "message": "Booking tidak ditemukan"},
            )

        cancel_hours = get_int_setting(cursor, "class_cancel_hours", 1)
        class_datetime = class_start_datetime(booking["class_date"], booking["start_time"])
        if datetime.now() > class_datetime - timedelta(hours=cancel_hours):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error_code": "CANCEL_TOO_LATE",
                    "message": f"Pembatalan harus dilakukan minimal {cancel_hours} jam sebelum kelas",
                },
            )

        if cancel_and_refund_bookings(cursor, [booking], "Dibatalkan oleh member") != 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"error_code": "BOOKING_ALREADY_PROCESSED", "message": "Booking sudah diproses"},
            )

        conn.commit()

        return {
            "success": True,
            "message": "Booking berhasil dibatalkan",
        }

    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error cancelling booking: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "CANCEL_BOOKING_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/my-bookings")
def get_my_bookings(
    status_filter: Optional[str] = Query(None, alias="status"),
    upcoming_only: bool = Query(True),
    include_past: bool = Query(False, description="History mode: all dates, all statuses, newest first"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    auth: dict = Depends(verify_bearer_token),
):
    """Get my class bookings.

    Default: upcoming `booked` bookings. `include_past=true`: full history (every status,
    including past bookings still `booked` that were never marked), newest first.
    """
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        user_id = auth["user_id"]

        where_clauses = ["cb.user_id = %s"]
        params = [user_id]

        if status_filter and status_filter != "all":
            where_clauses.append("cb.status = %s")
            params.append(status_filter)
        elif not status_filter and not include_past:
            where_clauses.append("cb.status = 'booked'")

        if upcoming_only and not include_past:
            where_clauses.append("cb.class_date >= %s")
            params.append(date.today())

        order_sql = (
            "cb.class_date DESC, cs.start_time DESC" if include_past
            else "cb.class_date ASC, cs.start_time ASC"
        )

        where_sql = " WHERE " + " AND ".join(where_clauses)

        # Count total
        cursor.execute(
            f"SELECT COUNT(*) as total FROM class_bookings cb{where_sql}", params
        )
        total = cursor.fetchone()["total"]

        # Get data
        offset = (page - 1) * limit
        cursor.execute(
            f"""
            SELECT cb.*, cs.start_time, cs.end_time, cs.room,
                   cs.class_type_id,
                   ct.name as class_name, ct.color,
                   (SELECT file_path FROM images
                    WHERE category = 'class'
                      AND reference_id = ct.id
                    ORDER BY sort_order ASC, id ASC
                    LIMIT 1) as class_image,
                   u.name as trainer_name,
                   br.name as branch_name, br.code as branch_code
            FROM class_bookings cb
            JOIN class_schedules cs ON cb.schedule_id = cs.id
            JOIN class_types ct ON cs.class_type_id = ct.id
            LEFT JOIN trainers t ON cs.trainer_id = t.id
            LEFT JOIN users u ON t.user_id = u.id
            LEFT JOIN branches br ON cb.branch_id = br.id
            {where_sql}
            ORDER BY {order_sql}
            LIMIT %s OFFSET %s
            """,
            params + [limit, offset],
        )
        bookings = cursor.fetchall()

        cancel_hours = get_int_setting(cursor, "class_cancel_hours", 1)
        now = datetime.now()
        for b in bookings:
            start_dt = class_start_datetime(b["class_date"], b["start_time"])
            end_dt = class_start_datetime(b["class_date"], b["end_time"])
            b["is_past"] = now >= end_dt
            b["can_cancel"] = b["status"] == "booked" and now <= start_dt - timedelta(hours=cancel_hours)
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
        logger.error(f"Error getting bookings: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_BOOKINGS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/packages")
def get_class_packages(auth: dict = Depends(verify_bearer_token)):
    """Get available class packages for purchase"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT id, name, description, class_count, price, valid_days, class_type_id
            FROM class_packages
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
        logger.error(f"Error getting class packages: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_CLASS_PACKAGES_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/packages/purchase")
def purchase_class_pass(
    request: PurchaseClassPassRequest,
    auth: dict = Depends(verify_bearer_token),
    branch_id: int = Depends(require_branch_id),
):
    """Purchase a class pass"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Validate package
        cursor.execute(
            "SELECT * FROM class_packages WHERE id = %s AND is_active = 1",
            (request.class_package_id,),
        )
        package = cursor.fetchone()

        if not package:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "PACKAGE_NOT_FOUND", "message": "Paket kelas tidak ditemukan"},
            )

        # Get tax settings
        cursor.execute("SELECT `key`, `value` FROM settings WHERE `key` IN ('tax_enabled', 'tax_percentage')")
        settings = {row["key"]: row["value"] for row in cursor.fetchall()}
        tax_enabled = settings.get("tax_enabled", "false") == "true"
        tax_percentage = float(settings.get("tax_percentage", "0"))

        # Calculate pricing
        subtotal = float(package["price"])
        tax_amount = subtotal * (tax_percentage / 100) if tax_enabled else 0
        grand_total = subtotal + tax_amount

        # Create transaction
        transaction_code = _generate_transaction_code()
        cursor.execute(
            """
            INSERT INTO transactions
            (transaction_code, user_id, branch_id, subtotal, subtotal_after_discount,
             tax_percentage, tax_amount, grand_total, payment_method, payment_status,
             paid_amount, paid_at, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                transaction_code,
                auth["user_id"],
                branch_id,
                subtotal,
                subtotal,
                tax_percentage if tax_enabled else 0,
                tax_amount,
                grand_total,
                request.payment_method,
                "paid",
                grand_total,
                datetime.now(),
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
                "class_pass",
                package["id"],
                package["name"],
                1,
                subtotal,
                subtotal,
                datetime.now(),
            ),
        )

        # Create member class pass
        start_date = date.today()
        expire_date = start_date + timedelta(days=package["valid_days"])

        cursor.execute(
            """
            INSERT INTO member_class_passes
            (user_id, class_package_id, transaction_id,
             total_classes, used_classes, start_date, expire_date, status, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                auth["user_id"],
                package["id"],
                transaction_id,
                package["class_count"],
                0,
                start_date,
                expire_date,
                "active",
                datetime.now(),
            ),
        )
        class_pass_id = cursor.lastrowid

        conn.commit()

        return {
            "success": True,
            "message": "Class pass berhasil dibeli",
            "data": {
                "class_pass_id": class_pass_id,
                "transaction_id": transaction_id,
                "transaction_code": transaction_code,
                "package_name": package["name"],
                "total_classes": package["class_count"],
                "expire_date": str(expire_date),
                "total_paid": grand_total,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error purchasing class pass: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "CLASS_PASS_PURCHASE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()
