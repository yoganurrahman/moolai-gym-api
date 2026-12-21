"""
PT Service - shared Personal Training booking rules (member, CMS, trainer).

All functions expect a dict cursor inside an open transaction; the caller
commits / rolls back. Rules implemented here:
- package selection: active, remaining > 0, expire_date >= booking date (and today),
  earliest expiry first; trainer derived from the package
- session duration from pt_packages.session_duration
- standard overlap test `start < new_end AND end > new_start` for trainer & member
- concurrency: lock order member → package → trainer (FOR UPDATE) + conditional
  `used_sessions < total_sessions` update with rowcount check
- package status: `completed` only when remaining = 0 AND no `booked` bookings;
  re-activated (completed -> active) when a session is refunded and not expired
"""
from datetime import datetime, date, time, timedelta
from typing import Optional

from fastapi import HTTPException, status

from app.services.branch_closure import ensure_branch_open
from app.services.notify import fmt_when, notify, trainer_user_id

ACTIVE_BOOKING_STATUSES = ("booked", "attended")


def _bad_request(code: str, message: str, http_status: int = status.HTTP_400_BAD_REQUEST):
    return HTTPException(status_code=http_status, detail={"error_code": code, "message": message})


def to_time(value) -> Optional[time]:
    """Normalize TIME column values (pymysql returns timedelta)."""
    if value is None:
        return None
    if isinstance(value, time):
        return value
    if isinstance(value, timedelta):
        return (datetime.min + value).time()
    s = str(value)
    return datetime.strptime(s[:8], "%H:%M:%S").time() if s.count(":") == 2 else datetime.strptime(s[:5], "%H:%M").time()


def booking_start_dt(booking: dict) -> datetime:
    return datetime.combine(booking["booking_date"], to_time(booking["start_time"]))


def booking_end_dt(booking: dict) -> datetime:
    return datetime.combine(booking["booking_date"], to_time(booking["end_time"]))


def get_setting_int(cursor, key: str, default: int) -> int:
    cursor.execute("SELECT value FROM settings WHERE `key` = %s", (key,))
    row = cursor.fetchone()
    try:
        return int(row["value"]) if row and row.get("value") is not None else default
    except (TypeError, ValueError):
        return default


def refresh_package_status(cursor, member_pt_session_id: int) -> None:
    """Recompute completed/active for one member PT package.

    - active -> completed : remaining = 0 AND no `booked` bookings left
    - completed -> active : remaining > 0 OR still has `booked` bookings, and not expired
    - completed -> expired: remaining > 0, nothing booked, already past expire_date
    `expired` packages are never touched here (the nightly job owns that status).
    """
    cursor.execute(
        """
        UPDATE member_pt_sessions mps
        LEFT JOIN (
            SELECT member_pt_session_id, COUNT(*) AS booked_count
            FROM pt_bookings
            WHERE member_pt_session_id = %s AND status = 'booked'
            GROUP BY member_pt_session_id
        ) b ON b.member_pt_session_id = mps.id
        SET mps.status = CASE
                WHEN mps.status = 'active'
                     AND mps.used_sessions >= mps.total_sessions
                     AND COALESCE(b.booked_count, 0) = 0 THEN 'completed'
                WHEN mps.status = 'completed'
                     AND (mps.used_sessions < mps.total_sessions OR COALESCE(b.booked_count, 0) > 0)
                     AND mps.expire_date >= CURDATE() THEN 'active'
                WHEN mps.status = 'completed'
                     AND mps.used_sessions < mps.total_sessions
                     AND COALESCE(b.booked_count, 0) = 0
                     AND mps.expire_date < CURDATE() THEN 'expired'
                ELSE mps.status
            END,
            mps.updated_at = NOW()
        WHERE mps.id = %s
        """,
        (member_pt_session_id, member_pt_session_id),
    )


