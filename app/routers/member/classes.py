"""
Member Classes Router - Class schedules and booking for members
"""
import json
import logging
from datetime import datetime, date, timedelta, time as dtime
from typing import Optional

from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel, Field
from pymysql.err import IntegrityError, OperationalError

from app.db import get_db_connection
from app.services.branch_closure import closed_reason, closures_between, ensure_branch_open
from app.services.notify import fmt_when, notify
from app.middleware import verify_bearer_token, get_branch_id

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/classes", tags=["Member - Classes"])


# ============== Request Models ==============

class BookClassRequest(BaseModel):
    schedule_id: int
    class_date: date
    # Optional: which access source to use (from `access_options`), validated server-side
    access_type: Optional[str] = Field(None, pattern=r"^(membership|class_pass)$")
    access_id: Optional[int] = None


class JoinWaitlistRequest(BaseModel):
    schedule_id: int
    class_date: date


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


def cancel_and_refund_bookings(cursor, bookings, reason: str, notify_member: bool = True) -> int:
    """Cancel (status booked only, guarded) and refund each booking. Returns count.
    notify_member=True (dibatalkan gym/staff) → member dapat notifikasi in-app."""
    cancelled = 0
    now = datetime.now()
    schedules = {}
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
            if notify_member and b.get("user_id"):
                sid = b.get("schedule_id")
                if sid not in schedules:
                    cursor.execute(
                        """
                        SELECT cs.branch_id, cs.start_time, ct.name AS class_name
                        FROM class_schedules cs JOIN class_types ct ON ct.id = cs.class_type_id
                        WHERE cs.id = %s
                        """,
                        (sid,),
                    )
                    schedules[sid] = cursor.fetchone() or {}
                sc = schedules[sid]
                notify(
                    cursor, b["user_id"], ntype="warning", branch_id=sc.get("branch_id"),
                    title="Kelas dibatalkan",
                    message=(f"Booking {sc.get('class_name') or 'kelas'} "
                             f"{fmt_when(b['class_date'], sc.get('start_time'))} dibatalkan"
                             f"{': ' + reason if reason else ''}. Kredit kelas sudah dikembalikan."),
                    data={"target": "class_booking", "booking_id": b["id"]},
                )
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
    out = {(r["schedule_id"], str(r["class_date"])): r["reason"] for r in cursor.fetchall()}

    # Tanggal tutup cabang → sesi di hari itu dianggap dibatalkan
    cursor.execute(
        f"SELECT id, branch_id FROM class_schedules WHERE id IN ({placeholders})",
        list(schedule_ids),
    )
    by_branch = {}
    for r in cursor.fetchall():
        by_branch.setdefault(r["branch_id"], []).append(r["id"])
    for row in closures_between(cursor, by_branch.keys(), date_from, date_to):
        targets = (
            [sid for ids in by_branch.values() for sid in ids]
            if row["branch_id"] is None else by_branch.get(row["branch_id"], [])
        )
        d = max(row["start_date"], date_from)
        while d <= min(row["end_date"], date_to):
            for sid in targets:
                out.setdefault((sid, str(d)), closed_reason(row))
            d += timedelta(days=1)
    return out


def perform_class_booking(conn, cursor, *, user_id: int, schedule_id: int, class_date: date,
                          branch_id: Optional[int] = None, preferred_access: Optional[dict] = None,
                          for_staff: bool = False, branch_gate: bool = True) -> dict:
    """Book one seat in one transaction (schedule row locked, credit rows locked,
    guarded updates). Caller must commit. Raises HTTPException on business errors.

    Lock order: cabang (shared, gerbang tanggal tutup) → jadwal → member → kredit.
    branch_gate=False dipakai promosi waitlist (pemanggil sudah memegang jadwal)."""
    subject = "Member" if for_staff else "Kamu"

    if branch_gate:
        cursor.execute("SELECT branch_id FROM class_schedules WHERE id = %s", (schedule_id,))
        sched_branch = cursor.fetchone()
        if sched_branch:
            ensure_branch_open(cursor, sched_branch["branch_id"], class_date)

    schedule = lock_schedule(cursor, schedule_id)
    if not schedule or not schedule["is_active"] or not schedule["class_type_active"]:
        raise _bad_request("SCHEDULE_NOT_FOUND", "Jadwal kelas tidak ditemukan", status.HTTP_404_NOT_FOUND)

    if branch_id and schedule["branch_id"] != branch_id:
        raise _bad_request(
            "BRANCH_MISMATCH",
            "Jadwal kelas ini berada di cabang lain. Pilih cabang yang sesuai terlebih dahulu.",
        )

    validate_booking_window(cursor, schedule, class_date)

    if not branch_gate:
        ensure_branch_open(cursor, schedule["branch_id"], class_date, lock=False)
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

    # Kunci member: booking kelas lain / PT untuk member yang sama menunggu di sini,
    # jadi cek bentrok jam di bawah selalu melihat booking yang sudah ter-commit.
    cursor.execute("SELECT id FROM users WHERE id = %s FOR UPDATE", (user_id,))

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

    # A waiting entry of this member for this session is fulfilled by this booking
    cursor.execute(
        """
        UPDATE class_waitlist
        SET status = 'promoted', booking_id = %s, promoted_at = %s, updated_at = %s
        WHERE user_id = %s AND schedule_id = %s AND class_date = %s AND status = 'waiting'
        """,
        (booking_id, now, now, user_id, schedule_id, class_date),
    )

    if for_staff:
        notify(
            cursor, user_id, ntype="success", branch_id=schedule["branch_id"],
            title="Kelas dibookingkan",
            message=(f"Kamu terdaftar di kelas {schedule['class_name']} "
                     f"{fmt_when(class_date, schedule['start_time'])}"
                     f"{' · ' + schedule['room'] if schedule.get('room') else ''}. Sampai jumpa!"),
            data={"target": "class_booking", "booking_id": booking_id},
        )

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


