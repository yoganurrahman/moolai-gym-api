"""
Scheduler module — APScheduler setup for background cron jobs.

Timezone: waktu lokal server (sama dengan date.today()/datetime.now() yang dipakai
seluruh aplikasi; server dijalankan di WIB/Asia/Jakarta). Bisa dioverride via env
SCHEDULER_TIMEZONE (mis. "Asia/Jakarta") — pastikan sama dengan zona waktu server.

Semua job idempotent, jadi aman bila terpanggil lebih dari sekali (mis. beberapa worker).
Jalankan manual: ./venv/bin/python -m app.tasks.run <job|all>
"""
import logging
import os

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

logger = logging.getLogger(__name__)

_tz = os.getenv("SCHEDULER_TIMEZONE")
scheduler = BackgroundScheduler(timezone=_tz) if _tz else BackgroundScheduler()

# (job key, hour, minute, description)
SCHEDULE = [
    ("auto_checkout", 0, 1, "Tutup check-in terbuka hari sebelumnya"),
    ("auto_no_show", 0, 5, "Tandai booking kelas/PT lampau sebagai no-show"),
    ("expire_class_waitlist", 0, 7, "Expire waitlist kelas yang sesinya sudah mulai"),
    ("auto_unfreeze", 0, 10, "Auto-unfreeze membership (frozen_until <= hari ini)"),
    ("expire_memberships", 0, 15, "Expire membership (tanggal lewat / visit habis)"),
    ("expire_class_passes", 0, 20, "Expire / complete class pass"),
    ("expire_pt_packages", 0, 25, "Expire / complete paket PT"),
    ("resume_subscriptions", 0, 30, "Resume subscription yang selesai pause"),
    ("auto_renew", 0, 40, "Auto-renew membership -> transaksi pending"),
    ("expiry_reminders", 8, 0, "Reminder membership H-7 / H-3"),
    ("purge_audit_logs", 2, 0, "Hapus audit log lebih lama dari masa simpan"),
]


def start_scheduler():
    """Register all cron jobs and start the scheduler."""
    from app.tasks.run import JOBS  # lazy: avoids runpy warning for `python -m app.tasks.run`

    for key, hour, minute, desc in SCHEDULE:
        scheduler.add_job(
            JOBS[key],
            trigger=CronTrigger(hour=hour, minute=minute),
            id=key,
            name=desc,
            replace_existing=True,
            coalesce=True,
            misfire_grace_time=3600,
        )

    # Transaksi pending 24 jam: cek tiap jam agar kedaluwarsa tepat waktu
    scheduler.add_job(
        JOBS["expire_pending_transactions"],
        trigger=CronTrigger(minute=50),
        id="expire_pending_transactions",
        name="Expire transaksi member pending > 24 jam",
        replace_existing=True,
        coalesce=True,
        misfire_grace_time=3600,
    )

    # Kehadiran otomatis kelas/PT: tiap 5 menit (murah & idempotent — hanya booking hari ini
    # yang masih 'booked' dan member sudah datang / sedang di gym)
    scheduler.add_job(
        JOBS["auto_attend"],
        trigger=CronTrigger(minute="*/5"),
        id="auto_attend",
        name="Tandai hadir kelas/PT saat jendela kehadiran terbuka (member sudah datang / di gym)",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=240,
    )

    # Pengingat kotak masuk: kelas/PT 1 jam sebelum mulai, batas bayar 3 jam lagi
    scheduler.add_job(
        JOBS["upcoming_reminders"],
        trigger=CronTrigger(minute="*/5"),
        id="upcoming_reminders",
        name="Pengingat kelas/PT & batas pembayaran (notifikasi)",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=240,
    )

    scheduler.start()
    logger.info("Scheduler started with %d jobs", len(scheduler.get_jobs()))


def stop_scheduler():
    """Shutdown the scheduler gracefully."""
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")