def find_overlap(cursor, *, booking_date: date, start: time, end: time,
                 trainer_id: Optional[int] = None, user_id: Optional[int] = None,
                 exclude_booking_id: Optional[int] = None) -> Optional[dict]:
    """Return an overlapping active PT booking for trainer OR member (all branches)."""
    where = ["booking_date = %s", "status IN ('booked', 'attended')", "start_time < %s", "end_time > %s"]
    params = [booking_date, end, start]
    if trainer_id is not None:
        where.append("trainer_id = %s")
        params.append(trainer_id)
    if user_id is not None:
        where.append("user_id = %s")
        params.append(user_id)
    if exclude_booking_id is not None:
        where.append("id <> %s")
        params.append(exclude_booking_id)
    cursor.execute(
        f"SELECT id, branch_id, start_time, end_time FROM pt_bookings WHERE {' AND '.join(where)} LIMIT 1",
        params,
    )
    return cursor.fetchone()


def compute_end_time(start: time, duration_minutes: int) -> time:
    start_dt = datetime.combine(date.today(), start)
    end_dt = start_dt + timedelta(minutes=duration_minutes or 60)
    if end_dt.date() != start_dt.date():
        raise _bad_request("INVALID_TIME", "Sesi PT tidak boleh melewati tengah malam")
    return end_dt.time()


def select_package_for_booking(cursor, *, user_id: int, booking_date: date,
                               requested_id: Optional[int], trainer_id: Optional[int]) -> dict:
    """Pick (and lock) the package to deduct from.

    Uses the requested package if it is still valid for this trainer/date; otherwise
    the valid package that expires first. Raises if a requested package belongs to
    another trainer (client tampering) or if nothing is valid.
    """
    requested = None
    if requested_id:
        cursor.execute(
            "SELECT id, trainer_id FROM member_pt_sessions WHERE id = %s AND user_id = %s",
            (requested_id, user_id),
        )
        requested = cursor.fetchone()
        if not requested:
            raise _bad_request("PT_SESSION_NOT_FOUND", "Paket PT tidak ditemukan", status.HTTP_404_NOT_FOUND)
        if trainer_id and requested["trainer_id"] and requested["trainer_id"] != trainer_id:
            raise _bad_request("TRAINER_MISMATCH", "Paket PT ini untuk trainer lain")
        if not trainer_id:
            trainer_id = requested["trainer_id"]

    if not trainer_id:
        raise _bad_request("TRAINER_REQUIRED", "Trainer wajib dipilih")

    cursor.execute(
        """
        SELECT mps.*, pp.name AS package_name, COALESCE(pp.session_duration, 60) AS session_duration
        FROM member_pt_sessions mps
        JOIN pt_packages pp ON mps.pt_package_id = pp.id
        WHERE mps.user_id = %s
          AND mps.status = 'active'
          AND mps.used_sessions < mps.total_sessions
          AND mps.expire_date >= %s
          AND mps.expire_date >= CURDATE()
          AND (mps.trainer_id = %s OR mps.trainer_id IS NULL)
        ORDER BY (mps.id = %s) DESC, mps.expire_date ASC, mps.id ASC
        LIMIT 1
        FOR UPDATE OF mps
        """,
        (user_id, booking_date, trainer_id, requested_id or 0),
    )
    pkg = cursor.fetchone()
    if not pkg:
        # Explain why: expired before that date vs no sessions at all
        cursor.execute(
            """
            SELECT MAX(expire_date) AS max_expire FROM member_pt_sessions
            WHERE user_id = %s AND status = 'active' AND used_sessions < total_sessions
              AND expire_date >= CURDATE() AND (trainer_id = %s OR trainer_id IS NULL)
            """,
            (user_id, trainer_id),
        )
        row = cursor.fetchone()
        if row and row.get("max_expire") and row["max_expire"] < booking_date:
            raise _bad_request(
                "PACKAGE_EXPIRES_BEFORE_DATE",
                f"Paket PT berlaku sampai {row['max_expire'].strftime('%d-%m-%Y')}. Pilih tanggal sebelum masa berlaku habis",
            )
        raise _bad_request("NO_PT_SESSION", "Tidak ada sesi PT aktif atau sesi habis")
    pkg["resolved_trainer_id"] = pkg["trainer_id"] or trainer_id
    return pkg


