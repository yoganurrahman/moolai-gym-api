"""
CMS Classes Router - Class types, schedules, and booking management
"""
import logging
from datetime import datetime, date, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel, Field

from pymysql.err import IntegrityError

from app.db import get_db_connection
from app.middleware import verify_bearer_token, check_permission, get_branch_id, require_branch_id, get_user_branch_scope
from app.routers.member.classes import (
    OCCUPYING_STATUSES_SQL,
    to_time,
    class_start_datetime,
    get_int_setting,
    lock_schedule,
    list_class_access_options,
    cancel_and_refund_bookings,
    lock_future_booked,
    perform_class_booking,
    is_duplicate_key_error,
    is_retryable_lock_error,
    promote_waitlist,
    promote_waitlist_for_schedule,
    expire_waitlist,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/classes", tags=["CMS - Classes"])


# ============== Request Models ==============

class ClassPackageCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    class_count: int = Field(..., ge=1)
    price: float = Field(..., gt=0)
    valid_days: int = Field(30, ge=1)
    class_type_id: Optional[int] = None


class ClassPackageUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    class_count: Optional[int] = Field(None, ge=1)
    price: Optional[float] = Field(None, gt=0)
    valid_days: Optional[int] = Field(None, ge=1)
    class_type_id: Optional[int] = None


class ClassTypeCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    default_duration: int = Field(60, ge=15, le=180)
    default_capacity: int = Field(20, ge=1, le=100)
    color: str = Field("#3B82F6", pattern=r"^#[0-9A-Fa-f]{6}$")
    is_active: bool = True


class ClassTypeUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    default_duration: Optional[int] = Field(None, ge=15, le=180)
    default_capacity: Optional[int] = Field(None, ge=1, le=100)
    color: Optional[str] = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")
    is_active: Optional[bool] = None
    # Deactivating a type with upcoming bookings requires explicit cancel + refund
    cancel_future_bookings: bool = False
    cancel_reason: Optional[str] = Field(None, max_length=200)


class ClassScheduleCreate(BaseModel):
    branch_id: int
    class_type_id: int
    trainer_id: Optional[int] = None
    name: Optional[str] = None
    day_of_week: int = Field(..., ge=0, le=6)  # 0=Sunday, 6=Saturday
    start_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")  # HH:MM
    end_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    capacity: int = Field(20, ge=1)
    room: Optional[str] = None
    is_active: bool = True


class ClassScheduleUpdate(BaseModel):
    branch_id: Optional[int] = None
    class_type_id: Optional[int] = None
    trainer_id: Optional[int] = None
    name: Optional[str] = None
    day_of_week: Optional[int] = Field(None, ge=0, le=6)
    start_time: Optional[str] = Field(None, pattern=r"^\d{2}:\d{2}$")
    end_time: Optional[str] = Field(None, pattern=r"^\d{2}:\d{2}$")
    capacity: Optional[int] = Field(None, ge=1)
    room: Optional[str] = None
    is_active: Optional[bool] = None
    # Changing day/time/branch/type or deactivating a schedule with upcoming bookings
    # requires explicit cancel + refund of those bookings.
    cancel_future_bookings: bool = False
    cancel_reason: Optional[str] = Field(None, max_length=200)


class BookClassForMemberRequest(BaseModel):
    user_id: int
    schedule_id: int
    class_date: date
    # Optional explicit access source chosen by staff; omitted = automatic
    access_type: Optional[str] = Field(None, pattern=r"^(membership|class_pass)$")
    access_id: Optional[int] = None


class CancelSessionRequest(BaseModel):
    schedule_id: int
    class_date: date
    reason: str = Field(..., min_length=3, max_length=200)


class RevertBookingStatusRequest(BaseModel):
    status: str = Field(..., pattern=r"^(booked|attended|no_show)$")
    reason: Optional[str] = Field(None, max_length=150)


# ============== Helpers ==============

def _http(code: str, message: str, http_status=status.HTTP_400_BAD_REQUEST, **extra):
    return HTTPException(status_code=http_status, detail={"error_code": code, "message": message, **extra})


def _validate_schedule_slot(cursor, *, schedule_id: Optional[int], branch_id: int, class_type_id: int,
                            trainer_id: Optional[int], day_of_week: int, start_time, end_time,
                            room: Optional[str]):
    """Validate an (active) schedule slot: time order, references, duplicates (incl. the
    NULL trainer/room unique-key loophole) and trainer/room overlaps."""
    start_t, end_t = to_time(start_time), to_time(end_time)
    if end_t <= start_t:
        raise _http("INVALID_TIME", "Jam selesai harus setelah jam mulai")

    cursor.execute("SELECT id FROM branches WHERE id = %s AND is_active = 1", (branch_id,))
    if not cursor.fetchone():
        raise _http("INVALID_BRANCH", "Cabang tidak ditemukan atau tidak aktif")
    cursor.execute("SELECT id FROM class_types WHERE id = %s AND is_active = 1", (class_type_id,))
    if not cursor.fetchone():
        raise _http("CLASS_TYPE_NOT_FOUND", "Jenis kelas tidak ditemukan", status.HTTP_404_NOT_FOUND)
    if trainer_id:
        cursor.execute("SELECT id FROM trainers WHERE id = %s AND is_active = 1", (trainer_id,))
        if not cursor.fetchone():
            raise _http("TRAINER_NOT_FOUND", "Trainer tidak ditemukan", status.HTTP_404_NOT_FOUND)

    self_id = schedule_id or 0
    room_norm = (room or "").strip()
    start_s, end_s = start_t.strftime("%H:%M:%S"), end_t.strftime("%H:%M:%S")

    # Exact duplicate (the DB unique key does not catch NULL trainer/room)
    cursor.execute(
        """
        SELECT id FROM class_schedules
        WHERE is_active = 1 AND id != %s AND branch_id = %s AND class_type_id = %s
          AND day_of_week = %s AND start_time = %s
          AND trainer_id <=> %s AND LOWER(TRIM(COALESCE(room, ''))) = LOWER(%s)
        LIMIT 1
        """,
        (self_id, branch_id, class_type_id, day_of_week, start_s, trainer_id, room_norm),
    )
    if cursor.fetchone():
        raise _http("DUPLICATE_SCHEDULE", "Jadwal dengan kombinasi ini sudah ada")

    # Trainer overlap (a trainer cannot teach two classes at once, in any branch)
    if trainer_id:
        cursor.execute(
            """
            SELECT cs.id, ct.name AS class_name, cs.start_time, cs.end_time, b.name AS branch_name
            FROM class_schedules cs
            JOIN class_types ct ON cs.class_type_id = ct.id
            LEFT JOIN branches b ON cs.branch_id = b.id
            WHERE cs.is_active = 1 AND cs.id != %s AND cs.trainer_id = %s AND cs.day_of_week = %s
              AND cs.start_time < %s AND cs.end_time > %s
            LIMIT 1
            """,
            (self_id, trainer_id, day_of_week, end_s, start_s),
        )
        c = cursor.fetchone()
        if c:
            raise _http(
                "TRAINER_SCHEDULE_CONFLICT",
                f"Trainer sudah mengajar '{c['class_name']}' ({to_time(c['start_time']).strftime('%H:%M')}-"
                f"{to_time(c['end_time']).strftime('%H:%M')}, {c['branch_name'] or '-'}) pada waktu tersebut",
                status.HTTP_409_CONFLICT,
            )

    # Room overlap (same branch, same room name)
    if room_norm:
        cursor.execute(
            """
            SELECT cs.id, ct.name AS class_name, cs.start_time, cs.end_time
            FROM class_schedules cs
            JOIN class_types ct ON cs.class_type_id = ct.id
            WHERE cs.is_active = 1 AND cs.id != %s AND cs.branch_id = %s AND cs.day_of_week = %s
              AND LOWER(TRIM(cs.room)) = LOWER(%s)
              AND cs.start_time < %s AND cs.end_time > %s
            LIMIT 1
            """,
            (self_id, branch_id, day_of_week, room_norm, end_s, start_s),
        )
        c = cursor.fetchone()
        if c:
            raise _http(
                "ROOM_SCHEDULE_CONFLICT",
                f"Ruangan {room_norm} sudah dipakai '{c['class_name']}' "
                f"({to_time(c['start_time']).strftime('%H:%M')}-{to_time(c['end_time']).strftime('%H:%M')}) pada waktu tersebut",
                status.HTTP_409_CONFLICT,
            )


def _guard_future_bookings(cursor, where_sql: str, params, cancel: bool, reason: Optional[str],
                           default_reason: str) -> int:
    """Block a change that would strand upcoming `booked` bookings, unless the caller
    explicitly asked to cancel + refund them (done here, same transaction)."""
    if where_sql.startswith("cs."):
        # Kunci jadwal terdampak dulu (urut id, sama dengan jalur booking:
        # jadwal → booking) supaya booking baru tidak lolos di tengah proses.
        cursor.execute(
            f"SELECT cs.id FROM class_schedules cs WHERE {where_sql} ORDER BY cs.id FOR UPDATE",
            params,
        )
        cursor.fetchall()
    future = lock_future_booked(cursor, where_sql, params)
    if not future:
        return 0
    if not cancel:
        raise _http(
            "HAS_FUTURE_BOOKINGS",
            f"Ada {len(future)} booking mendatang yang terdampak. Batalkan & kembalikan kuota "
            f"member terlebih dahulu (cancel_future_bookings=true).",
            status.HTTP_409_CONFLICT,
            future_bookings=len(future),
        )
    return cancel_and_refund_bookings(cursor, future, (reason or "").strip() or default_reason)


def _lock_booking(cursor, booking_id: int):
    cursor.execute(
        """
        SELECT cb.*, cs.start_time AS schedule_start_time, cs.end_time AS schedule_end_time,
               cs.branch_id AS schedule_branch_id
        FROM class_bookings cb
        JOIN class_schedules cs ON cb.schedule_id = cs.id
        WHERE cb.id = %s
        FOR UPDATE OF cb
        """,
        (booking_id,),
    )
    return cursor.fetchone()


def _ensure_staff_branch(cursor, auth: dict, branch_id) -> None:
    """Staff/role terbatas hanya boleh mengelola kelas di cabangnya sendiri."""
    scope = get_user_branch_scope(auth["user_id"], cursor)
    if scope.get("restricted") and branch_id not in (scope.get("allowed") or []):
        raise _http("BRANCH_FORBIDDEN", "Anda tidak memiliki akses ke cabang ini", status.HTTP_403_FORBIDDEN)


def _attendance_open_at(cursor, booking: dict) -> datetime:
    """Staff may mark Hadir from start - class_checkin_before_minutes (when > 0),
    otherwise from the start time; no upper limit after the class."""
    start_dt = class_start_datetime(booking["class_date"], booking["schedule_start_time"])
    before = get_int_setting(cursor, "class_checkin_before_minutes", 0)
    return start_dt - timedelta(minutes=before) if before > 0 else start_dt


def _ensure_can_mark(cursor, booking: dict, target: str):
    now = datetime.now()
    if target == "attended":
        if now < _attendance_open_at(cursor, booking):
            raise _http("CLASS_NOT_STARTED", "Tidak bisa menandai hadir, kelas belum dimulai")
    elif target == "no_show":
        if now < class_start_datetime(booking["class_date"], booking["schedule_start_time"]):
            raise _http("CLASS_NOT_STARTED", "Tidak bisa menandai no-show, kelas belum dimulai")


# ============== Class Types Endpoints ==============


def _check_class_book(auth: dict, fallback: str) -> None:
    """Booking kelas untuk member, batal booking, hadir/no-show: boleh dengan
    `class.book` (mis. kasir — setara pt.manage untuk PT) atau permission
    kelola kelas lama (`class.create` / `class.update`)."""
    perms = auth.get("permission") or []
    if (auth.get("role_name") or "").lower() == "superadmin" or "class.book" in perms:
        return
    check_permission(auth, fallback)

@router.get("/types")
def get_all_class_types(
    is_active: Optional[bool] = Query(None),
    auth: dict = Depends(verify_bearer_token),
):
    """Get all class types"""
    check_permission(auth, "class.view")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        where_clause = ""
        params = []

        if is_active is not None:
            where_clause = " WHERE is_active = %s"
            params.append(1 if is_active else 0)

        cursor.execute(
            f"""
            SELECT * FROM class_types
            {where_clause}
            ORDER BY name ASC
            """,
            params
        )
        class_types = cursor.fetchall()

        for ct in class_types:
            ct["is_active"] = bool(ct.get("is_active"))

        return {
            "success": True,
            "data": class_types,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting class types: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_CLASS_TYPES_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/types", status_code=status.HTTP_201_CREATED)
def create_class_type(
    request: ClassTypeCreate, auth: dict = Depends(verify_bearer_token)
):
    """Create a new class type"""
    check_permission(auth, "class.create")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            INSERT INTO class_types
            (name, description, default_duration, default_capacity, color, is_active, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                request.name,
                request.description,
                request.default_duration,
                request.default_capacity,
                request.color,
                1 if request.is_active else 0,
                datetime.now(),
            ),
        )
        conn.commit()

        return {
            "success": True,
            "message": "Jenis kelas berhasil dibuat",
            "data": {"id": cursor.lastrowid},
        }

    except Exception as e:
        conn.rollback()
        logger.error(f"Error creating class type: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "CREATE_CLASS_TYPE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/types/{type_id}")
def get_class_type(type_id: int, auth: dict = Depends(verify_bearer_token)):
    """Get class type by ID"""
    check_permission(auth, "class.view")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("SELECT * FROM class_types WHERE id = %s", (type_id,))
        class_type = cursor.fetchone()

        if not class_type:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "CLASS_TYPE_NOT_FOUND", "message": "Jenis kelas tidak ditemukan"},
            )

        class_type["is_active"] = bool(class_type.get("is_active"))

        return {
            "success": True,
            "data": class_type,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting class type: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_CLASS_TYPE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.put("/types/{type_id}")
def update_class_type(
    type_id: int, request: ClassTypeUpdate, auth: dict = Depends(verify_bearer_token)
):
    """Update a class type"""
    check_permission(auth, "class.update")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Check exists (locked: deactivation must be atomic with booking cancellation)
        cursor.execute("SELECT id, is_active FROM class_types WHERE id = %s FOR UPDATE", (type_id,))
        current = cursor.fetchone()
        if not current:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "CLASS_TYPE_NOT_FOUND", "message": "Jenis kelas tidak ditemukan"},
            )

        cancelled = 0
        if request.is_active is False and current["is_active"]:
            cancelled = _guard_future_bookings(
                cursor, "cs.class_type_id = %s", [type_id],
                request.cancel_future_bookings, request.cancel_reason,
                "Jenis kelas dinonaktifkan oleh admin",
            )

        # Build update query
        update_fields = []
        params = []

        if request.name is not None:
            update_fields.append("name = %s")
            params.append(request.name)
        if request.description is not None:
            update_fields.append("description = %s")
            params.append(request.description)
        if request.default_duration is not None:
            update_fields.append("default_duration = %s")
            params.append(request.default_duration)
        if request.default_capacity is not None:
            update_fields.append("default_capacity = %s")
            params.append(request.default_capacity)
        if request.color is not None:
            update_fields.append("color = %s")
            params.append(request.color)
        if request.is_active is not None:
            update_fields.append("is_active = %s")
            params.append(1 if request.is_active else 0)

        if not update_fields:
            return {"success": True, "message": "Tidak ada perubahan"}

        update_fields.append("updated_at = %s")
        params.append(datetime.now())
        params.append(type_id)

        cursor.execute(
            f"UPDATE class_types SET {', '.join(update_fields)} WHERE id = %s",
            params,
        )
        conn.commit()

        return {
            "success": True,
            "message": "Jenis kelas berhasil diupdate"
            + (f" ({cancelled} booking dibatalkan & kuota dikembalikan)" if cancelled else ""),
            "data": {"cancelled_bookings": cancelled},
        }

    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error updating class type: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "UPDATE_CLASS_TYPE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.delete("/types/{type_id}")
