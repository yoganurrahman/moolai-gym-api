"""
Job poin & referral (semua idempotent):
  - job_expire_points          : lot poin yang lewat tanggal hangus -> sisa jadi 0 (mutasi 'expire')
  - job_points_expiry_reminders: pengingat H-30 poin yang akan hangus (sekali per lot)
  - job_release_referrals      : hadiah referral yang lewat masa tahan -> cair ke kedua member

Satu commit per member / referral supaya kunci user tidak ditahan lama.
"""
import logging
from datetime import date, datetime, timedelta

from app.services import points as pts
from app.services.notify import notify
from app.tasks.nightly_jobs import _run

logger = logging.getLogger(__name__)

EXPIRY_REMINDER_DAYS = 30


def job_expire_points() -> dict:
    def _do(cursor, conn):
        today = date.today()
        cursor.execute(
            "SELECT DISTINCT user_id FROM point_ledger WHERE remaining > 0 AND expires_at < %s", (today,)
        )
        user_ids = [r["user_id"] for r in cursor.fetchall()]
        conn.commit()
        users = total = 0
        for uid in user_ids:
            balance = pts.lock_user(cursor, uid)
            cursor.execute(
                """
                SELECT id, remaining FROM point_ledger
                WHERE user_id = %s AND remaining > 0 AND expires_at < %s
                ORDER BY id FOR UPDATE
                """,
                (uid, today),
            )
            lots = cursor.fetchall()
            amount = sum(int(r["remaining"]) for r in lots)
            if amount:
                cursor.execute(
                    f"UPDATE point_ledger SET remaining = 0 WHERE id IN ({','.join(['%s'] * len(lots))})",
                    [r["id"] for r in lots],
                )
                pts._insert(cursor, uid, "expire", -amount, max(0, balance - amount), note="Masa berlaku habis")
                users += 1
                total += amount
            conn.commit()
        return {"users": users, "points": total}
    return _run("job_expire_points", _do)


def job_points_expiry_reminders() -> dict:
    def _do(cursor, conn):
        today = date.today()
        until = today + timedelta(days=EXPIRY_REMINDER_DAYS)
        cursor.execute(
            """
            SELECT user_id, SUM(remaining) AS n, MIN(expires_at) AS first_date FROM point_ledger
            WHERE remaining > 0 AND expiry_notified = 0 AND expires_at BETWEEN %s AND %s
            GROUP BY user_id
            """,
            (today, until),
        )
        rows = cursor.fetchall()
        for r in rows:
            notify(
                cursor, r["user_id"], ntype="reminder",
                title="Poin kamu akan hangus",
                message=(f"{int(r['n']):,} poin hangus mulai {r['first_date'].strftime('%d/%m/%Y')}. "
                         "Pakai untuk potongan belanja sebelum terlambat.").replace(",", "."),
                data={"target": "points"},
            )
            cursor.execute(
                """
                UPDATE point_ledger SET expiry_notified = 1
                WHERE user_id = %s AND remaining > 0 AND expiry_notified = 0 AND expires_at BETWEEN %s AND %s
                """,
                (r["user_id"], today, until),
            )
        return {"users": len(rows)}
    return _run("job_points_expiry_reminders", _do)


def job_release_referrals() -> dict:
    def _do(cursor, conn):
        cursor.execute(
            "SELECT id FROM referrals WHERE status = 'qualified' AND release_at <= %s ORDER BY id", (datetime.now(),)
        )
        ids = [r["id"] for r in cursor.fetchall()]
        conn.commit()
        settings = pts.load_points_settings(cursor)
        released = 0
        for rid in ids:
            if pts.release_referral(cursor, rid, settings):
                released += 1
            conn.commit()
        return {"released": released}
    return _run("job_release_referrals", _do)
