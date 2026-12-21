"""
Check-in Service - aturan bersama untuk check-in gym & kehadiran kelas/PT.

Dipakai oleh:
- app/routers/member/checkins.py  (generate QR, status)
- app/routers/cms/checkins.py     (scan QR oleh staff)
- app/routers/trainer/dashboard.py (scan QR oleh trainer, tandai hadir/no-show manual)
- app/services/face_checkin_service.py (scan wajah kiosk / CCTV)

Definisi penting:
- "Sedang di gym" (currently in) = baris member_checkins dengan checkin_type = 'gym'
  dan checkout_time IS NULL. Baris 'class_only' / 'pt' adalah catatan kehadiran dan
  selalu disimpan dalam keadaan sudah tertutup (checkout_time = checkin_time).
- Membership valid hari ini = status 'active', start_date <= hari ini <= end_date
  (end_date NULL = tanpa batas), dan sisa visit > 0 untuk paket visit — ATAU kunjungan
  hari ini sudah terhitung (masuk lagi di hari yang sama tidak butuh sisa visit).
- Kuota visit per hari: hanya check-in gym PERTAMA di hari kalender itu (cabang mana pun)
  yang memotong visit_remaining. Ditandai member_checkins.visit_deducted = 1.
- Jendela kedatangan kelas/PT = jendela batal (jam mulai - class_cancel_hours / pt_cancel_hours
  sampai jam selesai). Member yang terdeteksi di pintu masuk dalam jendela ini dianggap
  "datang untuk kelas/PT": booking diberi arrived_at, check-in gym (bila punya membership)
  TIDAK memotong visit, dan kehadiran dicatat otomatis oleh scheduler saat jendela
  kehadiran (jam mulai - *_checkin_before_minutes) terbuka.
"""
from datetime import datetime, date, timedelta, time
from typing import Optional

from fastapi import HTTPException, status

from app.services.branch_closure import ensure_branch_open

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


# Check-in gym hari ini yang memotong visit (NULL = data lama, dulu selalu dipotong).
# Parameter: (awal hari, awal hari berikutnya)
VISIT_COUNTED_SQL = (
    "{alias}.checkin_type = 'gym' AND {alias}.checkin_time >= %s AND {alias}.checkin_time < %s "
    "AND COALESCE({alias}.visit_deducted, 1) = 1"
)


