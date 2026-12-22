"""
Nightly housekeeping jobs (semua idempotent, mengembalikan dict jumlah perubahan):
  - job_auto_checkout             : tutup check-in terbuka dari hari sebelumnya (23:59:59 hari itu)
  - job_auto_no_show              : booking kelas/PT yang masih 'booked' setelah jam selesai -> 'no_show' (tanpa refund)
  - job_expire_class_passes       : class pass expired / completed
  - job_expire_pt_packages        : paket PT expired / completed
  - job_expire_pending_transactions: transaksi 'pending' (member & POS non-tunai) > 24 jam tanpa bukti bayar -> 'failed'
  - job_resume_paused_subscriptions: subscription 'paused' dengan paused_until <= hari ini -> 'active'
  - job_expire_class_waitlist     : waitlist kelas 'waiting' yang kelasnya sudah mulai -> 'expired'
  - job_auto_attend               : (tiap 5 menit) booking hari ini yang jendela kehadirannya terbuka
                                    -> 'attended' bila member sudah datang (arrived_at) atau sedang di gym

Jalankan manual: ./venv/bin/python -m app.tasks.run <job|all>
"""
import logging
import time
from datetime import date, datetime, timedelta

from pymysql.err import OperationalError

from app.db import get_db_connection
from app.services.notify import fmt_when, notify, trainer_user_id

logger = logging.getLogger(__name__)

PENDING_TRANSACTION_TTL_HOURS = 24
PENDING_EXPIRED_STATUS = "failed"
PENDING_EXPIRED_NOTE = "Kedaluwarsa otomatis (24 jam)"
PENDING_EXPIRED_REASON = "Kedaluwarsa: tidak dibayar dalam 24 jam"