def create_pt_booking(cursor, *, user_id: int, branch_id: int, booking_date: date, start_time_str: str,
                      requested_package_id: Optional[int], trainer_id: Optional[int],
                      notes: Optional[str] = None, enforce_advance_days: bool = True,
                      subject: str = "Kamu") -> dict:
    """Create a PT booking + deduct one session atomically (caller commits).
    subject "Kamu" = dibooking member sendiri → trainer diberi tahu;
    selain itu (staff) → member & trainer diberi tahu."""
    start = datetime.strptime(start_time_str, "%H:%M").time()
    now = datetime.now()

    if booking_date < date.today() or datetime.combine(booking_date, start) <= now:
        raise _bad_request("PAST_DATE", "Tidak bisa booking untuk waktu yang sudah lewat")
    ensure_branch_open(cursor, branch_id, booking_date, "Booking PT")

    if enforce_advance_days:
        max_days = get_setting_int(cursor, "pt_booking_advance_days", 14)
        if booking_date > date.today() + timedelta(days=max_days):
            raise _bad_request("TOO_FAR_ADVANCE", f"Booking PT maksimal H-{max_days}")

    # Urutan lock (sama dengan check-in / kehadiran): member → paket → trainer.
    # Member dikunci pertama supaya tidak terbalik dengan jalur QR / wajah
    # (lock_user → booking → paket).
    cursor.execute("SELECT id, name FROM users WHERE id = %s FOR UPDATE", (user_id,))
    member = cursor.fetchone()
    if not member:
        raise _bad_request("USER_NOT_FOUND", "Member tidak ditemukan", status.HTTP_404_NOT_FOUND)

    # 1) lock the package row
    pkg = select_package_for_booking(
        cursor, user_id=user_id, booking_date=booking_date,
        requested_id=requested_package_id, trainer_id=trainer_id,
    )
    resolved_trainer_id = pkg["resolved_trainer_id"]

    # 2) lock trainer row (serializes slot checks for this trainer) and validate
    cursor.execute(
        """
        SELECT t.id, t.is_active, u.name FROM trainers t JOIN users u ON t.user_id = u.id
        WHERE t.id = %s FOR UPDATE OF t
        """,
        (resolved_trainer_id,),
    )
    trainer = cursor.fetchone()
    if not trainer or not trainer["is_active"]:
        raise _bad_request("TRAINER_NOT_FOUND", "Trainer tidak ditemukan atau tidak aktif", status.HTTP_404_NOT_FOUND)

    cursor.execute(
        "SELECT id FROM trainer_branches WHERE trainer_id = %s AND branch_id = %s",
        (resolved_trainer_id, branch_id),
    )
    if not cursor.fetchone():
        raise _bad_request("TRAINER_NOT_IN_BRANCH", "Trainer tidak tersedia di cabang ini")

    end = compute_end_time(start, int(pkg["session_duration"] or 60))

    if find_overlap(cursor, booking_date=booking_date, start=start, end=end, trainer_id=resolved_trainer_id):
        raise _bad_request("SLOT_TAKEN", "Trainer tidak tersedia pada waktu tersebut")

    if find_overlap(cursor, booking_date=booking_date, start=start, end=end, user_id=user_id):
        raise _bad_request("MEMBER_BUSY", f"{subject} sudah memiliki booking PT pada waktu tersebut")

    cursor.execute(
        """
        SELECT cb.id, ct.name as class_name
        FROM class_bookings cb
        JOIN class_schedules cs ON cb.schedule_id = cs.id
        JOIN class_types ct ON cs.class_type_id = ct.id
        WHERE cb.user_id = %s AND cb.class_date = %s AND cb.status != 'cancelled'
          AND cs.start_time < %s AND cs.end_time > %s
        LIMIT 1
        """,
        (user_id, booking_date, end, start),
    )
    class_overlap = cursor.fetchone()
    if class_overlap:
        raise _bad_request(
            "CLASS_TIME_CONFLICT",
            f"{subject} sudah memiliki kelas '{class_overlap['class_name']}' pada waktu tersebut",
        )

    # 4) conditional deduction
    cursor.execute(
        """
        UPDATE member_pt_sessions
        SET used_sessions = used_sessions + 1, updated_at = %s
        WHERE id = %s AND status = 'active' AND used_sessions < total_sessions
        """,
        (now, pkg["id"]),
    )
    if cursor.rowcount != 1:
        raise _bad_request("NO_PT_SESSION", "Sesi PT sudah habis", status.HTTP_409_CONFLICT)

    cursor.execute(
        """
        INSERT INTO pt_bookings
        (branch_id, member_pt_session_id, user_id, trainer_id, booking_date, start_time, end_time, status, notes, created_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, 'booked', %s, %s)
        """,
        (branch_id, pkg["id"], user_id, resolved_trainer_id, booking_date, start, end, notes, now),
    )
    booking_id = cursor.lastrowid

    when = fmt_when(booking_date, start)
    data = {"target": "pt_booking", "booking_id": booking_id}
    notify(
        cursor, trainer_user_id(cursor, resolved_trainer_id), ntype="info", branch_id=branch_id,
        title="Booking PT baru",
        message=f"{member['name']} booking sesi PT {when}.",
        data=data,
    )
    if subject != "Kamu":
        notify(
            cursor, user_id, ntype="success", branch_id=branch_id,
            title="Sesi PT dibookingkan",
            message=f"Sesi PT kamu dengan {trainer['name']} terjadwal {when}.",
            data=data,
        )

    return {
        "booking_id": booking_id,
        "member_pt_session_id": pkg["id"],
        "package_name": pkg.get("package_name"),
        "trainer_id": resolved_trainer_id,
        "trainer_name": trainer["name"],
        "member_name": member["name"],
        "booking_date": str(booking_date),
        "start_time": start.strftime("%H:%M"),
        "end_time": end.strftime("%H:%M"),
        "remaining_sessions": int(pkg["total_sessions"]) - int(pkg["used_sessions"]) - 1,
        "expire_date": str(pkg["expire_date"]),
    }