def delete_class_type(
    type_id: int,
    cancel_future_bookings: bool = Query(False),
    reason: Optional[str] = Query(None, max_length=200),
    auth: dict = Depends(verify_bearer_token),
):
    """Delete (deactivate) a class type. Blocked while its schedules have upcoming bookings,
    unless cancel_future_bookings=true (cancel + refund in the same transaction).
    Its schedules are hidden everywhere through ct.is_active = 1 filters."""
    check_permission(auth, "class.delete")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("SELECT id FROM class_types WHERE id = %s FOR UPDATE", (type_id,))
        if not cursor.fetchone():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "CLASS_TYPE_NOT_FOUND", "message": "Jenis kelas tidak ditemukan"},
            )

        cancelled = _guard_future_bookings(
            cursor, "cs.class_type_id = %s", [type_id],
            cancel_future_bookings, reason, "Jenis kelas dihapus oleh admin",
        )

        # Soft delete
        cursor.execute(
            "UPDATE class_types SET is_active = 0, updated_at = %s WHERE id = %s",
            (datetime.now(), type_id),
        )
        conn.commit()

        return {
            "success": True,
            "message": "Jenis kelas berhasil dihapus"
            + (f" ({cancelled} booking dibatalkan & kuota dikembalikan)" if cancelled else ""),
            "data": {"cancelled_bookings": cancelled},
        }

    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error deleting class type: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "DELETE_CLASS_TYPE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