def _run(name: str, fn, attempts: int = 3) -> dict:
    """Jalankan fn(cursor, conn) dalam satu transaksi DB, log & kembalikan hasil.
    Deadlock / lock wait timeout (bentrok dengan aksi user) → rollback & ulangi."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        for attempt in range(attempts):
            try:
                result = fn(cursor, conn)
                conn.commit()
                logger.info("%s done — %s", name, result)
                return result
            except Exception as e:
                conn.rollback()
                if attempt < attempts - 1 and is_retryable_lock_error(e):
                    logger.warning("%s: lock conflict, retry %d — %s", name, attempt + 1, e)
                    time.sleep(1 + attempt)
                    continue
                logger.error("Error in %s: %s", name, e, exc_info=True)
                return {"error": str(e)}
    finally:
        cursor.close()
        conn.close()


def is_retryable_lock_error(e: Exception) -> bool:
    """InnoDB deadlock (1213) / lock wait timeout (1205)."""
    return isinstance(e, OperationalError) and bool(e.args) and e.args[0] in (1213, 1205)


# ─────────────────────────────────────────────
# AUTO CHECKOUT (decision #7)
# ─────────────────────────────────────────────
def job_auto_checkout() -> dict:
    """Check-in tanpa checkout dari hari sebelumnya -> checkout_time = tanggal check-in 23:59:59."""
    def _do(cursor, conn):
        cursor.execute(
            """
            UPDATE member_checkins
            SET checkout_time = TIMESTAMP(DATE(checkin_time), '23:59:59'),
                notes = LEFT(CONCAT_WS(' | ', NULLIF(notes, ''), 'Checkout otomatis (sistem)'), 255)
            WHERE checkout_time IS NULL
              AND checkin_time < %s
            """,
            (date.today(),),
        )
        return {"checked_out": cursor.rowcount}
    return _run("job_auto_checkout", _do)


# ─────────────────────────────────────────────
# AUTO NO-SHOW (decision #1 & #6)
# ─────────────────────────────────────────────
def job_auto_no_show() -> dict:
    """
    Booking yang masih 'booked' setelah jam selesai -> 'no_show'.
    Kredit/sesi TIDAK dikembalikan (sudah dipotong saat booking).
    Hanya status 'booked' yang tersisa setelah jam selesai: booking yang member-nya sudah
    datang / di gym sudah ditandai 'attended' oleh job_auto_attend (tiap 5 menit).
    """
    def _do(cursor, conn):
        now = datetime.now()
        cursor.execute(
            """
            UPDATE class_bookings cb
            JOIN class_schedules cs ON cs.id = cb.schedule_id
            SET cb.status = 'no_show',
                cb.notes = LEFT(CONCAT_WS(' | ', NULLIF(cb.notes, ''), 'No-show otomatis (tidak ditandai hadir)'), 255),
                cb.updated_at = %s
            WHERE cb.status = 'booked'
              AND TIMESTAMP(cb.class_date, cs.end_time) < %s
            """,
            (now, now),
        )
        class_count = cursor.rowcount
        cursor.execute(
            """
            SELECT DISTINCT member_pt_session_id FROM pt_bookings
            WHERE status = 'booked' AND TIMESTAMP(booking_date, end_time) < %s
              AND member_pt_session_id IS NOT NULL
            ORDER BY member_pt_session_id
            """,
            (now,),
        )
        package_ids = [r["member_pt_session_id"] for r in cursor.fetchall()]
        cursor.execute(
            """
            UPDATE pt_bookings
            SET status = 'no_show',
                notes = CONCAT_WS(' | ', NULLIF(notes, ''), 'No-show otomatis (tidak ditandai hadir)'),
                updated_at = %s
            WHERE status = 'booked'
              AND TIMESTAMP(booking_date, end_time) < %s
            """,
            (now, now),
        )
        pt_count = cursor.rowcount
        # Paket yang sesinya habis lewat no-show langsung 'completed' (sama dengan
        # jalur no-show manual), tidak menunggu job expire_pt_packages
        from app.services.pt_service import refresh_package_status
        for pid in package_ids:
            refresh_package_status(cursor, pid)
        return {"class_no_show": class_count, "pt_no_show": pt_count}
    return _run("job_auto_no_show", _do)


# ─────────────────────────────────────────────
# CLASS PASS EXPIRY
# ─────────────────────────────────────────────
def job_expire_class_passes() -> dict:
    """
    - active & expire_date < hari ini -> 'expired'
    - active & sisa 0 & tidak ada booking 'booked' -> 'completed'
    (jalankan setelah job_auto_no_show agar booking lampau sudah ter-resolve)
    """
    def _do(cursor, conn):
        today = date.today()
        cursor.execute(
            """
            UPDATE member_class_passes
            SET status = 'expired', updated_at = %s
            WHERE status = 'active' AND expire_date < %s
            """,
            (datetime.now(), today),
        )
        expired = cursor.rowcount
        cursor.execute(
            """
            UPDATE member_class_passes p
            SET p.status = 'completed', p.updated_at = %s
            WHERE p.status = 'active'
              AND p.remaining_classes <= 0
              AND NOT EXISTS (
                  SELECT 1 FROM class_bookings cb
                  WHERE cb.class_pass_id = p.id AND cb.status = 'booked'
              )
            """,
            (datetime.now(),),
        )
        return {"expired": expired, "completed": cursor.rowcount}
    return _run("job_expire_class_passes", _do)


# ─────────────────────────────────────────────
# PT PACKAGE EXPIRY
# ─────────────────────────────────────────────
def job_expire_pt_packages() -> dict:
    """
    - active & expire_date < hari ini -> 'expired'
    - active & sisa 0 & tidak ada booking 'booked' -> 'completed'
    """
    def _do(cursor, conn):
        today = date.today()
        # Selesai dulu (sesi habis = 'completed', bukan 'expired'), baru yang kedaluwarsa
        cursor.execute(
            """
            UPDATE member_pt_sessions s
            SET s.status = 'completed', s.updated_at = %s
            WHERE s.status = 'active'
              AND s.remaining_sessions <= 0
              AND NOT EXISTS (
                  SELECT 1 FROM pt_bookings pb
                  WHERE pb.member_pt_session_id = s.id AND pb.status = 'booked'
              )
            """,
            (datetime.now(),),
        )
        completed = cursor.rowcount
        cursor.execute(
            """
            UPDATE member_pt_sessions
            SET status = 'expired', updated_at = %s
            WHERE status = 'active' AND expire_date < %s
            """,
            (datetime.now(), today),
        )
        return {"expired": cursor.rowcount, "completed": completed}
    return _run("job_expire_pt_packages", _do)


# ─────────────────────────────────────────────
# PENDING TRANSACTION EXPIRY (decision #8)
# ─────────────────────────────────────────────
def _transaction_columns(cursor) -> set:
    cursor.execute("SHOW COLUMNS FROM transactions")
    return {row["Field"] for row in cursor.fetchall()}


def job_expire_pending_transactions() -> dict:
    """
    Transaksi 'pending' lebih dari 24 jam dan BELUM submit pembayaran -> payment_status 'failed':
      - dibuat member sendiri (staff_id NULL, user_id ada — termasuk tagihan auto-renew)
      - dibuat staff di POS (staff_id ada; non-tunai yang tidak pernah di-approve —
        POS tunai langsung 'paid' sehingga tidak pernah pending).

    Mengikuti STATUS CONTRACT domain A (sql/migrations/20261219_a_transactions.sql):
      failure_type='expired', failure_reason='Kedaluwarsa: tidak dibayar dalam 24 jam',
      failed_at=NOW(); "belum submit" = payment_submitted_at IS NULL (dan tanpa bukti).
    Jika kolom-kolom itu belum ada (migrasi A belum dijalankan) -> fallback:
      notes += 'Kedaluwarsa otomatis (24 jam)', "belum submit" = updated_at IS NULL.

    Promo/voucher & stok: tidak ada yang perlu dilepas — "reservasi" kuota promo/voucher
    dan stok produk adalah transaksi pending itu sendiri dan berhenti dihitung begitu
    status keluar dari 'pending'; discount_usages/usage_count & potong stok baru saat approve.
    """
    def _do(cursor, conn):
        cols = _transaction_columns(cursor)
        has_contract = {"failure_type", "failure_reason", "failed_at"} <= cols
        cutoff = datetime.now() - timedelta(hours=PENDING_TRANSACTION_TTL_HOURS)
        submitted_guard = (
            "AND payment_submitted_at IS NULL" if "payment_submitted_at" in cols else "AND updated_at IS NULL"
        )
        cursor.execute(
            f"""
            SELECT id, user_id, branch_id, transaction_code FROM transactions
            WHERE payment_status = 'pending'
              AND (staff_id IS NOT NULL OR user_id IS NOT NULL)
              AND created_at < %s
              AND (payment_proof IS NULL OR payment_proof = '')
              {submitted_guard}
            FOR UPDATE
            """,
            (cutoff,),
        )
        rows = {r["id"]: r for r in cursor.fetchall()}
        ids = list(rows)
        expired = 0
        now = datetime.now()
        for tid in ids:
            if has_contract:
                cursor.execute(
                    f"""
                    UPDATE transactions
                    SET payment_status = %s, failure_type = 'expired', failure_reason = %s,
                        failed_at = %s, updated_at = %s
                    WHERE id = %s AND payment_status = 'pending'
                      {submitted_guard}
                    """,
                    (PENDING_EXPIRED_STATUS, PENDING_EXPIRED_REASON, now, now, tid),
                )
            else:
                cursor.execute(
                    """
                    UPDATE transactions
                    SET payment_status = %s,
                        notes = CONCAT_WS('\\n', NULLIF(notes, ''), %s),
                        updated_at = %s
                    WHERE id = %s AND payment_status = 'pending'
                    """,
                    (PENDING_EXPIRED_STATUS, PENDING_EXPIRED_NOTE, now, tid),
                )
            changed = cursor.rowcount
            if changed:
                # Sesi bayar online yang tersisa ditutup (Midtrans juga kedaluwarsa sendiri)
                from app.services import transaction_gateway as tg
                tg.void_pending(cursor, tid, new_status="expired")
                row = rows[tid]
                notify(
                    cursor, row["user_id"], ntype="warning", branch_id=row["branch_id"],
                    title="Transaksi kedaluwarsa",
                    message=(f"Transaksi {row['transaction_code']} dibatalkan otomatis karena belum "
                             f"dibayar dalam {PENDING_TRANSACTION_TTL_HOURS} jam. Silakan checkout ulang."),
                    data={"target": "transaction", "transaction_id": tid},
                    dedupe_key=f"trx_expired:{tid}",
                )
            expired += changed
        return {"expired": expired}
    return _run("job_expire_pending_transactions", _do)


# ─────────────────────────────────────────────
# SUBSCRIPTION AUTO-RESUME
# ─────────────────────────────────────────────
def job_resume_paused_subscriptions() -> dict:
    """
    Subscription 'paused' dengan paused_until <= hari ini -> 'active'
    (sama seperti endpoint resume: next_billing_date lampau digeser ke besok).
    """
    def _do(cursor, conn):
        today = date.today()
        cursor.execute(
            """
            UPDATE subscriptions
            SET status = 'active',
                next_billing_date = CASE WHEN next_billing_date < %s THEN %s ELSE next_billing_date END,
                paused_at = NULL, paused_until = NULL, pause_reason = NULL, updated_at = %s
            WHERE status = 'paused' AND paused_until IS NOT NULL AND paused_until <= %s
            """,
            (today, today + timedelta(days=1), datetime.now(), today),
        )
        return {"resumed": cursor.rowcount}
    return _run("job_resume_paused_subscriptions", _do)


# ─────────────────────────────────────────────
# CLASS WAITLIST EXPIRY
# ─────────────────────────────────────────────
def job_expire_class_waitlist() -> dict:
    """Entri waitlist kelas yang masih 'waiting' padahal kelas sudah dimulai -> 'expired'.
    (Juga dilakukan lazy saat member membuka waitlist-nya.)"""
    def _do(cursor, conn):
        cursor.execute(
            """
            UPDATE class_waitlist w
            JOIN class_schedules cs ON cs.id = w.schedule_id
            SET w.status = 'expired', w.status_note = 'Kelas sudah dimulai', w.updated_at = %s
            WHERE w.status = 'waiting'
              AND TIMESTAMP(w.class_date, cs.start_time) <= %s
            """,
            (datetime.now(), datetime.now()),
        )
        return {"waitlist_expired": cursor.rowcount}
    return _run("job_expire_class_waitlist", _do)



# ─────────────────────────────────────────────
# AUTO ATTEND (tiap 5 menit)
# ─────────────────────────────────────────────
def job_auto_attend() -> dict:
    """
    Booking kelas/PT hari ini yang masih 'booked' dan jendela kehadirannya terbuka
    (jam mulai - *_checkin_before_minutes s/d jam selesai) -> 'attended' BILA:
      - member sudah tercatat datang (arrived_at, dari QR gym / kiosk / CCTV entrance), atau
      - member sedang check-in gym (terbuka) di cabang booking tersebut.
    Booking yang sudah datang (arrived_at) tapi terlewat (scheduler mati) tetap ditandai hadir
    selama masih hari yang sama. Memakai checkin_service.attend_booking (jalur yang sama
    dengan QR & wajah: baris member_checkins class_only/pt, status paket PT), method 'auto'.
    Idempotent: hanya menyentuh status 'booked'; commit per booking.
    """
    from fastapi import HTTPException
    from app.services import checkin_service

    def _do(cursor, conn):
        now = datetime.now()
        today = now.date()
        win = checkin_service.get_window_settings(cursor)
        # Kandidat murah: hanya booking hari ini yang 'booked' dan (sudah datang ATAU sedang di gym)
        cursor.execute(
            """
            SELECT 'class' AS kind, cb.id, cb.user_id, COALESCE(cb.branch_id, cs.branch_id) AS branch_id,
                   cs.start_time, cs.end_time, cb.arrived_at
            FROM class_bookings cb
            JOIN class_schedules cs ON cs.id = cb.schedule_id
            WHERE cb.class_date = %s AND cb.status = 'booked'
              AND (cb.arrived_at IS NOT NULL OR EXISTS (
                  SELECT 1 FROM member_checkins mc
                  WHERE mc.user_id = cb.user_id AND mc.branch_id = COALESCE(cb.branch_id, cs.branch_id)
                    AND mc.checkin_type = 'gym' AND mc.checkout_time IS NULL))
            UNION ALL
            SELECT 'pt' AS kind, pb.id, pb.user_id, pb.branch_id, pb.start_time, pb.end_time, pb.arrived_at
            FROM pt_bookings pb
            WHERE pb.booking_date = %s AND pb.status = 'booked'
              AND (pb.arrived_at IS NOT NULL OR EXISTS (
                  SELECT 1 FROM member_checkins mc
                  WHERE mc.user_id = pb.user_id AND mc.branch_id = pb.branch_id
                    AND mc.checkin_type = 'gym' AND mc.checkout_time IS NULL))
            """,
            (today, today),
        )
        candidates = cursor.fetchall()
        conn.commit()
        result = {"class_attended": 0, "pt_attended": 0, "skipped": 0}
        for c in candidates:
            start_dt = checkin_service.session_start(today, c["start_time"])
            end_dt = checkin_service.session_start(today, c["end_time"])
            before = win[c["kind"]]["before"]
            open_now = checkin_service.attendance_window_open(start_dt, end_dt, before, now, all_day_when_zero=False)
            # Sudah datang tapi terlewat (mis. scheduler mati saat kelas) → tetap hadir hari itu
            late_arrived = c["arrived_at"] is not None and now > end_dt
            if not (open_now or late_arrived):
                continue
            try:
                checkin_service.lock_user(cursor, c["user_id"])
                checkin_service.attend_booking(
                    cursor, c["kind"], c["id"], c["user_id"], scanner_branch_id=c["branch_id"],
                    actor_user_id=None, method="auto", via="otomatis (sistem)",
                )
                conn.commit()
                result["class_attended" if c["kind"] == "class" else "pt_attended"] += 1
            except HTTPException:
                conn.rollback()
                result["skipped"] += 1
            except OperationalError as e:
                # Deadlock / lock timeout dengan scan QR / booking: lewati booking ini
                # saja (dicoba lagi 5 menit kemudian), kandidat lain tetap diproses
                if not is_retryable_lock_error(e):
                    raise
                conn.rollback()
                result["skipped"] += 1
        return result
    return _run("job_auto_attend", _do)


# ─────────────────────────────────────────────
# PENYAPU WAITLIST — tiap 5 menit
# ─────────────────────────────────────────────
def job_promote_open_waitlists() -> dict:
    """Sesi kelas mendatang yang punya kursi kosong TAPI masih ada antrean waitlist
    (mis. promosi setelah pembatalan / freeze gagal karena bentrok lock) → promosikan.
    Satu transaksi per sesi (retry saat deadlock), sama dengan promosi biasa."""
    from app.routers.cms.memberships import promote_sessions_after_commit
    from app.routers.member.classes import OCCUPYING_STATUSES_SQL

    def _do(cursor, conn):
        cursor.execute(
            f"""
            SELECT w.schedule_id, w.class_date
            FROM class_waitlist w
            JOIN class_schedules cs ON cs.id = w.schedule_id AND cs.is_active = 1
            WHERE w.status = 'waiting'
              AND TIMESTAMP(w.class_date, cs.start_time) > NOW()
            GROUP BY w.schedule_id, w.class_date, cs.capacity
            HAVING (
                SELECT COUNT(*) FROM class_bookings cb
                WHERE cb.schedule_id = w.schedule_id AND cb.class_date = w.class_date
                  AND cb.status IN {OCCUPYING_STATUSES_SQL}
            ) < cs.capacity
            """
        )
        sessions = {(r["schedule_id"], r["class_date"]) for r in cursor.fetchall()}
        conn.commit()
        if not sessions:
            return {"sessions": 0, "promoted": 0}
        res = promote_sessions_after_commit(conn, cursor, sessions, "penyapu waitlist")
        return {"sessions": len(sessions), **res}
    return _run("job_promote_open_waitlists", _do)


# ─────────────────────────────────────────────
# PENGINGAT (kotak masuk notifikasi) — tiap 5 menit
# ─────────────────────────────────────────────
REMINDER_LEAD_MINUTES = 60      # kelas / PT: 1 jam sebelum mulai
PAYMENT_DUE_LEAD_HOURS = 3      # pembayaran pending: 3 jam sebelum kedaluwarsa


def job_send_upcoming_reminders() -> dict:
    """
    - Kelas & sesi PT yang mulai dalam 60 menit ke depan → member (PT: + trainer).
    - Transaksi pending belum dibayar yang kedaluwarsa dalam 3 jam → member.
    Idempoten: dedupe_key per booking/transaksi (INSERT IGNORE).
    """
    def _do(cursor, conn):
        now = datetime.now()
        until = now + timedelta(minutes=REMINDER_LEAD_MINUTES)
        sent = {"class": 0, "pt": 0, "payment": 0}

        cursor.execute(
            """
            SELECT cb.id, cb.user_id, cb.class_date, cs.start_time, cs.branch_id, cs.room,
                   ct.name AS class_name
            FROM class_bookings cb
            JOIN class_schedules cs ON cs.id = cb.schedule_id
            JOIN class_types ct ON ct.id = cs.class_type_id
            WHERE cb.status = 'booked'
              AND TIMESTAMP(cb.class_date, cs.start_time) > %s
              AND TIMESTAMP(cb.class_date, cs.start_time) <= %s
            """,
            (now, until),
        )
        for b in cursor.fetchall():
            sent["class"] += notify(
                cursor, b["user_id"], ntype="reminder", branch_id=b["branch_id"],
                title=f"Kelas {b['class_name']} sebentar lagi",
                message=(f"Kelas mulai {fmt_when(b['class_date'], b['start_time'])}"
                         f"{' di ' + b['room'] if b.get('room') else ''}. "
                         "Check-in bisa dari 30 menit sebelum kelas."),
                data={"target": "class_booking", "booking_id": b["id"]},
                dedupe_key=f"class_reminder:{b['id']}",
            )

        cursor.execute(
            """
            SELECT pb.id, pb.user_id, pb.trainer_id, pb.branch_id, pb.booking_date, pb.start_time,
                   um.name AS member_name, ut.name AS trainer_name
            FROM pt_bookings pb
            LEFT JOIN users um ON um.id = pb.user_id
            LEFT JOIN trainers t ON t.id = pb.trainer_id
            LEFT JOIN users ut ON ut.id = t.user_id
            WHERE pb.status = 'booked'
              AND TIMESTAMP(pb.booking_date, pb.start_time) > %s
              AND TIMESTAMP(pb.booking_date, pb.start_time) <= %s
            """,
            (now, until),
        )
        for b in cursor.fetchall():
            when = fmt_when(b["booking_date"], b["start_time"])
            data = {"target": "pt_booking", "booking_id": b["id"]}
            sent["pt"] += notify(
                cursor, b["user_id"], ntype="reminder", branch_id=b["branch_id"],
                title="Sesi PT sebentar lagi",
                message=f"Sesi PT bersama {b['trainer_name'] or 'trainer'} mulai {when}.",
                data=data, dedupe_key=f"pt_reminder:{b['id']}",
            )
            sent["pt"] += notify(
                cursor, trainer_user_id(cursor, b["trainer_id"]), ntype="reminder",
                branch_id=b["branch_id"], title="Sesi PT berikutnya",
                message=f"Sesi PT dengan {b['member_name'] or 'member'} mulai {when}.",
                data=data, dedupe_key=f"pt_reminder:{b['id']}",
            )

        cols = _transaction_columns(cursor)
        if "payment_submitted_at" in cols:
            expire_from = now - timedelta(hours=PENDING_TRANSACTION_TTL_HOURS)
            remind_from = expire_from + timedelta(hours=PAYMENT_DUE_LEAD_HOURS)
            cursor.execute(
                """
                SELECT id, user_id, branch_id, transaction_code, grand_total, created_at
                FROM transactions
                WHERE payment_status = 'pending' AND user_id IS NOT NULL
                  AND payment_submitted_at IS NULL
                  AND (payment_proof IS NULL OR payment_proof = '')
                  AND created_at > %s AND created_at <= %s
                """,
                (expire_from, remind_from),
            )
            for t in cursor.fetchall():
                deadline = t["created_at"] + timedelta(hours=PENDING_TRANSACTION_TTL_HOURS)
                sent["payment"] += notify(
                    cursor, t["user_id"], ntype="billing", branch_id=t["branch_id"],
                    title="Batas pembayaran segera habis",
                    message=(f"Transaksi {t['transaction_code']} akan dibatalkan otomatis "
                             f"{fmt_when(deadline)} bila belum dibayar."),
                    data={"target": "transaction", "transaction_id": t["id"]},
                    dedupe_key=f"trx_due:{t['id']}",
                )
        return sent
    return _run("job_send_upcoming_reminders", _do)


# ─────────────────────────────────────────────
# RETENSI AUDIT LOG
# ─────────────────────────────────────────────
def job_purge_audit_logs() -> dict:
    """Hapus audit log yang lebih lama dari AUDIT_RETENTION_DAYS (default 365 hari)."""
    from app.utils.audit import purge_old_audit_logs

    def _do(cursor, conn):
        return {"purged": purge_old_audit_logs(cursor)}
    return _run("job_purge_audit_logs", _do)
