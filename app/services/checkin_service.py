"""
Check-in Service - aturan bersama untuk check-in gym & kehadiran kelas/PT.

Dipakai oleh:
- app/routers/member/checkins.py  (generate QR, status)
- app/routers/cms/checkins.py     (scan QR oleh staff)
- app/routers/trainer/dashboard.py (scan QR oleh trainer, tandai hadir/no-show manual)

Definisi penting:
- "Sedang di gym" (currently in) = baris member_checkins dengan checkin_type = 'gym'
  dan checkout_time IS NULL. Baris 'class_only' / 'pt' adalah catatan kehadiran dan
  selalu disimpan dalam keadaan sudah tertutup (checkout_time = checkin_time).
- Membership valid hari ini = status 'active', start_date <= hari ini <= end_date
  (end_date NULL = tanpa batas), dan sisa visit > 0 untuk paket visit.
"""
from datetime import datetime, date, timedelta, time
from typing import Optional

from fastapi import HTTPException, status

# SQL fragment: satu-satunya definisi "sedang di gym"
OPEN_GYM_CHECKIN_SQL = "checkin_type = 'gym' AND checkout_time IS NULL"


def _error(code: int, error_code: str, message: str) -> HTTPException:
    return HTTPException(status_code=code, detail={"error_code": error_code, "message": message})


def get_setting_int(cursor, key: str, default: int) -> int:
    cursor.execute("SELECT `value` FROM settings WHERE `key` = %s", (key,))
    row = cursor.fetchone()
    try:
        return int(row["value"]) if row and row["value"] is not None else default
    except (TypeError, ValueError):
        return default