# ============== Waitlist helpers (also used by CMS router + nightly job) ==============
#
# Rules: a member can queue for a FULL session (no credit taken). When a seat frees up,
# `promote_waitlist` books waiting members FIFO in the caller's transaction (schedule row
# locked) using `perform_class_booking`, so access validity, locking and guarded credit
# updates are exactly the same as a normal booking. Invalid access -> entry 'skipped'.

_DAY_NAMES_ID = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]
_MONTH_NAMES_ID = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


def format_class_when(class_date: date, start_time) -> str:
    """'Sab, 20 Des 2026 07:00'"""
    t = to_time(start_time)
    return (f"{_DAY_NAMES_ID[class_date.weekday()]}, {class_date.day} "
            f"{_MONTH_NAMES_ID[class_date.month - 1]} {class_date.year} {t.strftime('%H:%M')}")


def insert_notification(cursor, *, user_id: int, branch_id, ntype: str, title: str,
                        message: str, data: dict):
    """Same pattern as app/tasks/membership_jobs.py (in-app notification row)."""
    cursor.execute(
        """
        INSERT INTO notifications (branch_id, user_id, type, title, message, data, created_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (branch_id, user_id, ntype, title[:100], message, json.dumps(data, default=str), datetime.now()),
    )


def expire_started_waitlist(cursor, user_id: Optional[int] = None) -> int:
    """Lazy expiry: waiting entries of sessions that already started -> 'expired'."""
    user_sql = " AND w.user_id = %s" if user_id else ""
    params = [datetime.now()] + ([user_id] if user_id else [])
    cursor.execute(
        f"""
        UPDATE class_waitlist w
        JOIN class_schedules cs ON cs.id = w.schedule_id
        SET w.status = 'expired', w.status_note = 'Kelas sudah dimulai', w.updated_at = NOW()
        WHERE w.status = 'waiting' AND TIMESTAMP(w.class_date, cs.start_time) <= %s{user_sql}
        """,
        params,
    )
    return cursor.rowcount


def expire_waitlist(cursor, schedule_id: int, class_date: Optional[date], note: str,
                    notify: bool = False, class_name: Optional[str] = None,
                    start_time=None, branch_id=None) -> int:
    """Expire waiting entries of one session (class_date) or of every upcoming session of
    a schedule (class_date None). Used when a session/schedule is cancelled or changed."""
    if class_date is not None:
        where, params = "schedule_id = %s AND class_date = %s", [schedule_id, class_date]
    else:
        where, params = "schedule_id = %s AND class_date >= CURDATE()", [schedule_id]
    cursor.execute(
        f"SELECT id, user_id, class_date FROM class_waitlist WHERE {where} AND status = 'waiting' FOR UPDATE",
        params,
    )
    rows = cursor.fetchall()
    if not rows:
        return 0
    ids = [r["id"] for r in rows]
    placeholders = ",".join(["%s"] * len(ids))
    cursor.execute(
        f"""
        UPDATE class_waitlist SET status = 'expired', status_note = %s, updated_at = %s
        WHERE id IN ({placeholders}) AND status = 'waiting'
        """,
        [(note or "")[:255], datetime.now()] + ids,
    )
    if notify and class_name:
        for r in rows:
            when = format_class_when(r["class_date"], start_time) if start_time is not None else str(r["class_date"])
            insert_notification(
                cursor, user_id=r["user_id"], branch_id=branch_id, ntype="warning",
                title="Waitlist kelas berakhir",
                message=f"Waitlist kelas {class_name} ({when}) berakhir: {note}.",
                data={"action": "view_class_bookings", "kind": "class_waitlist_expired",
                      "schedule_id": schedule_id, "class_date": str(r["class_date"])},
            )
    return len(rows)


def promote_waitlist(conn, cursor, schedule_id: int, class_date: date) -> dict:
    """Fill free seats of one session from its waitlist (FIFO), inside the caller's
    transaction. Caller must already hold the schedule row lock (lock_schedule) and
    commit afterwards. Returns {"promoted": [...], "skipped": [...], "expired": n}."""
    result = {"promoted": [], "skipped": [], "expired": 0}
    schedule = lock_schedule(cursor, schedule_id)  # re-entrant within the transaction
    if not schedule:
        return result

    start_dt = class_start_datetime(class_date, schedule["start_time"])
    if not schedule["is_active"] or not schedule["class_type_active"]:
        result["expired"] = expire_waitlist(cursor, schedule_id, class_date, "Jadwal kelas tidak aktif")
        return result
    if datetime.now() >= start_dt:
        result["expired"] = expire_waitlist(cursor, schedule_id, class_date, "Kelas sudah dimulai")
        return result
    if get_cancelled_sessions(cursor, [schedule_id], class_date, class_date):
        result["expired"] = expire_waitlist(cursor, schedule_id, class_date, "Sesi kelas dibatalkan")
        return result

    when = format_class_when(class_date, schedule["start_time"])
    guard = 0
    while count_occupied_seats(cursor, schedule_id, class_date) < schedule["capacity"]:
        guard += 1
        if guard > 500:  # safety net, capacity-bounded in practice
            break
        cursor.execute(
            """
            SELECT id, user_id FROM class_waitlist
            WHERE schedule_id = %s AND class_date = %s AND status = 'waiting'
            ORDER BY id ASC LIMIT 1
            FOR UPDATE
            """,
            (schedule_id, class_date),
        )
        entry = cursor.fetchone()
        if not entry:
            break

        cursor.execute("SAVEPOINT wl_promote")
        try:
            booked = perform_class_booking(
                conn, cursor, user_id=entry["user_id"], schedule_id=schedule_id,
                class_date=class_date, branch_id=None, for_staff=False, branch_gate=False,
            )
        except HTTPException as e:
            cursor.execute("ROLLBACK TO SAVEPOINT wl_promote")
            detail = e.detail if isinstance(e.detail, dict) else {}
            code = detail.get("error_code", "")
            if code == "CLASS_FULL":
                break
            if code == "TOO_FAR_ADVANCE":
                break  # still outside the booking window: keep the queue as is
            if code in ("CLASS_STARTED", "PAST_DATE", "SESSION_CANCELLED", "SCHEDULE_NOT_FOUND",
                        "INVALID_DATE"):
                result["expired"] += expire_waitlist(cursor, schedule_id, class_date, detail.get("message") or code)
                break
            note = {
                "NO_CLASS_ACCESS": "Tidak punya akses kelas yang berlaku saat kursi tersedia",
                "CLASS_TIME_CONFLICT": "Bentrok dengan kelas lain",
                "PT_TIME_CONFLICT": "Bentrok dengan sesi PT",
                "ALREADY_BOOKED": "Sudah terdaftar di kelas ini",
            }.get(code, detail.get("message") or code or "Gagal dipromosikan")
            cursor.execute(
                """
                UPDATE class_waitlist SET status = 'skipped', status_note = %s, updated_at = %s
                WHERE id = %s AND status = 'waiting'
                """,
                (note[:255], datetime.now(), entry["id"]),
            )
            result["skipped"].append({"waitlist_id": entry["id"], "user_id": entry["user_id"], "reason": code})
            if code != "ALREADY_BOOKED":
                insert_notification(
                    cursor, user_id=entry["user_id"], branch_id=schedule["branch_id"], ntype="warning",
                    title="Kursi kelas terlewat",
                    message=(f"Ada kursi kosong di kelas {schedule['class_name']} ({when}), "
                             f"tapi kamu dilewati: {note}."),
                    data={"action": "view_class_bookings", "kind": "class_waitlist_skipped",
                          "schedule_id": schedule_id, "class_date": str(class_date)},
                )
            continue
        except IntegrityError as e:
            if not is_duplicate_key_error(e):
                raise
            cursor.execute("ROLLBACK TO SAVEPOINT wl_promote")
            cursor.execute(
                "UPDATE class_waitlist SET status = 'skipped', status_note = %s, updated_at = %s "
                "WHERE id = %s AND status = 'waiting'",
                ("Sudah terdaftar di kelas ini", datetime.now(), entry["id"]),
            )
            result["skipped"].append({"waitlist_id": entry["id"], "user_id": entry["user_id"],
                                      "reason": "ALREADY_BOOKED"})
            continue
        cursor.execute("RELEASE SAVEPOINT wl_promote")
        # perform_class_booking already set this entry to 'promoted' with the booking id
        result["promoted"].append({"waitlist_id": entry["id"], "user_id": entry["user_id"],
                                   "booking_id": booked["booking_id"]})
        access_txt = ("membership " + booked["access_name"]) if booked["access_type"] == "membership" \
            else f"1 kredit {booked['access_name']}"
        insert_notification(
            cursor, user_id=entry["user_id"], branch_id=schedule["branch_id"], ntype="success",
            title="Kamu dapat kursi!",
            message=f"Kamu dapat kursi di kelas {schedule['class_name']}, {when}. Memakai {access_txt}.",
            data={"action": "view_class_bookings", "kind": "class_waitlist_promoted",
                  "booking_id": booked["booking_id"], "schedule_id": schedule_id,
                  "class_date": str(class_date)},
        )
    return result


def promote_waitlist_for_schedule(conn, cursor, schedule_id: int) -> dict:
    """Run promotion for every upcoming session of a schedule that has waiting entries
    (e.g. after a capacity increase). Caller holds the schedule lock and commits."""
    cursor.execute(
        """
        SELECT DISTINCT class_date FROM class_waitlist
        WHERE schedule_id = %s AND status = 'waiting' AND class_date >= CURDATE()
        ORDER BY class_date
        """,
        (schedule_id,),
    )
    total = {"promoted": [], "skipped": [], "expired": 0}
    for r in cursor.fetchall():
        res = promote_waitlist(conn, cursor, schedule_id, r["class_date"])
        total["promoted"] += res["promoted"]
        total["skipped"] += res["skipped"]
        total["expired"] += res["expired"]
    return total


def waitlist_snapshot(cursor, schedule_ids, date_from: date, date_to: date, user_id: int):
    """({(sid, 'YYYY-MM-DD'): waiting_count}, {(sid, date): {"id", "position"}}) for
    sessions that have not started yet (started ones are expired lazily / nightly)."""
    counts, mine = {}, {}
    if not schedule_ids:
        return counts, mine
    placeholders = ",".join(["%s"] * len(schedule_ids))
    cursor.execute(
        f"""
        SELECT w.id, w.schedule_id, w.class_date, w.user_id
        FROM class_waitlist w
        JOIN class_schedules cs ON cs.id = w.schedule_id
        WHERE w.schedule_id IN ({placeholders}) AND w.class_date BETWEEN %s AND %s
          AND w.status = 'waiting' AND TIMESTAMP(w.class_date, cs.start_time) > NOW()
        ORDER BY w.id ASC
        """,
        list(schedule_ids) + [date_from, date_to],
    )
    for r in cursor.fetchall():
        key = (r["schedule_id"], str(r["class_date"]))
        counts[key] = counts.get(key, 0) + 1
        if r["user_id"] == user_id:
            mine[key] = {"id": r["id"], "position": counts[key]}
    return counts, mine


def public_access_options(options) -> list:
    """Access options shaped for the member app."""
    return [
        {
            "access_type": o["access_type"],
            "access_id": o["id"],
            "name": o["name"],
            "unlimited": bool(o["unlimited"]),
            "remaining": o["remaining"],
            "valid_until": o["valid_until"],
            "class_type_id": o.get("class_type_id"),
        }
        for o in options
    ]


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

        # 3. Upcoming sessions within the booking window (class_booking_advance_days),
        #    same shape as /schedules (seats, my booking, waitlist, access options)
        advance_days = get_int_setting(cursor, "class_booking_advance_days", 7)
        date_from = date.today()
        date_to = date_from + timedelta(days=advance_days)
        schedules = _fetch_active_schedules(cursor, branch_id, class_type_id)
        upcoming = _build_sessions(cursor, schedules, date_from, date_to, auth["user_id"])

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


def _fetch_active_schedules(cursor, branch_id: Optional[int], class_type_id: Optional[int] = None):
    """Active schedules (active class type) with class/trainer/branch info."""
    where_clauses = ["cs.is_active = 1", "ct.is_active = 1"]
    params = []
    if class_type_id:
        where_clauses.append("cs.class_type_id = %s")
        params.append(class_type_id)
    if branch_id:
        where_clauses.append("cs.branch_id = %s")
        params.append(branch_id)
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
               u.name as trainer_name, COALESCE((SELECT file_path FROM images WHERE category = 'pt' AND reference_id = t.id AND is_active = 1 ORDER BY sort_order ASC, id ASC LIMIT 1), u.avatar) as trainer_photo,
               br.name as branch_name, br.code as branch_code
        FROM class_schedules cs
        JOIN class_types ct ON cs.class_type_id = ct.id
        LEFT JOIN trainers t ON cs.trainer_id = t.id
        LEFT JOIN users u ON t.user_id = u.id
        LEFT JOIN branches br ON cs.branch_id = br.id
        WHERE {" AND ".join(where_clauses)}
        ORDER BY cs.day_of_week ASC, cs.start_time ASC
        """,
        params,
    )
    return cursor.fetchall()