def cancel_pt_booking(cursor, booking_id: int, *, reason: Optional[str] = None, refund: bool = True,
                      cancelled_by: str = "staff") -> bool:
    """Cancel a `booked` booking (conditional) and refund its session. Returns False if not booked.
    cancelled_by: 'member' → trainer diberi tahu; 'staff' → member & trainer;
    'silent' → tanpa notifikasi (mis. bagian dari refund yang sudah memberi tahu)."""
    now = datetime.now()
    cursor.execute(
        """
        SELECT pb.id, pb.member_pt_session_id, pb.user_id, pb.trainer_id, pb.branch_id,
               pb.booking_date, pb.start_time, u.name AS member_name
        FROM pt_bookings pb LEFT JOIN users u ON u.id = pb.user_id
        WHERE pb.id = %s FOR UPDATE OF pb
        """,
        (booking_id,),
    )
    row = cursor.fetchone()
    if not row:
        return False
    cursor.execute(
        """
        UPDATE pt_bookings
        SET status = 'cancelled', cancelled_at = %s, cancellation_reason = %s, updated_at = %s
        WHERE id = %s AND status = 'booked'
        """,
        (now, reason, now, booking_id),
    )
    if cursor.rowcount != 1:
        return False
    if refund:
        # Paket yang sudah kedaluwarsa tidak menerima sesi kembali (tidak bisa dipakai lagi)
        cursor.execute(
            """
            UPDATE member_pt_sessions
            SET used_sessions = used_sessions - 1, updated_at = %s
            WHERE id = %s AND used_sessions > 0
              AND status <> 'expired' AND expire_date >= CURDATE()
            """,
            (now, row["member_pt_session_id"]),
        )
        refund = cursor.rowcount == 1
    refresh_package_status(cursor, row["member_pt_session_id"])

    if cancelled_by != "silent":
        when = fmt_when(row["booking_date"], row["start_time"])
        data = {"target": "pt_booking", "booking_id": booking_id}
        notify(
            cursor, trainer_user_id(cursor, row["trainer_id"]), ntype="warning",
            branch_id=row["branch_id"], title="Sesi PT dibatalkan",
            message=(f"Sesi PT {row['member_name'] or 'member'} {when} dibatalkan"
                     f"{': ' + reason if reason else ''}."),
            data=data,
        )
        if cancelled_by != "member":
            notify(
                cursor, row["user_id"], ntype="warning", branch_id=row["branch_id"],
                title="Sesi PT dibatalkan",
                message=(f"Sesi PT kamu {when} dibatalkan"
                         f"{': ' + reason if reason else ''}."
                         f"{' Sesi dikembalikan ke paket.' if refund else ''}"),
                data=data,
            )
    return True