def visit_counted_today(cursor, user_id: int, membership_id: int, today: Optional[date] = None) -> bool:
    """Sudah ada check-in gym hari ini (cabang mana pun) yang memotong visit membership ini?"""
    today = today or date.today()
    cursor.execute(
        f"""
        SELECT 1 FROM member_checkins mc
        WHERE mc.user_id = %s AND mc.membership_id = %s AND {VISIT_COUNTED_SQL.format(alias='mc')}
        LIMIT 1
        """,
        (user_id, membership_id, today, today + timedelta(days=1)),
    )
    return cursor.fetchone() is not None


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
          AND (mp.package_type <> 'visit' OR COALESCE(mm.visit_remaining, 0) > 0
               OR EXISTS (
                   SELECT 1 FROM member_checkins vc
                   WHERE vc.membership_id = mm.id AND vc.user_id = mm.user_id
                     AND {VISIT_COUNTED_SQL.format(alias='vc')}
               ))
        ORDER BY (mm.end_date IS NULL) ASC, mm.end_date ASC, mm.id ASC
        LIMIT 1
        {"FOR UPDATE OF mm" if for_update else ""}
        """,
        (user_id, today, today, today, today + timedelta(days=1)),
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
                        method: str = "qr_code", subject: str = "member",
                        exempt_visit: bool = False, exempt_reason: Optional[str] = None) -> dict:
    """
    Check-in gym di dalam transaksi pemanggil. Pemanggil wajib sudah memanggil lock_user()
    dan memastikan tidak ada check-in gym terbuka. Commit dilakukan pemanggil.

    Paket visit: hanya check-in gym pertama hari ini yang memotong visit. exempt_visit=True
    (mis. exempt_reason='class_arrival' — datang untuk kelas/PT) → tidak memotong visit.

    Return: checkin_id, checkin_time, membership, visit_remaining (None = bukan paket visit),
    visit_deducted (bool), visit_note (teks untuk ditampilkan / None).
    """
    ensure_branch_open(cursor, branch_id, date.today(), "Check-in", lock=False)
    check_cooldown(cursor, user_id, subject)
    membership = find_valid_membership(cursor, user_id, for_update=True, subject=subject)
    now = datetime.now()
    visit_remaining = None
    visit_deducted = False
    visit_note = None
    if membership["package_type"] == "visit":
        visit_remaining = int(membership["visit_remaining"] or 0)
        if exempt_visit:
            visit_note = f"Datang untuk kelas/PT, visit tidak dipotong — sisa {visit_remaining} visit"
        elif visit_counted_today(cursor, user_id, membership["id"], now.date()):
            visit_note = f"Kunjungan hari ini sudah terhitung — sisa {visit_remaining} visit"
        else:
            cursor.execute(
                "UPDATE member_memberships SET visit_remaining = visit_remaining - 1, updated_at = %s "
                "WHERE id = %s AND visit_remaining > 0",
                (now, membership["id"]),
            )
            if cursor.rowcount != 1:
                raise _error(status.HTTP_409_CONFLICT, "NO_VISITS_LEFT", "Sisa visit sudah habis")
            visit_remaining -= 1
            visit_deducted = True
            visit_note = f"sisa {visit_remaining} visit"

    note = "Datang untuk kelas/PT (visit tidak dipotong)" if exempt_visit and exempt_reason == "class_arrival" else None
    cursor.execute(
        """
        INSERT INTO member_checkins
        (branch_id, user_id, checkin_type, membership_id, visit_deducted, class_pass_id,
         checkin_time, checkin_method, checked_in_by, notes, created_at)
        VALUES (%s, %s, 'gym', %s, %s, NULL, %s, %s, %s, %s, %s)
        """,
        (branch_id, user_id, membership["id"], 1 if visit_deducted else 0, now, method,
         checked_in_by, note, now),
    )
    return {
        "checkin_id": cursor.lastrowid,
        "checkin_time": now,
        "membership": membership,
        "visit_remaining": visit_remaining,
        "visit_deducted": visit_deducted,
        "visit_exempt_reason": exempt_reason if exempt_visit else None,
        "visit_note": visit_note,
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
        # Hanya baris booking (jadwal / cabang tidak ikut terkunci)
        sql += " FOR UPDATE OF cb"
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
        # Hanya baris booking (trainer / user / cabang tidak ikut terkunci)
        sql += " FOR UPDATE OF pb"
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
                              checked_in_by: Optional[int], note: str, method: str = "qr_code") -> int:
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
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (branch_id, user_id, checkin_type, membership_id, class_pass_id, now, now, method, checked_in_by, note, now),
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


# ============== Booking hari ini: jendela kehadiran & jendela kedatangan ==============

def attendance_window_open(start_dt: datetime, end_dt: datetime, before_minutes: int, now: datetime,
                           all_day_when_zero: bool = True) -> bool:
    """
    Jendela kehadiran: (jam mulai - before_minutes) s/d jam selesai.
    before_minutes 0 = sepanjang hari sesi (aturan manual); all_day_when_zero=False → mulai jam mulai
    (dipakai auto-attend supaya member yang ada di gym pagi tidak otomatis hadir kelas malam).
    """
    if now > end_dt or now.date() != start_dt.date():
        return False
    if before_minutes <= 0:
        return all_day_when_zero or now >= start_dt
    return now >= start_dt - timedelta(minutes=before_minutes)


def arrival_window_open(start_dt: datetime, end_dt: datetime, arrival_hours: int, now: datetime) -> bool:
    """Jendela kedatangan = jendela batal: (jam mulai - *_cancel_hours) s/d jam selesai."""
    return start_dt - timedelta(hours=max(arrival_hours, 0)) <= now <= end_dt


def get_window_settings(cursor) -> dict:
    return {
        "class": {"before": get_setting_int(cursor, "class_checkin_before_minutes", 0),
                  "arrival_hours": get_setting_int(cursor, "class_cancel_hours", 0)},
        "pt": {"before": get_setting_int(cursor, "pt_checkin_before_minutes", 0),
               "arrival_hours": get_setting_int(cursor, "pt_cancel_hours", 0)},
    }


def find_today_bookings(cursor, user_id: int, branch_id: int, *, include_pt: bool = True,
                        statuses=("booked",), now: Optional[datetime] = None) -> list:
    """
    Booking kelas (+PT) member hari ini di cabang ini, urut jam mulai. Tiap item:
    kind ('class'|'pt'), id, status, start_dt, end_dt, room, label ("Yoga 17:00" /
    "PT dengan Maya 10:00"), arrived_at, attendance_open, arrival_open.
    """
    now = now or datetime.now()
    today = now.date()
    win = get_window_settings(cursor)
    placeholders = ", ".join(["%s"] * len(statuses))
    cursor.execute(
        f"""
        SELECT cb.id, cb.status, cb.arrived_at, cs.start_time, cs.end_time, cs.room,
               COALESCE(cs.name, ct.name) AS class_name
        FROM class_bookings cb
        JOIN class_schedules cs ON cb.schedule_id = cs.id
        JOIN class_types ct ON cs.class_type_id = ct.id
        WHERE cb.user_id = %s AND cb.class_date = %s AND cb.status IN ({placeholders})
          AND COALESCE(cb.branch_id, cs.branch_id) = %s
        """,
        (user_id, today, *statuses, branch_id),
    )
    items = []
    for r in cursor.fetchall():
        start_dt, end_dt = session_start(today, r["start_time"]), session_start(today, r["end_time"])
        items.append({
            "kind": "class", "id": r["id"], "status": r["status"], "start_dt": start_dt, "end_dt": end_dt,
            "room": r["room"], "name": r["class_name"],
            "label": f"{r['class_name']} {start_dt.strftime('%H:%M')}", "arrived_at": r["arrived_at"],
            "attendance_open": attendance_window_open(start_dt, end_dt, win["class"]["before"], now),
            "arrival_open": arrival_window_open(start_dt, end_dt, win["class"]["arrival_hours"], now),
        })
    if include_pt:
        cursor.execute(
            f"""
            SELECT pb.id, pb.status, pb.arrived_at, pb.start_time, pb.end_time, tu.name AS trainer_name
            FROM pt_bookings pb
            JOIN trainers t ON pb.trainer_id = t.id
            JOIN users tu ON t.user_id = tu.id
            WHERE pb.user_id = %s AND pb.booking_date = %s AND pb.status IN ({placeholders})
              AND pb.branch_id = %s
            """,
            (user_id, today, *statuses, branch_id),
        )
        for r in cursor.fetchall():
            start_dt, end_dt = session_start(today, r["start_time"]), session_start(today, r["end_time"])
            items.append({
                "kind": "pt", "id": r["id"], "status": r["status"], "start_dt": start_dt, "end_dt": end_dt,
                "room": None, "name": f"PT dengan {r['trainer_name']}",
                "label": f"PT dengan {r['trainer_name']} {start_dt.strftime('%H:%M')}",
                "arrived_at": r["arrived_at"],
                "attendance_open": attendance_window_open(start_dt, end_dt, win["pt"]["before"], now),
                "arrival_open": arrival_window_open(start_dt, end_dt, win["pt"]["arrival_hours"], now),
            })
    items.sort(key=lambda it: (it["start_dt"], it["kind"]))
    return items


def attend_booking(cursor, kind: str, booking_id: int, user_id: int, *, scanner_branch_id: Optional[int],
                   actor_user_id: Optional[int], method: str, via: Optional[str] = None) -> dict:
    """
    Validasi + tandai hadir booking kelas/PT + catat baris member_checkins (class_only/pt,
    sudah tertutup). Satu-satunya jalur kehadiran untuk wajah, QR gym, dan auto-attend.
    Raise HTTPException (sebelum ada perubahan) bila tidak valid. Return booking (+checkin_id).
    """
    if kind == "class":
        booking = validate_class_attendance(cursor, booking_id, user_id, scanner_branch_id=scanner_branch_id,
                                            for_update=True)
        mark_class_booking_attended(cursor, booking_id, actor_user_id)
        checkin_type = "class_only"
        membership_id, class_pass_id = booking.get("membership_id"), booking.get("class_pass_id")
        note = f"Kehadiran kelas {booking['class_name']} (booking #{booking_id})"
    else:
        booking = validate_pt_attendance(cursor, booking_id, user_id, scanner_branch_id=scanner_branch_id,
                                         for_update=True)
        mark_pt_booking_status(cursor, booking, "attended", actor_user_id)
        checkin_type = "pt"
        membership_id, class_pass_id = None, None
        note = f"Kehadiran PT dengan {booking['trainer_name']} (booking #{booking_id})"
    if via:
        note += f" via {via}"
    booking["checkin_id"] = record_attendance_checkin(
        cursor, user_id=user_id, branch_id=booking["effective_branch_id"] or scanner_branch_id,
        checkin_type=checkin_type, membership_id=membership_id, class_pass_id=class_pass_id,
        checked_in_by=actor_user_id, note=note, method=method,
    )
    return booking


def attend_open_booking(cursor, user_id: int, branch_id: int, *, actor_user_id: Optional[int], method: str,
                        via: Optional[str] = None, include_pt: bool = True,
                        room: Optional[str] = None) -> Optional[dict]:
    """Tandai hadir booking pertama yang jendela kehadirannya terbuka. Return item / None."""
    for it in find_today_bookings(cursor, user_id, branch_id, include_pt=include_pt):
        if room is not None and (it["room"] or "").strip().lower() != room.strip().lower():
            continue
        if not it["attendance_open"]:
            continue
        try:
            booking = attend_booking(cursor, it["kind"], it["id"], user_id, scanner_branch_id=branch_id,
                                     actor_user_id=actor_user_id, method=method, via=via)
        except HTTPException:
            continue
        it["checkin_id"] = booking["checkin_id"]
        it["trainer_name"] = booking.get("trainer_name")
        return it
    return None


def record_class_arrival(cursor, user_id: int, branch_id: int, now: Optional[datetime] = None) -> Optional[dict]:
    """
    Member terdeteksi di pintu masuk: booking 'booked' paling awal yang berada di jendela
    kedatangan tetapi jendela kehadirannya BELUM terbuka → set arrived_at (sekali saja).
    Return item / None.
    """
    now = now or datetime.now()
    for it in find_today_bookings(cursor, user_id, branch_id, now=now):
        if it["arrival_open"] and not it["attendance_open"]:
            table = "class_bookings" if it["kind"] == "class" else "pt_bookings"
            cursor.execute(
                f"UPDATE {table} SET arrived_at = COALESCE(arrived_at, %s) WHERE id = %s AND status = 'booked'",
                (now, it["id"]),
            )
            it["arrived_at"] = it["arrived_at"] or now
            return it
    return None


def find_arrived_booking(cursor, user_id: int, branch_id: int) -> Optional[dict]:
    """Booking hari ini di cabang ini yang sudah tercatat datang (arrived_at) — untuk kamera exit."""
    for it in find_today_bookings(cursor, user_id, branch_id, statuses=("booked", "attended")):
        if it["arrived_at"]:
            return it
    return None


def class_arrival_gym_checkin(cursor, user_id: int, branch_id: int, checked_in_by: Optional[int], *,
                              method: str, subject: str = "member") -> Optional[dict]:
    """
    Datang untuk kelas/PT: punya membership aktif → check-in gym TANPA memotong visit
    (supaya kamera exit / checkout tetap jalan). Tanpa membership (class pass / PT saja)
    → None (cukup arrived_at, tidak ada check-in gym, tidak error).
    """
    try:
        find_valid_membership(cursor, user_id, for_update=True, subject=subject)
        # Cooldown / cabang tutup / dll. tidak boleh menggagalkan kehadiran kelas:
        # cukup tanpa check-in gym (cek dilakukan sebelum ada perubahan data)
        return perform_gym_checkin(cursor, user_id, branch_id, checked_in_by, method=method, subject=subject,
                                   exempt_visit=True, exempt_reason="class_arrival")
    except HTTPException:
        return None


def arrival_message(name: str, item: dict) -> str:
    when = "kelas" if item["kind"] == "class" else "sesi PT"
    return (f"Halo {name} — datang untuk {item['label']}. "
            f"Kehadiran dicatat otomatis saat {when} dimulai.")


def get_trainer_branch_ids(cursor, trainer_id: int) -> list:
    cursor.execute("SELECT branch_id FROM trainer_branches WHERE trainer_id = %s", (trainer_id,))
    return [r["branch_id"] for r in cursor.fetchall()]