def _build_sessions(cursor, schedules, date_from: date, date_to: date, user_id: int,
                    with_access: bool = True) -> list:
    """Expand weekly schedules into dated sessions with seats, my booking, waitlist and
    (optionally) the member's valid access options for each session. Batched queries."""
    advance_days = get_int_setting(cursor, "class_booking_advance_days", 7)
    cancel_hours = get_int_setting(cursor, "class_cancel_hours", 1)
    last_bookable_date = date.today() + timedelta(days=advance_days)
    schedule_ids = [s["id"] for s in schedules]

    booking_counts, user_bookings = {}, {}
    if schedule_ids:
        placeholders = ",".join(["%s"] * len(schedule_ids))
        cursor.execute(
            f"""
            SELECT schedule_id, class_date, COUNT(*) AS booked FROM class_bookings
            WHERE schedule_id IN ({placeholders}) AND class_date BETWEEN %s AND %s
              AND status IN {OCCUPYING_STATUSES_SQL}
            GROUP BY schedule_id, class_date
            """,
            schedule_ids + [date_from, date_to],
        )
        for r in cursor.fetchall():
            booking_counts[(r["schedule_id"], str(r["class_date"]))] = int(r["booked"])
        cursor.execute(
            f"""
            SELECT id, schedule_id, class_date, status FROM class_bookings
            WHERE user_id = %s AND schedule_id IN ({placeholders})
              AND class_date BETWEEN %s AND %s AND status != 'cancelled'
            """,
            [user_id] + schedule_ids + [date_from, date_to],
        )
        for r in cursor.fetchall():
            user_bookings[(r["schedule_id"], str(r["class_date"]))] = r
    cancelled_sessions = get_cancelled_sessions(cursor, schedule_ids, date_from, date_to)
    wl_counts, wl_mine = waitlist_snapshot(cursor, schedule_ids, date_from, date_to, user_id)

    access_cache = {}
    now = datetime.now()
    result = []
    current_date = date_from
    while current_date <= date_to:
        dow = dow_sunday0(current_date)
        for schedule in schedules:
            if schedule["day_of_week"] != dow:
                continue
            key = (schedule["id"], str(current_date))
            booked = booking_counts.get(key, 0)
            my_booking = user_bookings.get(key)
            capacity = schedule["capacity"]
            start_dt = class_start_datetime(current_date, schedule["start_time"])
            end_dt = class_start_datetime(current_date, schedule["end_time"])
            is_past = now >= start_dt
            is_full = booked >= capacity
            is_cancelled = key in cancelled_sessions
            in_window = current_date <= last_bookable_date
            wl_count = wl_counts.get(key, 0)
            my_wl = wl_mine.get(key)
            is_bookable = (not is_past and not is_full and not is_cancelled
                           and my_booking is None and in_window)

            access_options = []
            if with_access and not is_past and not is_cancelled and my_booking is None:
                ck = (schedule["class_type_id"], current_date)
                if ck not in access_cache:
                    access_cache[ck] = public_access_options(
                        list_class_access_options(cursor, user_id, schedule["class_type_id"], current_date)
                    )
                access_options = access_cache[ck]

            result.append({
                "id": schedule["id"],
                "class_type_id": schedule["class_type_id"],
                "class_name": schedule["class_name"],
                "class_description": schedule["class_description"],
                "class_image": schedule["class_image"],
                "color": schedule["color"],
                "trainer_name": schedule["trainer_name"],
                "trainer_photo": schedule.get("trainer_photo"),
                "branch_id": schedule["branch_id"],
                "branch_name": schedule["branch_name"],
                "branch_code": schedule["branch_code"],
                "start_time": str(schedule["start_time"]),
                "end_time": str(schedule["end_time"]),
                "room": schedule["room"],
                "capacity": capacity,
                "class_date": str(current_date),
                "booked_count": booked,
                "available_slots": max(0, capacity - booked),
                "is_full": is_full,
                "is_booked": my_booking is not None,
                "booking_id": my_booking["id"] if my_booking else None,
                "booking_status": my_booking["status"] if my_booking else None,
                "is_past": is_past,
                "is_ongoing": start_dt <= now < end_dt,
                "is_cancelled": is_cancelled,
                "cancel_reason": cancelled_sessions.get(key),
                "is_bookable": is_bookable,
                "in_booking_window": in_window,
                "cancel_deadline": (start_dt - timedelta(hours=cancel_hours)).isoformat(),
                "can_cancel": bool(my_booking and my_booking["status"] == "booked"
                                   and now <= start_dt - timedelta(hours=cancel_hours)),
                "waitlist_count": wl_count,
                "my_waitlist_id": my_wl["id"] if my_wl else None,
                "my_waitlist_position": my_wl["position"] if my_wl else None,
                "can_join_waitlist": (
                    is_full and not is_past and not is_cancelled and in_window
                    and my_booking is None and my_wl is None and wl_count < capacity
                ),
                "access_options": access_options,
                "has_access": len(access_options) > 0,
            })
        current_date += timedelta(days=1)
    return result