def resolve_pt_booking(cursor, booking: dict, new_status: str, *, by_user_id: int,
                       notes: Optional[str] = None, trainer_id: Optional[int] = None) -> None:
    """Mark a `booked` booking attended / no_show (session already deducted at booking).
    trainer_id → update hanya bila booking masih milik trainer itu (atomik dengan reassign)."""
    if new_status not in ("attended", "no_show"):
        raise ValueError(new_status)
    if datetime.now() < booking_start_dt(booking):
        label = "hadir" if new_status == "attended" else "no-show"
        raise _bad_request("SESSION_NOT_STARTED", f"Tidak bisa menandai {label}, sesi PT belum dimulai")
    now = datetime.now()
    owner_sql, owner_params = ("AND trainer_id = %s", [trainer_id]) if trainer_id else ("", [])
    if new_status == "attended":
        cursor.execute(
            f"""
            UPDATE pt_bookings
            SET status = 'attended', attended_at = %s, completed_by = %s,
                notes = COALESCE(%s, notes), updated_at = %s
            WHERE id = %s AND status = 'booked' {owner_sql}
            """,
            [now, by_user_id, notes, now, booking["id"]] + owner_params,
        )
    else:
        cursor.execute(
            f"""
            UPDATE pt_bookings
            SET status = 'no_show', completed_by = %s, notes = COALESCE(%s, notes), updated_at = %s
            WHERE id = %s AND status = 'booked' {owner_sql}
            """,
            [by_user_id, notes, now, booking["id"]] + owner_params,
        )
    if cursor.rowcount != 1:
        raise _bad_request("BOOKING_NOT_FOUND", "Booking tidak ditemukan atau sudah diproses", status.HTTP_409_CONFLICT)
    refresh_package_status(cursor, booking["member_pt_session_id"])


def move_bookings_to_trainer(cursor, bookings: list, new_trainer_id: int) -> list:
    """Check & move future booked bookings to another trainer. Returns conflicts (nothing moved if any)."""
    conflicts = []
    for b in bookings:
        st, en = to_time(b["start_time"]), to_time(b["end_time"])
        clash = find_overlap(cursor, booking_date=b["booking_date"], start=st, end=en,
                             trainer_id=new_trainer_id, exclude_booking_id=b["id"])
        cursor.execute(
            "SELECT id FROM trainer_branches WHERE trainer_id = %s AND branch_id = %s",
            (new_trainer_id, b["branch_id"]),
        )
        in_branch = cursor.fetchone() is not None
        if clash or not in_branch:
            conflicts.append({
                "booking_id": b["id"],
                "booking_date": str(b["booking_date"]),
                "start_time": st.strftime("%H:%M"),
                "reason": "Trainer baru sudah ada jadwal" if clash else "Trainer baru tidak terdaftar di cabang booking",
            })
    if conflicts:
        return conflicts
    for b in bookings:
        cursor.execute(
            "UPDATE pt_bookings SET trainer_id = %s, updated_at = %s WHERE id = %s AND status = 'booked'",
            (new_trainer_id, datetime.now(), b["id"]),
        )
    if bookings:
        # Satu notifikasi per member + satu untuk trainer baru
        cursor.execute(
            "SELECT u.name FROM trainers t JOIN users u ON u.id = t.user_id WHERE t.id = %s",
            (new_trainer_id,),
        )
        new_name = (cursor.fetchone() or {}).get("name") or "trainer baru"
        by_member = {}
        for b in bookings:
            by_member.setdefault(b.get("user_id"), []).append(b)
        for uid, items in by_member.items():
            notify(
                cursor, uid, ntype="info", branch_id=items[0].get("branch_id"),
                title="Trainer PT diganti",
                message=(f"{len(items)} sesi PT kamu mulai {fmt_when(items[0]['booking_date'], items[0]['start_time'])} "
                         f"sekarang bersama {new_name}."),
                data={"target": "pt_booking", "booking_id": items[0]["id"]},
            )
        notify(
            cursor, trainer_user_id(cursor, new_trainer_id), ntype="info",
            branch_id=bookings[0].get("branch_id"), title="Sesi PT dialihkan ke kamu",
            message=f"{len(bookings)} sesi PT dari {len(by_member)} member dialihkan ke jadwalmu.",
            data={"target": "pt_booking", "booking_id": bookings[0]["id"]},
        )
    return []