def to_time(value) -> time:
    """MySQL TIME bisa datang sebagai timedelta (pymysql) atau time/string."""
    if isinstance(value, time):
        return value
    if isinstance(value, timedelta):
        total = int(value.total_seconds())
        return time(total // 3600 % 24, (total % 3600) // 60, total % 60)
    parts = str(value).split(":")
    return time(int(parts[0]), int(parts[1]), int(parts[2]) if len(parts) > 2 else 0)


def session_start(session_date: date, start_time) -> datetime:
    return datetime.combine(session_date, to_time(start_time))


def check_attendance_window(session_date: date, start_time, before_minutes: int, label: str,
                            now: Optional[datetime] = None) -> None:
    """
    Kehadiran boleh dicatat mulai (jam mulai - before_minutes). 0 = sepanjang hari sesi.
    Setelah jam mulai selalu boleh (terlambat tetap dicatat).
    """
    now = now or datetime.now()
    if session_date > now.date():
        raise _error(status.HTTP_400_BAD_REQUEST, "TOO_EARLY",
                     f"Kehadiran belum bisa dicatat, {label} belum berlangsung")
    if before_minutes > 0 and session_date == now.date():
        start_dt = session_start(session_date, start_time)
        if now < start_dt - timedelta(minutes=before_minutes):
            raise _error(
                status.HTTP_400_BAD_REQUEST, "TOO_EARLY",
                f"Kehadiran bisa dicatat mulai {before_minutes} menit sebelum {label} "
                f"({start_dt.strftime('%H:%M')})",
            )


# ============== Gym check-in ==============

def lock_user(cursor, user_id: int) -> None:
    """Serialisasi check-in per user (mencegah 2 check-in gym terbuka bersamaan)."""
    cursor.execute("SELECT id FROM users WHERE id = %s FOR UPDATE", (user_id,))


def get_open_gym_checkin(cursor, user_id: int):
    cursor.execute(
        f"""
        SELECT id, checkin_type, checkin_time, branch_id
        FROM member_checkins
        WHERE user_id = %s AND {OPEN_GYM_CHECKIN_SQL}
        ORDER BY checkin_time DESC LIMIT 1
        """,
        (user_id,),
    )
    return cursor.fetchone()


def find_valid_membership(cursor, user_id: int, for_update: bool = False, subject: str = "Anda"):
    """
    Cari membership yang berlaku HARI INI (bukan sekadar yang terbaru). Bila ada beberapa,
    pakai yang paling cepat berakhir. Raise 400 dengan pesan yang jelas bila tidak ada.
    """
    today = date.today()
    cursor.execute(
        f"""
        SELECT mm.*, mp.name as package_name, mp.package_type
        FROM member_memberships mm
        JOIN membership_packages mp ON mm.package_id = mp.id
        WHERE mm.user_id = %s AND mm.status = 'active'
          AND (mm.start_date IS NULL OR mm.start_date <= %s)
          AND (mm.end_date IS NULL OR mm.end_date >= %s)
          AND (mp.package_type <> 'visit' OR COALESCE(mm.visit_remaining, 0) > 0)
        ORDER BY (mm.end_date IS NULL) ASC, mm.end_date ASC, mm.id ASC
        LIMIT 1
        {"FOR UPDATE" if for_update else ""}
        """,
        (user_id, today, today),
    )
    membership = cursor.fetchone()
    if membership:
        return membership

    # Tidak ada yang valid hari ini → beri alasan yang paling relevan
    cursor.execute(
        """
        SELECT mm.start_date, mm.end_date, mm.visit_remaining, mp.package_type
        FROM member_memberships mm
        JOIN membership_packages mp ON mm.package_id = mp.id
        WHERE mm.user_id = %s AND mm.status = 'active'
        ORDER BY mm.start_date ASC
        """,
        (user_id,),
    )
    rows = cursor.fetchall()
    future = [r for r in rows if r["start_date"] and r["start_date"] > today]
    if future:
        raise _error(status.HTTP_400_BAD_REQUEST, "MEMBERSHIP_NOT_STARTED",
                     f"Membership {subject} baru berlaku mulai {future[0]['start_date'].strftime('%d-%m-%Y')}")
    if any(r["package_type"] == "visit" and (r["end_date"] is None or r["end_date"] >= today) for r in rows):
        raise _error(status.HTTP_400_BAD_REQUEST, "NO_VISITS_LEFT", f"Sisa visit {subject} sudah habis")
    if rows:
        raise _error(status.HTTP_400_BAD_REQUEST, "MEMBERSHIP_EXPIRED", f"Membership {subject} sudah expired")
    raise _error(status.HTTP_400_BAD_REQUEST, "NO_ACTIVE_MEMBERSHIP",
                 f"{subject[:1].upper()}{subject[1:]} tidak memiliki membership aktif")


def check_cooldown(cursor, user_id: int, subject: str = "Anda") -> None:
    """Setting checkin_cooldown_minutes = jeda minimal antar check-in gym."""
    cooldown = get_setting_int(cursor, "checkin_cooldown_minutes", 0)
    if cooldown <= 0:
        return
    cursor.execute(
        "SELECT checkin_time FROM member_checkins WHERE user_id = %s AND checkin_type = 'gym' "
        "ORDER BY checkin_time DESC LIMIT 1",
        (user_id,),
    )
    last = cursor.fetchone()
    if not last:
        return
    next_allowed = last["checkin_time"] + timedelta(minutes=cooldown)
    now = datetime.now()
    if now < next_allowed:
        remaining = max(1, int((next_allowed - now).total_seconds() // 60) + 1)
        raise _error(status.HTTP_400_BAD_REQUEST, "CHECKIN_COOLDOWN",
                     f"{subject[:1].upper()}{subject[1:]} baru saja check-in. Coba lagi dalam {remaining} menit.")


def perform_gym_checkin(cursor, user_id: int, branch_id: int, checked_in_by: Optional[int],
                        method: str = "qr_code", subject: str = "member") -> dict:
    """
    Check-in gym di dalam transaksi pemanggil. Pemanggil wajib sudah memanggil lock_user()
    dan memastikan tidak ada check-in gym terbuka. Commit dilakukan pemanggil.
    """
    check_cooldown(cursor, user_id, subject)
    membership = find_valid_membership(cursor, user_id, for_update=True, subject=subject)
    now = datetime.now()
    visit_remaining = None
    if membership["package_type"] == "visit":
        cursor.execute(
            "UPDATE member_memberships SET visit_remaining = visit_remaining - 1, updated_at = %s "
            "WHERE id = %s AND visit_remaining > 0",
            (now, membership["id"]),
        )
        if cursor.rowcount != 1:
            raise _error(status.HTTP_409_CONFLICT, "NO_VISITS_LEFT", "Sisa visit sudah habis")
        visit_remaining = membership["visit_remaining"] - 1

    cursor.execute(
        """
        INSERT INTO member_checkins
        (branch_id, user_id, checkin_type, membership_id, class_pass_id,
         checkin_time, checkin_method, checked_in_by, created_at)
        VALUES (%s, %s, 'gym', %s, NULL, %s, %s, %s, %s)
        """,
        (branch_id, user_id, membership["id"], now, method, checked_in_by, now),
    )
    return {
        "checkin_id": cursor.lastrowid,
        "checkin_time": now,
        "membership": membership,
        "visit_remaining": visit_remaining,
    }


def perform_gym_checkout(cursor, open_checkin: dict, note: Optional[str] = None) -> datetime:
    checkout_time = datetime.now()
    cursor.execute(
        "UPDATE member_checkins SET checkout_time = %s, notes = COALESCE(%s, notes) "
        "WHERE id = %s AND checkout_time IS NULL",
        (checkout_time, note, open_checkin["id"]),
    )
    if cursor.rowcount != 1:
        raise _error(status.HTTP_409_CONFLICT, "ALREADY_CHECKED_OUT", "Member sudah checkout")
    return checkout_time


# ============== Kehadiran kelas / PT ==============

def _validate_common(booking: dict, session_date: date, start_time, *, label: str, before_key: str,
                     cursor, scanner_branch_id: Optional[int], require_today: bool,
                     check_window: bool = True) -> None:
    if booking["status"] != "booked":
        if booking["status"] == "attended":
            raise _error(status.HTTP_400_BAD_REQUEST, "ALREADY_ATTENDED",
                         f"Kehadiran {label} ini sudah tercatat")
        raise _error(status.HTTP_400_BAD_REQUEST, "BOOKING_NOT_ACTIVE",
                     f"Booking {label} sudah dibatalkan atau sudah diproses")
    if require_today and session_date != date.today():
        raise _error(status.HTTP_400_BAD_REQUEST, "NOT_TODAY",
                     f"Kehadiran hanya bisa dicatat pada hari {label}")
    if check_window:
        check_attendance_window(session_date, start_time, get_setting_int(cursor, before_key, 0), label)
    if scanner_branch_id and booking["effective_branch_id"] and booking["effective_branch_id"] != scanner_branch_id:
        raise _error(status.HTTP_400_BAD_REQUEST, "WRONG_BRANCH",
                     f"Booking ini untuk cabang {booking.get('branch_name') or '-'}, bukan cabang ini")


def get_class_booking(cursor, booking_id: int, user_id: Optional[int] = None, for_update: bool = False):
    sql = """
        SELECT cb.*, cs.start_time, cs.end_time, cs.trainer_id,
               COALESCE(cb.branch_id, cs.branch_id) as effective_branch_id,
               ct.name as class_name, b.name as branch_name
        FROM class_bookings cb
        JOIN class_schedules cs ON cb.schedule_id = cs.id
        JOIN class_types ct ON cs.class_type_id = ct.id
        LEFT JOIN branches b ON b.id = COALESCE(cb.branch_id, cs.branch_id)
        WHERE cb.id = %s
    """
    params = [booking_id]
    if user_id is not None:
        sql += " AND cb.user_id = %s"
        params.append(user_id)
    if for_update:
        sql += " FOR UPDATE"
    cursor.execute(sql, params)
    return cursor.fetchone()


def get_pt_booking(cursor, booking_id: int, user_id: Optional[int] = None, for_update: bool = False):
    sql = """
        SELECT pb.*, tu.name as trainer_name, mu.name as member_name, b.name as branch_name,
               pb.branch_id as effective_branch_id
        FROM pt_bookings pb
        JOIN trainers t ON pb.trainer_id = t.id
        JOIN users tu ON t.user_id = tu.id
        JOIN users mu ON pb.user_id = mu.id
        LEFT JOIN branches b ON b.id = pb.branch_id
        WHERE pb.id = %s
    """
    params = [booking_id]
    if user_id is not None:
        sql += " AND pb.user_id = %s"
        params.append(user_id)
    if for_update:
        sql += " FOR UPDATE"
    cursor.execute(sql, params)
    return cursor.fetchone()


def validate_class_attendance(cursor, booking_id: int, user_id: int, *, scanner_branch_id: Optional[int] = None,
                              trainer_id: Optional[int] = None, for_update: bool = False) -> dict:
    booking = get_class_booking(cursor, booking_id, user_id, for_update)
    if not booking:
        raise _error(status.HTTP_400_BAD_REQUEST, "BOOKING_NOT_FOUND", "Booking kelas tidak ditemukan")
    if trainer_id is not None and booking["trainer_id"] != trainer_id:
        raise _error(status.HTTP_403_FORBIDDEN, "NOT_YOUR_CLASS", "Booking ini bukan untuk kelas Anda")
    _validate_common(booking, booking["class_date"], booking["start_time"], label="kelas",
                     before_key="class_checkin_before_minutes", cursor=cursor,
                     scanner_branch_id=scanner_branch_id, require_today=True)
    return booking


def validate_pt_attendance(cursor, booking_id: int, user_id: int, *, scanner_branch_id: Optional[int] = None,
                           trainer_id: Optional[int] = None, for_update: bool = False) -> dict:
    booking = get_pt_booking(cursor, booking_id, user_id, for_update)
    if not booking:
        raise _error(status.HTTP_400_BAD_REQUEST, "BOOKING_NOT_FOUND", "Booking PT tidak ditemukan")
    if trainer_id is not None and booking["trainer_id"] != trainer_id:
        raise _error(status.HTTP_403_FORBIDDEN, "NOT_YOUR_BOOKING", "Booking PT ini bukan milik Anda")
    _validate_common(booking, booking["booking_date"], booking["start_time"], label="sesi PT",
                     before_key="pt_checkin_before_minutes", cursor=cursor,
                     scanner_branch_id=scanner_branch_id, require_today=True)
    return booking


def mark_class_booking_attended(cursor, booking_id: int, actor_user_id: int) -> None:
    now = datetime.now()
    cursor.execute(
        "UPDATE class_bookings SET status = 'attended', attended_at = %s, completed_by = %s, updated_at = %s "
        "WHERE id = %s AND status = 'booked'",
        (now, actor_user_id, now, booking_id),
    )
    if cursor.rowcount != 1:
        raise _error(status.HTTP_409_CONFLICT, "BOOKING_ALREADY_PROCESSED", "Booking sudah diproses")


def maybe_complete_pt_package(cursor, member_pt_session_id: Optional[int]) -> None:
    """Paket PT 'completed' hanya bila sisa sesi = 0 DAN tidak ada booking 'booked' tersisa.

    Didelegasikan ke pt_service supaya aturan status paket PT ada di satu tempat.
    """
    if not member_pt_session_id:
        return
    from app.services.pt_service import refresh_package_status

    refresh_package_status(cursor, member_pt_session_id)


def mark_pt_booking_status(cursor, booking: dict, new_status: str, actor_user_id: int) -> None:
    """new_status: 'attended' | 'no_show'. No-show = sesi tetap terpakai (tidak di-refund)."""
    now = datetime.now()
    if new_status == "attended":
        cursor.execute(
            "UPDATE pt_bookings SET status = 'attended', attended_at = %s, completed_by = %s, updated_at = %s "
            "WHERE id = %s AND status = 'booked'",
            (now, actor_user_id, now, booking["id"]),
        )
    else:
        cursor.execute(
            "UPDATE pt_bookings SET status = 'no_show', completed_by = %s, updated_at = %s "
            "WHERE id = %s AND status = 'booked'",
            (actor_user_id, now, booking["id"]),
        )
    if cursor.rowcount != 1:
        raise _error(status.HTTP_409_CONFLICT, "BOOKING_ALREADY_PROCESSED", "Booking sudah diproses")
    maybe_complete_pt_package(cursor, booking.get("member_pt_session_id"))


def record_attendance_checkin(cursor, *, user_id: int, branch_id: int, checkin_type: str,
                              membership_id: Optional[int], class_pass_id: Optional[int],
                              checked_in_by: Optional[int], note: str) -> int:
    """
    Simpan catatan kehadiran kelas/PT ke member_checkins dalam keadaan SUDAH TERTUTUP
    (checkout_time = checkin_time) supaya tidak dihitung "sedang di gym" dan tidak
    memblokir check-in gym berikutnya.
    """
    now = datetime.now()
    cursor.execute(
        """
        INSERT INTO member_checkins
        (branch_id, user_id, checkin_type, membership_id, class_pass_id,
         checkin_time, checkout_time, checkin_method, checked_in_by, notes, created_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, 'qr_code', %s, %s, %s)
        """,
        (branch_id, user_id, checkin_type, membership_id, class_pass_id, now, now, checked_in_by, note, now),
    )
    return cursor.lastrowid


def process_qr_attendance(cursor, token_row: dict, *, actor_user_id: int, scanner_branch_id: Optional[int],
                          trainer_id: Optional[int] = None) -> dict:
    """
    Proses token QR kelas/PT → catat kehadiran (TIDAK pernah checkout gym).
    Pemanggil yang commit. Return data respons.
    """
    checkin_type = token_row["checkin_type"]
    booking_id = token_row["booking_id"]
    member_user_id = token_row["user_id"]
    if not booking_id:
        raise _error(status.HTTP_400_BAD_REQUEST, "NO_BOOKING", "QR token tidak memiliki booking_id")

    data = {
        "checkin_type": checkin_type,
        "booking_id": booking_id,
        "member_name": token_row.get("member_name"),
        "member_email": token_row.get("member_email"),
    }

    if checkin_type == "class_only":
        booking = validate_class_attendance(cursor, booking_id, member_user_id, scanner_branch_id=scanner_branch_id,
                                            trainer_id=trainer_id, for_update=True)
        mark_class_booking_attended(cursor, booking_id, actor_user_id)
        data["class_name"] = booking["class_name"]
        membership_id, class_pass_id = booking.get("membership_id"), booking.get("class_pass_id")
        note = f"Kehadiran kelas {booking['class_name']} (booking #{booking_id})"
    else:
        booking = validate_pt_attendance(cursor, booking_id, member_user_id, scanner_branch_id=scanner_branch_id,
                                         trainer_id=trainer_id, for_update=True)
        mark_pt_booking_status(cursor, booking, "attended", actor_user_id)
        data["trainer_name"] = booking["trainer_name"]
        membership_id, class_pass_id = None, None
        note = f"Kehadiran PT dengan {booking['trainer_name']} (booking #{booking_id})"

    branch_id = booking["effective_branch_id"] or scanner_branch_id
    data["checkin_id"] = record_attendance_checkin(
        cursor, user_id=member_user_id, branch_id=branch_id, checkin_type=checkin_type,
        membership_id=membership_id, class_pass_id=class_pass_id,
        checked_in_by=actor_user_id, note=note,
    )
    data["gym_checked_in"] = get_open_gym_checkin(cursor, member_user_id) is not None
    data["action"] = "attendance"
    return data


def get_trainer_branch_ids(cursor, trainer_id: int) -> list:
    cursor.execute("SELECT branch_id FROM trainer_branches WHERE trainer_id = %s", (trainer_id,))
    return [r["branch_id"] for r in cursor.fetchall()]