@router.get("/schedules")
def get_class_schedules(
    class_type_id: Optional[int] = Query(None),
    date_from: date = Query(default_factory=date.today),
    date_to: Optional[date] = Query(None),
    include_access: bool = Query(True, description="Sertakan access_options per sesi"),
    branch_id: Optional[int] = Depends(get_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """Class sessions with availability, my booking, waitlist (waitlist_count,
    my_waitlist_position) and the member's valid access options per session."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        if not date_to:
            date_to = date_from + timedelta(days=7)
        if (date_to - date_from).days > 31:
            raise _bad_request("RANGE_TOO_LARGE", "Rentang tanggal maksimal 31 hari")

        schedules = _fetch_active_schedules(cursor, branch_id, class_type_id)
        result = _build_sessions(cursor, schedules, date_from, date_to, auth["user_id"],
                                 with_access=include_access)
        return {
            "success": True,
            "data": result,
            "meta": {
                "booking_advance_days": get_int_setting(cursor, "class_booking_advance_days", 7),
                "class_cancel_hours": get_int_setting(cursor, "class_cancel_hours", 1),
            },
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


@router.get("/calendar-summary")
def get_calendar_summary(
    date_from: date = Query(default_factory=date.today),
    date_to: Optional[date] = Query(None),
    branch_id: Optional[int] = Depends(get_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """Light per-date summary for the date strip: class_count (sessions not cancelled),
    cancelled_count, my_booking_count, my_waitlist_count, bookable_count (seats left and
    not started). Default range: today .. today + class_booking_advance_days."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        advance_days = get_int_setting(cursor, "class_booking_advance_days", 7)
        if not date_to:
            date_to = date.today() + timedelta(days=advance_days)
        if (date_to - date_from).days > 62:
            raise _bad_request("RANGE_TOO_LARGE", "Rentang tanggal maksimal 62 hari")

        schedules = _fetch_active_schedules(cursor, branch_id)
        sessions = _build_sessions(cursor, schedules, date_from, date_to, auth["user_id"],
                                   with_access=False)
        days = {}
        d = date_from
        while d <= date_to:
            days[str(d)] = {
                "date": str(d), "class_count": 0, "cancelled_count": 0, "my_booking_count": 0,
                "my_waitlist_count": 0, "bookable_count": 0, "has_cancelled": False,
                "in_booking_window": d <= date.today() + timedelta(days=advance_days),
            }
            d += timedelta(days=1)
        for s in sessions:
            row = days[s["class_date"]]
            if s["is_cancelled"]:
                row["cancelled_count"] += 1
                row["has_cancelled"] = True
            else:
                row["class_count"] += 1
            if s["is_booked"]:
                row["my_booking_count"] += 1
            if s["my_waitlist_id"]:
                row["my_waitlist_count"] += 1
            if s["is_bookable"]:
                row["bookable_count"] += 1

        return {
            "success": True,
            "data": {
                "dates": list(days.values()),
                "booking_advance_days": advance_days,
                "class_cancel_hours": get_int_setting(cursor, "class_cancel_hours", 1),
            },
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting calendar summary: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_CALENDAR_SUMMARY_FAILED", "message": str(e)},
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
    """Book a class (seat + credit consumed atomically; must match the selected branch).
    Optional access_type + access_id picks one of the session's `access_options`
    (validated server-side with the same rules; otherwise the default order is used)."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        if (request.access_type is None) != (request.access_id is None):
            raise _bad_request("INVALID_ACCESS", "access_type dan access_id harus diisi bersamaan")
        preferred = (
            {"access_type": request.access_type, "id": request.access_id}
            if request.access_type else None
        )
        for attempt in range(3):
            try:
                result = perform_class_booking(
                    conn, cursor,
                    user_id=auth["user_id"],
                    schedule_id=request.schedule_id,
                    class_date=request.class_date,
                    branch_id=branch_id,
                    preferred_access=preferred,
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
    """Cancel a class booking (member, respects class_cancel_hours window). The freed seat
    is offered to the session waitlist (FIFO) in the same transaction."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        user_id = auth["user_id"]
        promoted = {"promoted": [], "skipped": [], "expired": 0}

        for attempt in range(3):
            try:
                cursor.execute(
                    "SELECT schedule_id FROM class_bookings WHERE id = %s AND user_id = %s",
                    (booking_id, user_id),
                )
                ref = cursor.fetchone()
                if not ref:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail={"error_code": "BOOKING_NOT_FOUND", "message": "Booking tidak ditemukan"},
                    )
                # End the read snapshot, then lock the schedule first (same lock order as
                # booking) so seat counts / promotion see fresh data.
                conn.commit()
                lock_schedule(cursor, ref["schedule_id"])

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

                if cancel_and_refund_bookings(cursor, [booking], "Dibatalkan oleh member",
                                              notify_member=False) != 1:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail={"error_code": "BOOKING_ALREADY_PROCESSED", "message": "Booking sudah diproses"},
                    )

                promoted = promote_waitlist(conn, cursor, booking["schedule_id"], booking["class_date"])
                conn.commit()
                break
            except Exception as e:
                if attempt < 2 and is_retryable_lock_error(e):
                    conn.rollback()
                    continue
                raise

        return {
            "success": True,
            "message": "Booking berhasil dibatalkan",
            "data": {"waitlist_promoted": len(promoted["promoted"])},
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


# ============== Waitlist ==============

@router.post("/waitlist")
def join_waitlist(
    request: JoinWaitlistRequest,
    auth: dict = Depends(verify_bearer_token),
    branch_id: Optional[int] = Depends(get_branch_id),
):
    """Join the waitlist of a FULL session (no credit taken now). Requires a currently
    valid class access for that class type/date. Queue length is capped at capacity."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    user_id = auth["user_id"]
    try:
        for attempt in range(3):
            try:
                schedule = lock_schedule(cursor, request.schedule_id)
                if not schedule or not schedule["is_active"] or not schedule["class_type_active"]:
                    raise _bad_request("SCHEDULE_NOT_FOUND", "Jadwal kelas tidak ditemukan",
                                       status.HTTP_404_NOT_FOUND)
                if branch_id and schedule["branch_id"] != branch_id:
                    raise _bad_request(
                        "BRANCH_MISMATCH",
                        "Jadwal kelas ini berada di cabang lain. Pilih cabang yang sesuai terlebih dahulu.",
                    )
                validate_booking_window(cursor, schedule, request.class_date)
                if get_cancelled_sessions(cursor, [request.schedule_id], request.class_date, request.class_date):
                    raise _bad_request("SESSION_CANCELLED", "Sesi kelas ini dibatalkan oleh studio")

                cursor.execute(
                    """
                    SELECT id FROM class_bookings
                    WHERE user_id = %s AND schedule_id = %s AND class_date = %s AND status != 'cancelled'
                    """,
                    (user_id, request.schedule_id, request.class_date),
                )
                if cursor.fetchone():
                    raise _bad_request("ALREADY_BOOKED", "Anda sudah booking kelas ini")

                cursor.execute(
                    """
                    SELECT id, user_id FROM class_waitlist
                    WHERE schedule_id = %s AND class_date = %s AND status = 'waiting'
                    ORDER BY id ASC
                    """,
                    (request.schedule_id, request.class_date),
                )
                queue = cursor.fetchall()
                if queue and count_occupied_seats(cursor, request.schedule_id, request.class_date) \
                        < schedule["capacity"]:
                    # A seat was freed by a path without a promotion hook: serve the queue
                    # first and persist that result even if this join is then refused.
                    promote_waitlist(conn, cursor, request.schedule_id, request.class_date)
                    conn.commit()
                    schedule = lock_schedule(cursor, request.schedule_id)
                    cursor.execute(
                        """
                        SELECT id, user_id FROM class_waitlist
                        WHERE schedule_id = %s AND class_date = %s AND status = 'waiting'
                        ORDER BY id ASC
                        """,
                        (request.schedule_id, request.class_date),
                    )
                    queue = cursor.fetchall()
                if any(q["user_id"] == user_id for q in queue):
                    raise _bad_request("ALREADY_WAITLISTED", "Kamu sudah ada di waitlist kelas ini")

                if count_occupied_seats(cursor, request.schedule_id, request.class_date) < schedule["capacity"]:
                    raise _bad_request("SEATS_AVAILABLE", "Masih ada kursi kosong, silakan booking langsung")
                if len(queue) >= schedule["capacity"]:
                    raise _bad_request("WAITLIST_FULL", "Waitlist kelas ini sudah penuh")

                if not list_class_access_options(cursor, user_id, schedule["class_type_id"], request.class_date):
                    raise _bad_request(
                        "NO_CLASS_ACCESS",
                        "Butuh paket kelas: kamu belum punya akses kelas yang berlaku untuk kelas ini.",
                    )

                cursor.execute(
                    """
                    INSERT INTO class_waitlist (schedule_id, class_date, user_id, branch_id, status, created_at)
                    VALUES (%s, %s, %s, %s, 'waiting', %s)
                    """,
                    (request.schedule_id, request.class_date, user_id, schedule["branch_id"], datetime.now()),
                )
                waitlist_id = cursor.lastrowid
                position = len(queue) + 1
                conn.commit()
                break
            except Exception as e:
                if attempt < 2 and is_retryable_lock_error(e):
                    conn.rollback()
                    continue
                raise

        return {
            "success": True,
            "message": f"Kamu masuk waitlist (#{position}). Kredit dipotong otomatis saat dapat kursi.",
            "data": {
                "waitlist_id": waitlist_id,
                "position": position,
                "class_name": schedule["class_name"],
                "class_date": str(request.class_date),
                "start_time": str(schedule["start_time"]),
            },
        }
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        if is_duplicate_key_error(e):
            raise _bad_request("ALREADY_WAITLISTED", "Kamu sudah ada di waitlist kelas ini")
        logger.error(f"Error joining waitlist: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "JOIN_WAITLIST_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.delete("/waitlist/{waitlist_id}")
def leave_waitlist(waitlist_id: int, auth: dict = Depends(verify_bearer_token)):
    """Leave the waitlist (any time before the class starts)."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT w.id, w.class_date, cs.start_time
            FROM class_waitlist w
            JOIN class_schedules cs ON cs.id = w.schedule_id
            WHERE w.id = %s AND w.user_id = %s AND w.status = 'waiting'
            FOR UPDATE OF w
            """,
            (waitlist_id, auth["user_id"]),
        )
        entry = cursor.fetchone()
        if not entry:
            raise _bad_request("WAITLIST_NOT_FOUND", "Data waitlist tidak ditemukan atau sudah diproses",
                               status.HTTP_404_NOT_FOUND)
        now = datetime.now()
        if now >= class_start_datetime(entry["class_date"], entry["start_time"]):
            cursor.execute(
                "UPDATE class_waitlist SET status = 'expired', status_note = 'Kelas sudah dimulai', "
                "updated_at = %s WHERE id = %s AND status = 'waiting'",
                (now, waitlist_id),
            )
            conn.commit()
            raise _bad_request("CLASS_STARTED", "Kelas sudah dimulai, waitlist sudah berakhir")
        cursor.execute(
            "UPDATE class_waitlist SET status = 'left', left_at = %s, updated_at = %s "
            "WHERE id = %s AND status = 'waiting'",
            (now, now, waitlist_id),
        )
        if cursor.rowcount != 1:
            raise _bad_request("WAITLIST_NOT_FOUND", "Data waitlist sudah diproses", status.HTTP_409_CONFLICT)
        conn.commit()
        return {"success": True, "message": "Kamu keluar dari waitlist"}
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error leaving waitlist: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "LEAVE_WAITLIST_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/waitlist/my")
def get_my_waitlist(
    include_history: bool = Query(False, description="Sertakan entri promoted/left/skipped/expired"),
    limit: int = Query(30, ge=1, le=100),
    auth: dict = Depends(verify_bearer_token),
):
    """My waitlist entries. Default: active (waiting) entries with live position."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    user_id = auth["user_id"]
    try:
        if expire_started_waitlist(cursor, user_id):
            conn.commit()
        status_sql = "" if include_history else " AND w.status = 'waiting'"
        cursor.execute(
            f"""
            SELECT w.id, w.schedule_id, w.class_date, w.status, w.booking_id, w.status_note,
                   w.promoted_at, w.left_at, w.created_at,
                   cs.start_time, cs.end_time, cs.room, cs.capacity, cs.class_type_id,
                   ct.name AS class_name, ct.color,
                   u.name AS trainer_name, COALESCE((SELECT file_path FROM images WHERE category = 'pt' AND reference_id = t.id AND is_active = 1 ORDER BY sort_order ASC, id ASC LIMIT 1), u.avatar) AS trainer_photo,
                   br.name AS branch_name, br.code AS branch_code,
                   (SELECT COUNT(*) FROM class_waitlist w2
                    WHERE w2.schedule_id = w.schedule_id AND w2.class_date = w.class_date
                      AND w2.status = 'waiting' AND w2.id <= w.id) AS position,
                   (SELECT COUNT(*) FROM class_waitlist w3
                    WHERE w3.schedule_id = w.schedule_id AND w3.class_date = w.class_date
                      AND w3.status = 'waiting') AS waitlist_count
            FROM class_waitlist w
            JOIN class_schedules cs ON cs.id = w.schedule_id
            JOIN class_types ct ON ct.id = cs.class_type_id
            LEFT JOIN trainers t ON cs.trainer_id = t.id
            LEFT JOIN users u ON t.user_id = u.id
            LEFT JOIN branches br ON br.id = cs.branch_id
            WHERE w.user_id = %s{status_sql}
            ORDER BY (w.status = 'waiting') DESC,
                     CASE WHEN w.status = 'waiting' THEN w.class_date END ASC,
                     CASE WHEN w.status = 'waiting' THEN cs.start_time END ASC,
                     w.id DESC
            LIMIT %s
            """,
            (user_id, limit),
        )
        rows = cursor.fetchall()
        for r in rows:
            r["class_date"] = str(r["class_date"])
            r["start_time"] = str(r["start_time"])
            r["end_time"] = str(r["end_time"])
            for k in ("promoted_at", "left_at", "created_at"):
                if r.get(k):
                    r[k] = r[k].isoformat()
            if r["status"] != "waiting":
                r["position"] = None
            r["position"] = int(r["position"]) if r["position"] is not None else None
            r["waitlist_count"] = int(r["waitlist_count"] or 0)
        return {"success": True, "data": rows}
    except Exception as e:
        conn.rollback()
        logger.error(f"Error getting my waitlist: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_WAITLIST_FAILED", "message": str(e)},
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
                   u.name as trainer_name, COALESCE((SELECT file_path FROM images WHERE category = 'pt' AND reference_id = t.id AND is_active = 1 ORDER BY sort_order ASC, id ASC LIMIT 1), u.avatar) as trainer_photo,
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
            b["cancel_deadline"] = (start_dt - timedelta(hours=cancel_hours)).isoformat()
            b["is_ongoing"] = start_dt <= now < end_dt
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


@router.post("/packages/purchase", deprecated=True)
def purchase_class_pass(auth: dict = Depends(verify_bearer_token)):
    """Legacy endpoint (dihapus): dulu langsung membuat transaksi `paid` + class pass
    `active` tanpa pembayaran apa pun. Class pass wajib dibeli lewat checkout Shop
    (POST /api/member/transactions/checkout) agar pembayaran diverifikasi dulu."""
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail={
            "error_code": "ENDPOINT_REMOVED",
            "message": "Pembelian class pass dilakukan melalui menu Shop",
            "redirect": "/api/member/transactions/checkout",
        },
    )
