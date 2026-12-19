"""
Nightly housekeeping jobs (semua idempotent, mengembalikan dict jumlah perubahan):
  - job_auto_checkout             : tutup check-in terbuka dari hari sebelumnya (23:59:59 hari itu)
  - job_auto_no_show              : booking kelas/PT yang masih 'booked' setelah jam selesai -> 'no_show' (tanpa refund)
  - job_expire_class_passes       : class pass expired / completed
  - job_expire_pt_packages        : paket PT expired / completed
  - job_expire_pending_transactions: transaksi member 'pending' > 48 jam tanpa bukti bayar -> 'failed'
  - job_resume_paused_subscriptions: subscription 'paused' dengan paused_until <= hari ini -> 'active'

Jalankan manual: ./venv/bin/python -m app.tasks.run <job|all>
"""
import logging
from datetime import date, datetime, timedelta

from app.db import get_db_connection

logger = logging.getLogger(__name__)

PENDING_TRANSACTION_TTL_HOURS = 48
PENDING_EXPIRED_STATUS = "failed"
PENDING_EXPIRED_NOTE = "Kedaluwarsa otomatis (48 jam)"
PENDING_EXPIRED_REASON = "Kedaluwarsa: tidak dibayar dalam 48 jam"


def _run(name: str, fn) -> dict:
    """Jalankan fn(cursor, conn) dalam satu transaksi DB, log & kembalikan hasil."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        result = fn(cursor, conn)
        conn.commit()
        logger.info("%s done — %s", name, result)
        return result
    except Exception as e:
        conn.rollback()
        logger.error("Error in %s: %s", name, e, exc_info=True)
        return {"error": str(e)}
    finally:
        cursor.close()
        conn.close()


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
            UPDATE pt_bookings
            SET status = 'no_show',
                notes = CONCAT_WS(' | ', NULLIF(notes, ''), 'No-show otomatis (tidak ditandai hadir)'),
                updated_at = %s
            WHERE status = 'booked'
              AND TIMESTAMP(booking_date, end_time) < %s
            """,
            (now, now),
        )
        return {"class_no_show": class_count, "pt_no_show": cursor.rowcount}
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
        cursor.execute(
            """
            UPDATE member_pt_sessions
            SET status = 'expired', updated_at = %s
            WHERE status = 'active' AND expire_date < %s
            """,
            (datetime.now(), today),
        )
        expired = cursor.rowcount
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
        return {"expired": expired, "completed": cursor.rowcount}
    return _run("job_expire_pt_packages", _do)


# ─────────────────────────────────────────────
# PENDING TRANSACTION EXPIRY (decision #8)
# ─────────────────────────────────────────────
def _transaction_columns(cursor) -> set:
    cursor.execute("SHOW COLUMNS FROM transactions")
    return {row["Field"] for row in cursor.fetchall()}


def job_expire_pending_transactions() -> dict:
    """
    Transaksi yang dibuat member sendiri (staff_id NULL, user_id ada — termasuk tagihan
    auto-renew) dengan status 'pending' lebih dari 48 jam dan BELUM submit pembayaran
    -> payment_status 'failed'.

    Mengikuti STATUS CONTRACT domain A (sql/migrations/20261219_a_transactions.sql):
      failure_type='expired', failure_reason='Kedaluwarsa: tidak dibayar dalam 48 jam',
      failed_at=NOW(); "belum submit" = payment_submitted_at IS NULL (dan tanpa bukti).
    Jika kolom-kolom itu belum ada (migrasi A belum dijalankan) -> fallback:
      notes += 'Kedaluwarsa otomatis (48 jam)', "belum submit" = updated_at IS NULL.

    Promo/voucher: tidak ada yang perlu dilepas — kuota "reservasi" adalah transaksi
    pending itu sendiri dan berhenti dihitung begitu status keluar dari 'pending';
    discount_usages/usage_count baru dicatat saat approve.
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
            SELECT id FROM transactions
            WHERE payment_status = 'pending'
              AND staff_id IS NULL
              AND user_id IS NOT NULL
              AND created_at < %s
              AND (payment_proof IS NULL OR payment_proof = '')
              {submitted_guard}
            FOR UPDATE
            """,
            (cutoff,),
        )
        ids = [r["id"] for r in cursor.fetchall()]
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
            expired += cursor.rowcount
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