# ============== Class Schedules Endpoints ==============

@router.get("/schedules")
def get_all_schedules(
    class_type_id: Optional[int] = Query(None),
    trainer_id: Optional[int] = Query(None),
    day_of_week: Optional[int] = Query(None, ge=0, le=6),
    is_active: Optional[bool] = Query(True, description="Filter by active status (default: active only)"),
    branch_id: Optional[int] = Depends(get_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """Get all class schedules"""
    check_permission(auth, "class.view")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        where_clauses = []
        params = []

        if branch_id:
            where_clauses.append("cs.branch_id = %s")
            params.append(branch_id)
        if class_type_id:
            where_clauses.append("cs.class_type_id = %s")
            params.append(class_type_id)
        if trainer_id:
            where_clauses.append("cs.trainer_id = %s")
            params.append(trainer_id)
        if day_of_week is not None:
            where_clauses.append("cs.day_of_week = %s")
            params.append(day_of_week)
        if is_active is not None:
            where_clauses.append("cs.is_active = %s")
            params.append(1 if is_active else 0)

        where_sql = " WHERE " + " AND ".join(where_clauses) if where_clauses else ""

        cursor.execute(
            f"""
            SELECT cs.*,
                   ct.name as class_name, ct.color,
                   u.name as trainer_name,
                   b.name as branch_name
            FROM class_schedules cs
            JOIN class_types ct ON cs.class_type_id = ct.id
            LEFT JOIN trainers t ON cs.trainer_id = t.id
            LEFT JOIN users u ON t.user_id = u.id
            LEFT JOIN branches b ON cs.branch_id = b.id
            {where_sql}
            ORDER BY cs.day_of_week ASC, cs.start_time ASC
            """,
            params,
        )
        schedules = cursor.fetchall()

        for s in schedules:
            s["is_active"] = bool(s.get("is_active"))
            s["start_time"] = str(s["start_time"])
            s["end_time"] = str(s["end_time"])

        return {
            "success": True,
            "data": schedules,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting schedules: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_SCHEDULES_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/schedules", status_code=status.HTTP_201_CREATED)
def create_schedule(
    request: ClassScheduleCreate, auth: dict = Depends(verify_bearer_token)
):
    """Create a new class schedule"""
    check_permission(auth, "class.create")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Staff/role terbatas hanya boleh membuat jadwal di cabangnya sendiri
        _ensure_staff_branch(cursor, auth, request.branch_id)

        if request.is_active:
            _validate_schedule_slot(
                cursor,
                schedule_id=None,
                branch_id=request.branch_id,
                class_type_id=request.class_type_id,
                trainer_id=request.trainer_id,
                day_of_week=request.day_of_week,
                start_time=request.start_time,
                end_time=request.end_time,
                room=request.room,
            )
        elif to_time(request.end_time) <= to_time(request.start_time):
            raise _http("INVALID_TIME", "Jam selesai harus setelah jam mulai")

        cursor.execute(
            """
            INSERT INTO class_schedules
            (branch_id, class_type_id, trainer_id, name, day_of_week, start_time, end_time, capacity, room, is_active, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                request.branch_id,
                request.class_type_id,
                request.trainer_id,
                request.name,
                request.day_of_week,
                request.start_time,
                request.end_time,
                request.capacity,
                (request.room or "").strip() or None,
                1 if request.is_active else 0,
                datetime.now(),
            ),
        )
        conn.commit()

        return {
            "success": True,
            "message": "Jadwal kelas berhasil dibuat",
            "data": {"id": cursor.lastrowid},
        }

    except HTTPException:
        conn.rollback()
        raise
    except IntegrityError as e:
        conn.rollback()
        if "Duplicate entry" in str(e):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error_code": "DUPLICATE_SCHEDULE",
                    "message": "Jadwal dengan kombinasi ini sudah ada",
                },
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "CREATE_SCHEDULE_FAILED", "message": str(e)},
        )
    except Exception as e:
        conn.rollback()
        logger.error(f"Error creating schedule: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "CREATE_SCHEDULE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.put("/schedules/{schedule_id}")
def update_schedule(
    schedule_id: int, request: ClassScheduleUpdate, auth: dict = Depends(verify_bearer_token)
):
    """Update a class schedule.

    Changing day/time/branch/class type or deactivating is blocked while the schedule has
    upcoming `booked` bookings, unless cancel_future_bookings=true (those bookings are
    cancelled + refunded in the same transaction, with cancel_reason). Capacity cannot go
    below the occupied seats of any upcoming date.
    """
    check_permission(auth, "class.update")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("SELECT * FROM class_schedules WHERE id = %s FOR UPDATE", (schedule_id,))
        current = cursor.fetchone()
        if not current:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "SCHEDULE_NOT_FOUND", "message": "Jadwal tidak ditemukan"},
            )

        # Staff/role terbatas: jadwal lama DAN cabang tujuan harus dalam cakupannya
        _ensure_staff_branch(cursor, auth, current["branch_id"])
        if request.branch_id is not None and request.branch_id != current["branch_id"]:
            _ensure_staff_branch(cursor, auth, request.branch_id)

        merged = {
            "branch_id": request.branch_id if request.branch_id is not None else current["branch_id"],
            "class_type_id": request.class_type_id if request.class_type_id is not None else current["class_type_id"],
            "trainer_id": request.trainer_id if request.trainer_id is not None else current["trainer_id"],
            "day_of_week": request.day_of_week if request.day_of_week is not None else current["day_of_week"],
            "start_time": to_time(request.start_time if request.start_time is not None else current["start_time"]),
            "end_time": to_time(request.end_time if request.end_time is not None else current["end_time"]),
            "room": request.room if request.room is not None else current["room"],
            "is_active": request.is_active if request.is_active is not None else bool(current["is_active"]),
        }

        structural_change = (
            merged["branch_id"] != current["branch_id"]
            or merged["class_type_id"] != current["class_type_id"]
            or merged["day_of_week"] != current["day_of_week"]
            or merged["start_time"] != to_time(current["start_time"])
            or merged["end_time"] != to_time(current["end_time"])
        )
        deactivating = bool(current["is_active"]) and not merged["is_active"]

        if merged["is_active"]:
            _validate_schedule_slot(
                cursor,
                schedule_id=schedule_id,
                branch_id=merged["branch_id"],
                class_type_id=merged["class_type_id"],
                trainer_id=merged["trainer_id"],
                day_of_week=merged["day_of_week"],
                start_time=merged["start_time"],
                end_time=merged["end_time"],
                room=merged["room"],
            )
        elif merged["end_time"] <= merged["start_time"]:
            raise _http("INVALID_TIME", "Jam selesai harus setelah jam mulai")

        cancelled = 0
        waitlist_expired = 0
        if structural_change or deactivating:
            cancelled = _guard_future_bookings(
                cursor, "cb.schedule_id = %s", [schedule_id],
                request.cancel_future_bookings, request.cancel_reason,
                "Jadwal kelas diubah oleh admin" if structural_change else "Jadwal kelas dinonaktifkan oleh admin",
            )
            # The queued sessions no longer exist as they were: close their waitlist
            waitlist_expired = expire_waitlist(
                cursor, schedule_id, None,
                "Jadwal kelas diubah" if structural_change else "Jadwal kelas dinonaktifkan",
            )

        if request.capacity is not None and request.capacity < current["capacity"]:
            cursor.execute(
                f"""
                SELECT class_date, COUNT(*) AS cnt FROM class_bookings
                WHERE schedule_id = %s AND class_date >= CURDATE() AND status IN {OCCUPYING_STATUSES_SQL}
                GROUP BY class_date ORDER BY cnt DESC LIMIT 1
                """,
                (schedule_id,),
            )
            busiest = cursor.fetchone()
            if busiest and busiest["cnt"] > request.capacity:
                raise _http(
                    "CAPACITY_BELOW_BOOKED",
                    f"Kapasitas tidak boleh kurang dari jumlah booking ({busiest['cnt']} member "
                    f"pada {busiest['class_date']})",
                )

        # Build update
        update_fields = []
        params = []

        if request.branch_id is not None:
            update_fields.append("branch_id = %s")
            params.append(request.branch_id)
        if request.class_type_id is not None:
            update_fields.append("class_type_id = %s")
            params.append(request.class_type_id)
        if request.trainer_id is not None:
            update_fields.append("trainer_id = %s")
            params.append(request.trainer_id)
        if request.name is not None:
            update_fields.append("name = %s")
            params.append(request.name)
        if request.day_of_week is not None:
            update_fields.append("day_of_week = %s")
            params.append(request.day_of_week)
        if request.start_time is not None:
            update_fields.append("start_time = %s")
            params.append(request.start_time)
        if request.end_time is not None:
            update_fields.append("end_time = %s")
            params.append(request.end_time)
        if request.capacity is not None:
            update_fields.append("capacity = %s")
            params.append(request.capacity)
        if request.room is not None:
            update_fields.append("room = %s")
            params.append(request.room.strip() or None)
        if request.is_active is not None:
            update_fields.append("is_active = %s")
            params.append(1 if request.is_active else 0)

        if not update_fields:
            conn.rollback()
            return {"success": True, "message": "Tidak ada perubahan"}

        update_fields.append("updated_at = %s")
        params.append(datetime.now())
        params.append(schedule_id)

        cursor.execute(
            f"UPDATE class_schedules SET {', '.join(update_fields)} WHERE id = %s",
            params,
        )

        # Capacity increased: offer the new seats to waiting members (same transaction)
        promoted = 0
        if (request.capacity is not None and request.capacity > current["capacity"]
                and merged["is_active"] and not structural_change):
            promoted = len(promote_waitlist_for_schedule(conn, cursor, schedule_id)["promoted"])
        conn.commit()

        return {
            "success": True,
            "message": "Jadwal berhasil diupdate"
            + (f" ({cancelled} booking dibatalkan & kuota dikembalikan)" if cancelled else "")
            + (f" ({promoted} member waitlist mendapat kursi)" if promoted else ""),
            "data": {
                "cancelled_bookings": cancelled,
                "waitlist_promoted": promoted,
                "waitlist_expired": waitlist_expired,
            },
        }

    except HTTPException:
        conn.rollback()
        raise
    except IntegrityError as e:
        conn.rollback()
        if "Duplicate entry" in str(e):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error_code": "DUPLICATE_SCHEDULE",
                    "message": "Jadwal dengan kombinasi ini sudah ada",
                },
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "UPDATE_SCHEDULE_FAILED", "message": str(e)},
        )
    except Exception as e:
        conn.rollback()
        logger.error(f"Error updating schedule: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "UPDATE_SCHEDULE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.delete("/schedules/{schedule_id}")
def delete_schedule(
    schedule_id: int,
    cancel_future_bookings: bool = Query(False),
    reason: Optional[str] = Query(None, max_length=200),
    auth: dict = Depends(verify_bearer_token),
):
    """Delete (deactivate) a class schedule. Blocked while it has upcoming bookings unless
    cancel_future_bookings=true (cancel + refund in the same transaction)."""
    check_permission(auth, "class.delete")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("SELECT id, branch_id FROM class_schedules WHERE id = %s FOR UPDATE", (schedule_id,))
        sched_row = cursor.fetchone()
        if not sched_row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "SCHEDULE_NOT_FOUND", "message": "Jadwal tidak ditemukan"},
            )
        # Staff/role terbatas hanya boleh menghapus jadwal cabangnya sendiri
        _ensure_staff_branch(cursor, auth, sched_row["branch_id"])

        cancelled = _guard_future_bookings(
            cursor, "cb.schedule_id = %s", [schedule_id],
            cancel_future_bookings, reason, "Jadwal kelas dihapus oleh admin",
        )
        expire_waitlist(cursor, schedule_id, None, "Jadwal kelas dihapus")

        cursor.execute(
            "UPDATE class_schedules SET is_active = 0, updated_at = %s WHERE id = %s",
            (datetime.now(), schedule_id),
        )
        conn.commit()

        return {
            "success": True,
            "message": "Jadwal berhasil dihapus"
            + (f" ({cancelled} booking dibatalkan & kuota dikembalikan)" if cancelled else ""),
            "data": {"cancelled_bookings": cancelled},
        }

    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error deleting schedule: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "DELETE_SCHEDULE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


# ============== Bookings Management ==============

@router.get("/bookings")
def get_all_bookings(
    schedule_id: Optional[int] = Query(None),
    class_date: Optional[date] = Query(None),
    user_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=100),
    branch_id: Optional[int] = Depends(get_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """Get all class bookings"""
    check_permission(auth, "class.view")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        where_clauses = []
        params = []

        if branch_id:
            where_clauses.append("cb.branch_id = %s")
            params.append(branch_id)
        if schedule_id:
            where_clauses.append("cb.schedule_id = %s")
            params.append(schedule_id)
        if class_date:
            where_clauses.append("cb.class_date = %s")
            params.append(class_date)
        if user_id:
            where_clauses.append("cb.user_id = %s")
            params.append(user_id)
        if status_filter:
            where_clauses.append("cb.status = %s")
            params.append(status_filter)
        if search:
            where_clauses.append("(u.name LIKE %s OR u.email LIKE %s)")
            search_term = f"%{search}%"
            params.extend([search_term, search_term])

        where_sql = " WHERE " + " AND ".join(where_clauses) if where_clauses else ""

        # Count total
        cursor.execute(
            f"""
            SELECT COUNT(*) as total
            FROM class_bookings cb
            JOIN users u ON cb.user_id = u.id
            {where_sql}
            """,
            params
        )
        total = cursor.fetchone()["total"]

        # Get data
        offset = (page - 1) * limit
        cursor.execute(
            f"""
            SELECT cb.*, cs.start_time, cs.end_time, cs.room,
                   ct.name as class_name, ct.color,
                   u.name as member_name, u.email as member_email, u.phone as member_phone,
                   b.name as branch_name
            FROM class_bookings cb
            JOIN class_schedules cs ON cb.schedule_id = cs.id
            JOIN class_types ct ON cs.class_type_id = ct.id
            JOIN users u ON cb.user_id = u.id
            LEFT JOIN branches b ON cb.branch_id = b.id
            {where_sql}
            ORDER BY cb.class_date DESC, cs.start_time ASC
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

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting bookings: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_BOOKINGS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


def _schedules_for_date(cursor, class_date: date, branch_id: Optional[int]):
    """Active schedules (active class type) running on class_date, with seat counts using
    the single seat rule (booked + attended + no_show) and session-cancel info."""
    day_of_week_sunday = (class_date.weekday() + 1) % 7
    branch_filter = ""
    params = [class_date, class_date, class_date, class_date, class_date, day_of_week_sunday]
    if branch_id:
        branch_filter = " AND cs.branch_id = %s"
        params.append(branch_id)

    cursor.execute(
        f"""
        SELECT cs.*, cs.id AS schedule_id,
               ct.name as class_name, ct.color,
               u.name as trainer_name,
               b.name as branch_name,
               (SELECT COUNT(*) FROM class_bookings cb
                WHERE cb.schedule_id = cs.id AND cb.class_date = %s
                AND cb.status IN {OCCUPYING_STATUSES_SQL}) as booked_count,
               (SELECT COUNT(*) FROM class_bookings cb
                WHERE cb.schedule_id = cs.id AND cb.class_date = %s
                AND cb.status = 'attended') as attended_count,
               (SELECT COUNT(*) FROM class_bookings cb
                WHERE cb.schedule_id = cs.id AND cb.class_date = %s
                AND cb.status = 'no_show') as no_show_count,
               (SELECT COUNT(*) FROM class_waitlist w
                WHERE w.schedule_id = cs.id AND w.class_date = %s
                AND w.status = 'waiting') as waitlist_count,
               scx.reason AS session_cancel_reason,
               (scx.id IS NOT NULL) AS is_cancelled
        FROM class_schedules cs
        JOIN class_types ct ON cs.class_type_id = ct.id
        LEFT JOIN trainers t ON cs.trainer_id = t.id
        LEFT JOIN users u ON t.user_id = u.id
        LEFT JOIN branches b ON cs.branch_id = b.id
        LEFT JOIN class_session_cancellations scx
               ON scx.schedule_id = cs.id AND scx.class_date = %s
        WHERE cs.day_of_week = %s AND cs.is_active = 1 AND ct.is_active = 1{branch_filter}
        ORDER BY cs.start_time ASC
        """,
        params,
    )
    schedules = cursor.fetchall()
    now = datetime.now()
    for s in schedules:
        start_dt = class_start_datetime(class_date, s["start_time"])
        end_dt = class_start_datetime(class_date, s["end_time"])
        s["is_cancelled"] = bool(s["is_cancelled"])
        s["has_started"] = now >= start_dt
        s["has_ended"] = now >= end_dt
        s["start_time"] = str(s["start_time"])
        s["end_time"] = str(s["end_time"])
        s["is_active"] = bool(s.get("is_active"))
        s["available_slots"] = max(0, s["capacity"] - s["booked_count"])
    return schedules


@router.get("/bookings/today")
def get_today_class_schedule(
    branch_id: Optional[int] = Depends(get_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """Get today's class schedule with bookings"""
    check_permission(auth, "class.view")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        today = date.today()
        schedules = _schedules_for_date(cursor, today, branch_id)

        return {
            "success": True,
            "data": schedules,
            "date": str(today),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting today's schedule: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_TODAY_SCHEDULE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/bookings/calendar")
def get_bookings_calendar(
    start_date: date = Query(...),
    end_date: date = Query(...),
    branch_id: Optional[int] = Depends(get_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """Get bookings summary grouped by date for calendar view, plus schedules for each date.

    Counting rule: a seat is occupied by booked + attended + no_show. Bookings on
    inactive schedules / inactive class types / dates not matching the schedule weekday
    are not counted.
    """
    check_permission(auth, "class.view")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        if (end_date - start_date).days > 62:
            raise _http("RANGE_TOO_LARGE", "Rentang tanggal maksimal 62 hari")

        branch_filter = ""
        params_summary = [start_date, end_date]
        if branch_id:
            branch_filter = " AND cs.branch_id = %s"
            params_summary.append(branch_id)

        cursor.execute(
            f"""
            SELECT cb.class_date,
                   COUNT(*) as total_bookings,
                   SUM(CASE WHEN cb.status = 'booked' THEN 1 ELSE 0 END) as booked_count,
                   SUM(CASE WHEN cb.status = 'attended' THEN 1 ELSE 0 END) as attended_count,
                   SUM(CASE WHEN cb.status = 'no_show' THEN 1 ELSE 0 END) as no_show_count,
                   COUNT(DISTINCT cb.schedule_id) as class_count
            FROM class_bookings cb
            JOIN class_schedules cs ON cb.schedule_id = cs.id
            JOIN class_types ct ON cs.class_type_id = ct.id
            WHERE cb.class_date BETWEEN %s AND %s
              AND cb.status IN {OCCUPYING_STATUSES_SQL}
              AND cs.is_active = 1 AND ct.is_active = 1
              AND cs.day_of_week = DAYOFWEEK(cb.class_date) - 1
              {branch_filter}
            GROUP BY cb.class_date
            ORDER BY cb.class_date
            """,
            params_summary,
        )
        date_summary = cursor.fetchall()
        for d in date_summary:
            d["class_date"] = str(d["class_date"])
            for k in ("booked_count", "attended_count", "no_show_count"):
                d[k] = int(d[k] or 0)

        sched_branch_filter = ""
        sched_params = []
        if branch_id:
            sched_branch_filter = " AND cs.branch_id = %s"
            sched_params.append(branch_id)

        cursor.execute(
            f"""
            SELECT cs.id as schedule_id, cs.day_of_week,
                   ct.name as class_name, ct.color,
                   cs.start_time, cs.end_time, cs.room, cs.capacity,
                   u.name as trainer_name
            FROM class_schedules cs
            JOIN class_types ct ON cs.class_type_id = ct.id
            LEFT JOIN trainers t ON cs.trainer_id = t.id
            LEFT JOIN users u ON t.user_id = u.id
            WHERE cs.is_active = 1 AND ct.is_active = 1
            {sched_branch_filter}
            ORDER BY cs.day_of_week, cs.start_time
            """,
            sched_params,
        )
        active_schedules = cursor.fetchall()

        # Batch seat counts + cancelled sessions for the whole range
        counts = {}
        cancelled_sessions = {}
        waitlist_counts = {}
        schedule_ids = [s["schedule_id"] for s in active_schedules]
        if schedule_ids:
            placeholders = ",".join(["%s"] * len(schedule_ids))
            cursor.execute(
                f"""
                SELECT schedule_id, class_date, COUNT(*) AS cnt FROM class_bookings
                WHERE schedule_id IN ({placeholders}) AND class_date BETWEEN %s AND %s
                  AND status IN {OCCUPYING_STATUSES_SQL}
                GROUP BY schedule_id, class_date
                """,
                schedule_ids + [start_date, end_date],
            )
            for r in cursor.fetchall():
                counts[(r["schedule_id"], str(r["class_date"]))] = r["cnt"]
            cursor.execute(
                f"""
                SELECT schedule_id, class_date, reason FROM class_session_cancellations
                WHERE schedule_id IN ({placeholders}) AND class_date BETWEEN %s AND %s
                """,
                schedule_ids + [start_date, end_date],
            )
            for r in cursor.fetchall():
                cancelled_sessions[(r["schedule_id"], str(r["class_date"]))] = r["reason"]
            cursor.execute(
                f"""
                SELECT schedule_id, class_date, COUNT(*) AS cnt FROM class_waitlist
                WHERE schedule_id IN ({placeholders}) AND class_date BETWEEN %s AND %s
                  AND status = 'waiting'
                GROUP BY schedule_id, class_date
                """,
                schedule_ids + [start_date, end_date],
            )
            for r in cursor.fetchall():
                waitlist_counts[(r["schedule_id"], str(r["class_date"]))] = r["cnt"]

        schedules_by_date = {}
        current = start_date
        while current <= end_date:
            dow = (current.weekday() + 1) % 7
            d_str = str(current)
            for s in active_schedules:
                if s["day_of_week"] == dow:
                    key = (s["schedule_id"], d_str)
                    schedules_by_date.setdefault(d_str, []).append({
                        "class_date": d_str,
                        "schedule_id": s["schedule_id"],
                        "class_name": s["class_name"],
                        "color": s["color"],
                        "start_time": str(s["start_time"]),
                        "end_time": str(s["end_time"]),
                        "room": s["room"],
                        "capacity": s["capacity"],
                        "trainer_name": s["trainer_name"],
                        "booked_count": counts.get(key, 0),
                        "waitlist_count": waitlist_counts.get(key, 0),
                        "is_cancelled": key in cancelled_sessions,
                    })
            current += timedelta(days=1)

        return {
            "success": True,
            "data": {
                "date_summary": date_summary,
                "schedules_by_date": schedules_by_date,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting bookings calendar: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_CALENDAR_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/bookings/date/{class_date}")
def get_bookings_by_date(
    class_date: date,
    branch_id: Optional[int] = Depends(get_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """Get detailed bookings for a specific date grouped by schedule"""
    check_permission(auth, "class.view")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        schedules = _schedules_for_date(cursor, class_date, branch_id)
        attend_before = get_int_setting(cursor, "class_checkin_before_minutes", 0)
        now = datetime.now()

        for s in schedules:
            start_dt = class_start_datetime(class_date, s["start_time"])
            attend_open = start_dt - timedelta(minutes=attend_before) if attend_before > 0 else start_dt
            s["can_mark_attended"] = now >= attend_open
            s["can_mark_no_show"] = now >= start_dt
            cursor.execute(
                """
                SELECT cb.id, cb.user_id, cb.status, cb.access_type, cb.booked_at, cb.attended_at,
                       cb.notes,
                       u.name as member_name, u.email as member_email, u.phone as member_phone
                FROM class_bookings cb
                JOIN users u ON cb.user_id = u.id
                WHERE cb.schedule_id = %s AND cb.class_date = %s
                AND cb.status != 'cancelled'
                ORDER BY cb.booked_at ASC
                """,
                (s["schedule_id"], class_date),
            )
            s["members"] = cursor.fetchall()
            for m in s["members"]:
                for k in ("booked_at", "attended_at"):
                    if m.get(k):
                        m[k] = str(m[k])
            cursor.execute(
                """
                SELECT w.id, w.user_id, w.created_at, u.name AS member_name, u.phone AS member_phone
                FROM class_waitlist w
                JOIN users u ON u.id = w.user_id
                WHERE w.schedule_id = %s AND w.class_date = %s AND w.status = 'waiting'
                ORDER BY w.id ASC
                """,
                (s["schedule_id"], class_date),
            )
            s["waitlist"] = cursor.fetchall()
            for i, w in enumerate(s["waitlist"], start=1):
                w["position"] = i
                if w.get("created_at"):
                    w["created_at"] = str(w["created_at"])
            s["waitlist_count"] = len(s["waitlist"])

        return {
            "success": True,
            "data": schedules,
            "date": str(class_date),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting bookings by date: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_DATE_BOOKINGS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


def _set_booking_status(booking_id: int, target: str, auth: dict, *, success_message: str,
                        error_code: str, allowed_from=("booked",), reason: Optional[str] = None):
    """Shared status transition (attended / no_show / booked) with row lock + guarded update.
    Credits are untouched: booked, attended and no_show all keep the consumed credit
    (decision #1: no-show consumes the credit)."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        booking = _lock_booking(cursor, booking_id)
        if booking:
            _ensure_staff_branch(cursor, auth, booking["schedule_branch_id"])
        if not booking or booking["status"] not in allowed_from:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "BOOKING_NOT_FOUND", "message": "Booking tidak ditemukan atau sudah diproses"},
            )
        if booking["status"] == target:
            raise _http("SAME_STATUS", "Status booking sudah sama")

        _ensure_can_mark(cursor, booking, target)

        now = datetime.now()
        if target == "attended":
            attended_at, completed_by = now, auth["user_id"]
        else:
            attended_at, completed_by = None, None

        note = None
        if reason is not None or booking["status"] != "booked":
            note = f"Status {booking['status']} -> {target} oleh user #{auth['user_id']}"
            if reason:
                note += f": {reason.strip()}"

        cursor.execute(
            """
            UPDATE class_bookings
            SET status = %s, attended_at = %s, completed_by = %s, updated_at = %s,
                notes = CASE WHEN %s IS NULL THEN notes
                             ELSE LEFT(CONCAT_WS(' | ', %s, notes), 255) END
            WHERE id = %s AND status = %s
            """,
            (target, attended_at, completed_by, now, note, note, booking_id, booking["status"]),
        )
        if cursor.rowcount != 1:
            raise _http("BOOKING_ALREADY_PROCESSED", "Booking sudah diproses", status.HTTP_409_CONFLICT)
        conn.commit()
        return {"success": True, "message": success_message}

    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error updating booking status: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": error_code, "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/bookings/{booking_id}/attend")
def mark_attendance(booking_id: int, auth: dict = Depends(verify_bearer_token)):
    """Mark booking as attended (from start - class_checkin_before_minutes onward)"""
    _check_class_book(auth, "class.update")
    return _set_booking_status(
        booking_id, "attended", auth,
        success_message="Kehadiran berhasil dicatat", error_code="MARK_ATTENDANCE_FAILED",
    )


@router.post("/bookings/{booking_id}/no-show")
def mark_no_show(booking_id: int, auth: dict = Depends(verify_bearer_token)):
    """Mark booking as no-show (from class start onward; credit stays consumed)"""
    _check_class_book(auth, "class.update")
    return _set_booking_status(
        booking_id, "no_show", auth,
        success_message="Member ditandai tidak hadir", error_code="MARK_NO_SHOW_FAILED",
    )


@router.post("/bookings/{booking_id}/revert-status")
def revert_booking_status(
    booking_id: int,
    request: RevertBookingStatusRequest,
    auth: dict = Depends(verify_bearer_token),
):
    """Admin correction: change attended/no_show back to booked, or swap attended <-> no_show.
    No credit movement is needed because booked/attended/no_show all hold the credit;
    to give the credit back, revert to booked and then cancel the booking."""
    _check_class_book(auth, "class.update")
    labels = {"booked": "Booked", "attended": "Hadir", "no_show": "No Show"}
    return _set_booking_status(
        booking_id, request.status, auth,
        success_message=f"Status booking diubah menjadi {labels[request.status]}",
        error_code="REVERT_STATUS_FAILED",
        allowed_from=("attended", "no_show"),
        reason=request.reason or "",
    )


@router.delete("/bookings/{booking_id}")
def cancel_booking_admin(
    booking_id: int,
    reason: Optional[str] = Query(None, max_length=200),
    auth: dict = Depends(verify_bearer_token),
):
    """Cancel a booking (staff) - allowed any time, always refunds the class credit"""
    _check_class_book(auth, "class.update")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        promoted = []
        for attempt in range(3):
            try:
                cursor.execute("SELECT schedule_id FROM class_bookings WHERE id = %s", (booking_id,))
                ref = cursor.fetchone()
                if ref:
                    # Fresh snapshot + schedule lock first (same lock order as booking)
                    conn.commit()
                    lock_schedule(cursor, ref["schedule_id"])
                booking = _lock_booking(cursor, booking_id) if ref else None
                if booking:
                    _ensure_staff_branch(cursor, auth, booking["schedule_branch_id"])
                if not booking or booking["status"] != "booked":
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail={"error_code": "BOOKING_NOT_FOUND", "message": "Booking tidak ditemukan"},
                    )

                done = cancel_and_refund_bookings(
                    cursor, [booking], (reason or "").strip() or "Dibatalkan oleh staff"
                )
                if done != 1:
                    raise _http("BOOKING_ALREADY_PROCESSED", "Booking sudah diproses", status.HTTP_409_CONFLICT)

                # Freed seat -> first waiting member (FIFO), same transaction
                promoted = promote_waitlist(conn, cursor, booking["schedule_id"], booking["class_date"])["promoted"]
                conn.commit()
                break
            except Exception as e:
                if attempt < 2 and is_retryable_lock_error(e):
                    conn.rollback()
                    continue
                raise

        return {
            "success": True,
            "message": "Booking berhasil dibatalkan dan kuota dikembalikan"
            + (f". {len(promoted)} member waitlist mendapat kursi" if promoted else ""),
            "data": {"waitlist_promoted": len(promoted)},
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


@router.post("/bookings/cancel-session")
def cancel_class_session(request: CancelSessionRequest, auth: dict = Depends(verify_bearer_token)):
    """Cancel one class session (schedule on one date): cancels + refunds every booked
    member and closes the session for new bookings."""
    check_permission(auth, "class.update")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        schedule = lock_schedule(cursor, request.schedule_id)
        if not schedule:
            raise _http("SCHEDULE_NOT_FOUND", "Jadwal tidak ditemukan", status.HTTP_404_NOT_FOUND)
        _ensure_staff_branch(cursor, auth, schedule["branch_id"])
        if (request.class_date.weekday() + 1) % 7 != schedule["day_of_week"]:
            raise _http("INVALID_DATE", "Tanggal tidak sesuai dengan jadwal kelas")

        cursor.execute(
            """
            SELECT id, user_id, schedule_id, class_date, access_type, membership_id, class_pass_id
            FROM class_bookings
            WHERE schedule_id = %s AND class_date = %s AND status = 'booked'
            FOR UPDATE
            """,
            (request.schedule_id, request.class_date),
        )
        bookings = cursor.fetchall()
        reason = request.reason.strip()
        cancelled = cancel_and_refund_bookings(cursor, bookings, f"Sesi dibatalkan: {reason}")
        # Whole session cancelled: no promotion, the waitlist simply ends
        waitlist_expired = expire_waitlist(
            cursor, request.schedule_id, request.class_date, f"Sesi dibatalkan: {reason}",
            notify=True, class_name=schedule["class_name"], start_time=schedule["start_time"],
            branch_id=schedule["branch_id"],
        )

        cursor.execute(
            """
            INSERT INTO class_session_cancellations
            (schedule_id, class_date, reason, cancelled_by, cancelled_bookings, created_at)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE reason = VALUES(reason), cancelled_by = VALUES(cancelled_by),
                cancelled_bookings = cancelled_bookings + VALUES(cancelled_bookings)
            """,
            (request.schedule_id, request.class_date, reason, auth["user_id"], cancelled, datetime.now()),
        )
        conn.commit()

        return {
            "success": True,
            "message": f"Sesi kelas dibatalkan. {cancelled} booking dibatalkan & kuota dikembalikan",
            "data": {"cancelled_bookings": cancelled, "waitlist_expired": waitlist_expired},
        }

    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error cancelling class session: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "CANCEL_SESSION_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/bookings/reopen-session")
def reopen_class_session(
    schedule_id: int = Query(...),
    class_date: date = Query(...),
    auth: dict = Depends(verify_bearer_token),
):
    """Re-open a cancelled session for new bookings (cancelled bookings stay cancelled)."""
    check_permission(auth, "class.update")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT branch_id FROM class_schedules WHERE id = %s", (schedule_id,))
        sched = cursor.fetchone()
        if sched:
            _ensure_staff_branch(cursor, auth, sched["branch_id"])
        cursor.execute(
            "DELETE FROM class_session_cancellations WHERE schedule_id = %s AND class_date = %s",
            (schedule_id, class_date),
        )
        if cursor.rowcount == 0:
            raise _http("SESSION_NOT_CANCELLED", "Sesi ini tidak dalam status dibatalkan", status.HTTP_404_NOT_FOUND)
        conn.commit()
        return {"success": True, "message": "Sesi kelas dibuka kembali"}
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error reopening class session: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "REOPEN_SESSION_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/bookings/access-options")
def get_booking_access_options(
    user_id: int = Query(...),
    schedule_id: Optional[int] = Query(None),
    class_date: Optional[date] = Query(None),
    auth: dict = Depends(verify_bearer_token),
):
    """Class-access sources a member can use (same rules as booking: validity dates,
    include_classes, remaining quota, class pass type restriction). Without schedule_id the
    type restriction is not applied; without class_date today is used."""
    check_permission(auth, "class.view")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        class_type_id = None
        if schedule_id:
            cursor.execute("SELECT class_type_id FROM class_schedules WHERE id = %s", (schedule_id,))
            row = cursor.fetchone()
            if not row:
                raise _http("SCHEDULE_NOT_FOUND", "Jadwal tidak ditemukan", status.HTTP_404_NOT_FOUND)
            class_type_id = row["class_type_id"]
        options = list_class_access_options(cursor, user_id, class_type_id, class_date or date.today())
        return {
            "success": True,
            "data": {
                "options": options,
                "has_access": len(options) > 0,
            },
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting access options: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_ACCESS_OPTIONS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


# ============== Class Packages ==============

@router.get("/packages")
def get_class_packages(
    auth: dict = Depends(verify_bearer_token),
):
    """Get all class packages"""
    check_permission(auth, "class.view")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT cp.*, ct.name as class_type_name
            FROM class_packages cp
            LEFT JOIN class_types ct ON cp.class_type_id = ct.id
            WHERE cp.is_active = 1
            ORDER BY cp.price ASC
            """
        )
        packages = cursor.fetchall()

        for pkg in packages:
            pkg["price"] = float(pkg["price"]) if pkg.get("price") else 0

        return {
            "success": True,
            "data": packages,
        }
    except Exception as e:
        logger.error(f"Error fetching class packages: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "FETCH_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/packages", status_code=status.HTTP_201_CREATED)
def create_class_package(
    request: ClassPackageCreate,
    auth: dict = Depends(verify_bearer_token),
):
    """Create a new class package"""
    check_permission(auth, "class.create")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        if request.class_type_id:
            cursor.execute("SELECT id FROM class_types WHERE id = %s AND is_active = 1", (request.class_type_id,))
            if not cursor.fetchone():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={"error_code": "CLASS_TYPE_NOT_FOUND", "message": "Tipe kelas tidak ditemukan"},
                )

        cursor.execute(
            """
            INSERT INTO class_packages
            (name, description, class_count, price, valid_days, class_type_id, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                request.name,
                request.description,
                request.class_count,
                request.price,
                request.valid_days,
                request.class_type_id,
                datetime.now(),
            ),
        )
        conn.commit()

        return {
            "success": True,
            "message": "Paket kelas berhasil dibuat",
            "data": {"id": cursor.lastrowid},
        }

    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error creating class package: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "CREATE_CLASS_PACKAGE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.put("/packages/{package_id}")
def update_class_package(
    package_id: int,
    request: ClassPackageUpdate,
    auth: dict = Depends(verify_bearer_token),
):
    """Update a class package"""
    check_permission(auth, "class.update")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("SELECT id FROM class_packages WHERE id = %s", (package_id,))
        if not cursor.fetchone():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "PACKAGE_NOT_FOUND", "message": "Paket kelas tidak ditemukan"},
            )

        update_fields = []
        params = []

        if request.name is not None:
            update_fields.append("name = %s")
            params.append(request.name)
        if request.description is not None:
            update_fields.append("description = %s")
            params.append(request.description)
        if request.class_count is not None:
            update_fields.append("class_count = %s")
            params.append(request.class_count)
        if request.price is not None:
            update_fields.append("price = %s")
            params.append(request.price)
        if request.valid_days is not None:
            update_fields.append("valid_days = %s")
            params.append(request.valid_days)
        if request.class_type_id is not None:
            cursor.execute("SELECT id FROM class_types WHERE id = %s AND is_active = 1", (request.class_type_id,))
            if not cursor.fetchone():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={"error_code": "CLASS_TYPE_NOT_FOUND", "message": "Tipe kelas tidak ditemukan"},
                )
            update_fields.append("class_type_id = %s")
            params.append(request.class_type_id)

        if not update_fields:
            return {"success": True, "message": "Tidak ada perubahan"}

        update_fields.append("updated_at = %s")
        params.append(datetime.now())
        params.append(package_id)

        cursor.execute(
            f"UPDATE class_packages SET {', '.join(update_fields)} WHERE id = %s",
            params,
        )
        conn.commit()

        return {
            "success": True,
            "message": "Paket kelas berhasil diupdate",
        }

    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error updating class package: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "UPDATE_CLASS_PACKAGE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.delete("/packages/{package_id}")
def delete_class_package(package_id: int, auth: dict = Depends(verify_bearer_token)):
    """Delete a class package (soft delete)"""
    check_permission(auth, "class.delete")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("SELECT id FROM class_packages WHERE id = %s", (package_id,))
        if not cursor.fetchone():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "PACKAGE_NOT_FOUND", "message": "Paket kelas tidak ditemukan"},
            )

        # Check if package is in use by active passes
        cursor.execute(
            "SELECT COUNT(*) as count FROM member_class_passes WHERE class_package_id = %s AND status = 'active'",
            (package_id,),
        )
        if cursor.fetchone()["count"] > 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error_code": "PACKAGE_IN_USE",
                    "message": "Paket kelas sedang digunakan oleh member aktif.",
                },
            )

        cursor.execute(
            "UPDATE class_packages SET is_active = 0, updated_at = %s WHERE id = %s",
            (datetime.now(), package_id),
        )
        conn.commit()

        return {
            "success": True,
            "message": "Paket kelas berhasil dihapus",
        }

    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error deleting class package: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "DELETE_CLASS_PACKAGE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


# ============== Member Class Passes (CMS) ==============

@router.get("/member-passes")
def get_member_class_passes(
    user_id: int = None,
    status_filter: str = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    auth: dict = Depends(verify_bearer_token),
    branch_id: int = Depends(get_branch_id),
):
    """Get member class passes grouped by member"""
    check_permission(auth, "class.view")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        where_clauses = ["1=1"]
        params = []

        if user_id:
            where_clauses.append("mcp.user_id = %s")
            params.append(user_id)

        if status_filter:
            where_clauses.append("mcp.status = %s")
            params.append(status_filter)

        if branch_id:
            where_clauses.append("mcp.transaction_id IN (SELECT id FROM transactions WHERE branch_id = %s)")
            params.append(branch_id)

        where_sql = "WHERE " + " AND ".join(where_clauses)

        # Count distinct members
        cursor.execute(
            f"SELECT COUNT(DISTINCT mcp.user_id) as total FROM member_class_passes mcp {where_sql}",
            params,
        )
        total = cursor.fetchone()["total"]

        # Get paginated member IDs
        offset_val = (page - 1) * limit
        cursor.execute(
            f"""
            SELECT mcp.user_id, u.name as member_name, u.email as member_email, u.phone as member_phone,
                   COUNT(*) as pass_count,
                   SUM(mcp.total_classes) as total_classes,
                   SUM(mcp.used_classes) as total_used,
                   SUM(mcp.remaining_classes) as total_remaining,
                   SUM(CASE WHEN mcp.status = 'active' THEN 1 ELSE 0 END) as active_count
            FROM member_class_passes mcp
            JOIN users u ON mcp.user_id = u.id
            {where_sql}
            GROUP BY mcp.user_id, u.name, u.email, u.phone
            ORDER BY active_count DESC, total_remaining DESC
            LIMIT %s OFFSET %s
            """,
            params + [limit, offset_val],
        )
        members = cursor.fetchall()
        member_ids = [m["user_id"] for m in members]

        # Fetch all passes for these members
        if member_ids:
            placeholders = ",".join(["%s"] * len(member_ids))
            pass_where = where_clauses.copy()
            pass_params = params.copy()
            pass_where.append(f"mcp.user_id IN ({placeholders})")
            pass_params.extend(member_ids)
            pass_where_sql = "WHERE " + " AND ".join(pass_where)

            cursor.execute(
                f"""
                SELECT mcp.*, cp.name as package_name, cp.class_count as package_class_count,
                       cp.valid_days, cp.price
                FROM member_class_passes mcp
                JOIN class_packages cp ON mcp.class_package_id = cp.id
                {pass_where_sql}
                ORDER BY mcp.status = 'active' DESC, mcp.created_at DESC
                """,
                pass_params,
            )
            all_passes = cursor.fetchall()

            # Group passes by user_id
            passes_by_user = {}
            for p in all_passes:
                p["price"] = float(p["price"]) if p.get("price") else 0
                if p.get("expire_date") and p["status"] == "active":
                    remaining_days = (p["expire_date"] - date.today()).days
                    p["remaining_days"] = max(0, remaining_days)
                else:
                    p["remaining_days"] = None
                passes_by_user.setdefault(p["user_id"], []).append(p)
        else:
            passes_by_user = {}

        # Build response
        data = []
        for m in members:
            m["total_classes"] = int(m["total_classes"] or 0)
            m["total_used"] = int(m["total_used"] or 0)
            m["total_remaining"] = int(m["total_remaining"] or 0)
            m["active_count"] = int(m["active_count"] or 0)
            m["passes"] = passes_by_user.get(m["user_id"], [])
            data.append(m)

        return {
            "success": True,
            "data": data,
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
        logger.error(f"Error fetching member class passes: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "FETCH_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


# ============== Book Class for Member (CMS) ==============

@router.post("/bookings", status_code=status.HTTP_201_CREATED)
def book_class_for_member(
    request: BookClassForMemberRequest,
    branch_id: Optional[int] = Depends(get_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """Book a class on behalf of a member (CMS staff). Same rules as the member endpoint
    (weekday, not past/started, advance days, capacity, valid access); staff may pick the
    access source (access_type + access_id)."""
    _check_class_book(auth, "class.create")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        if (request.access_type is None) != (request.access_id is None):
            raise _http("INVALID_ACCESS", "access_type dan access_id harus diisi bersamaan")

        cursor.execute("SELECT id, name FROM users WHERE id = %s AND is_active = 1", (request.user_id,))
        member = cursor.fetchone()
        if not member:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "USER_NOT_FOUND", "message": "Member tidak ditemukan"},
            )
        # End the read snapshot so every read after the schedule lock sees fresh data
        conn.commit()

        preferred = (
            {"access_type": request.access_type, "id": request.access_id}
            if request.access_type else None
        )
        for attempt in range(3):
            try:
                result = perform_class_booking(
                    conn, cursor,
                    user_id=request.user_id,
                    schedule_id=request.schedule_id,
                    class_date=request.class_date,
                    branch_id=branch_id,
                    preferred_access=preferred,
                    for_staff=True,
                )
                conn.commit()
                break
            except Exception as e:
                if attempt < 2 and is_retryable_lock_error(e):
                    conn.rollback()
                    continue
                raise

        result["member_name"] = member["name"]
        return {
            "success": True,
            "message": f"Booking kelas berhasil untuk {member['name']}",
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
                detail={"error_code": "ALREADY_BOOKED", "message": "Member sudah booking kelas ini"},
            )
        logger.error(f"Error booking class for member: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "BOOK_CLASS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()
