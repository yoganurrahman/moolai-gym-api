"""
Membership cron jobs:
  1. Expiry reminders H-7 dan H-3 (email + notifikasi in-app, idempotent per membership/hari)
  2. Expire memberships (end_date lewat, atau visit-based dengan sisa visit 0)
  3. Auto-unfreeze memberships (frozen_until <= hari ini)
  4. Auto-renew memberships (auto_renew = 1) -> buat TRANSAKSI PENDING, member harus bayar

Semua job memakai tanggal/jam lokal server (date.today()/datetime.now()), sama seperti
router lain di aplikasi ini (data disimpan sebagai waktu lokal WIB).

Jalankan manual: ./venv/bin/python -m app.tasks.run <job|all>
"""
import json
import logging
from datetime import date, datetime, timedelta

from app.services.transaction_code import next_transaction_code
from app.db import get_db_connection
from app.utils.email import send_membership_expiry_reminder
from app.tasks.membership_ops import unfreeze_membership_row

from app.services.notify import fmt_rp
logger = logging.getLogger(__name__)

REMINDER_DAYS = (7, 3)
AUTO_RENEW_MARKER = "Auto-renew membership #"


def _get_settings(cursor, keys):
    placeholders = ", ".join(["%s"] * len(keys))
    cursor.execute(f"SELECT `key`, `value` FROM settings WHERE `key` IN ({placeholders})", list(keys))
    return {row["key"]: row["value"] for row in cursor.fetchall()}


def _int_setting(settings: dict, key: str, default: int) -> int:
    try:
        return int(float(settings.get(key, default)))
    except (TypeError, ValueError):
        return default


def _estimate_total(price, settings: dict) -> float:
    """Perkiraan tagihan auto-renew (harga + pajak + service, dibulatkan seperti
    price_cart) untuk teks pengingat."""
    subtotal = float(price or 0)
    tax = round(subtotal * float(settings.get("tax_percentage") or 0) / 100) \
        if settings.get("tax_enabled") == "true" else 0
    sc = round(subtotal * float(settings.get("service_charge_percentage") or 0) / 100) \
        if settings.get("service_charge_enabled") == "true" else 0
    return subtotal + tax + sc


# ─────────────────────────────────────────────
# 1. REMINDER H-7 DAN H-3
# ─────────────────────────────────────────────
def job_send_expiry_reminders() -> dict:
    """
    Membership aktif (sudah mulai) dengan end_date = hari ini + 7 / + 3 dan belum
    diperpanjang (tidak ada membership antrian sesudahnya) -> notifikasi in-app + email.
    Idempotent: dilewati jika notifikasi reminder untuk membership tsb sudah dibuat hari ini.
    """
    today = date.today()
    reminder_dates = [today + timedelta(days=d) for d in REMINDER_DAYS]
    result = {"eligible": 0, "notified": 0, "emailed": 0, "skipped_already_sent": 0}

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT mm.id, mm.user_id, mm.end_date, mp.name AS package_name,
                   mm.auto_renew, mp.duration_days, mp.price, mp.is_active AS package_active,
                   u.name AS member_name, u.email AS member_email, u.default_branch_id
            FROM member_memberships mm
            JOIN users u ON u.id = mm.user_id
            JOIN membership_packages mp ON mp.id = mm.package_id
            WHERE mm.status = 'active'
              AND mm.start_date <= %s
              AND mm.end_date IN (%s, %s)
              AND NOT EXISTS (
                  SELECT 1 FROM member_memberships nx
                  WHERE nx.user_id = mm.user_id AND nx.id <> mm.id
                    AND nx.status IN ('active', 'frozen')
                    AND nx.start_date > mm.end_date
              )
            """,
            (today, reminder_dates[0], reminder_dates[1]),
        )
        rows = cursor.fetchall()
        result["eligible"] = len(rows)
        settings = _get_settings(cursor, [
            "tax_enabled", "tax_percentage", "service_charge_enabled", "service_charge_percentage",
        ])

        for row in rows:
            days_remaining = (row["end_date"] - today).days
            # Auto renew aktif → pengingat bahwa tagihan perpanjangan akan dibuat
            auto = bool(row["auto_renew"]) and (row["duration_days"] or 0) >= 7 and bool(row["package_active"])

            cursor.execute(
                """
                SELECT id FROM notifications
                WHERE user_id = %s AND type = 'reminder'
                  AND JSON_UNQUOTE(JSON_EXTRACT(data, '$.kind')) = 'membership_expiry'
                  AND JSON_EXTRACT(data, '$.membership_id') = %s
                  AND created_at >= %s AND created_at < %s
                LIMIT 1
                """,
                (row["user_id"], row["id"], today, today + timedelta(days=1)),
            )
            if cursor.fetchone():
                result["skipped_already_sent"] += 1
                continue

            expiry_str = row["end_date"].strftime("%d-%m-%Y")
            cursor.execute(
                """
                INSERT INTO notifications (branch_id, user_id, type, title, message, data, created_at)
                VALUES (%s, %s, 'reminder', %s, %s, %s, %s)
                """,
                (
                    row["default_branch_id"],
                    row["user_id"],
                    "Perpanjangan Otomatis" if auto else "Membership Segera Berakhir",
                    (
                        f"Membership {row['package_name']} berakhir {expiry_str} dan akan diperpanjang "
                        f"otomatis. Tagihan {fmt_rp(_estimate_total(row['price'], settings))} terbit sehari "
                        "sebelumnya. Matikan Auto Renew di Home bila tidak ingin diperpanjang."
                    ) if auto else (
                        f"Membership {row['package_name']} Anda berakhir dalam {days_remaining} hari "
                        f"({expiry_str}). Perpanjang sekarang agar tetap bisa berlatih."
                    ),
                    json.dumps({
                        "action": "view_membership",
                        "kind": "membership_expiry",
                        "auto_renew": auto,
                        "membership_id": row["id"],
                        "days_remaining": days_remaining,
                        "date": str(today),
                    }),
                    datetime.now(),
                ),
            )
            conn.commit()
            result["notified"] += 1

            # Email "perpanjang sekarang" tidak relevan bila akan diperpanjang otomatis
            if row["member_email"] and not auto:
                try:
                    if send_membership_expiry_reminder(
                        to_email=row["member_email"],
                        username=row["member_name"],
                        expiry_date=row["end_date"].strftime("%d %B %Y"),
                        days_remaining=days_remaining,
                    ):
                        result["emailed"] += 1
                except Exception as e:  # email gagal tidak boleh menggagalkan job
                    logger.warning("Reminder email failed for membership #%s: %s", row["id"], e)

        logger.info("Expiry reminder job done — %s", result)
        return result
    except Exception as e:
        conn.rollback()
        logger.error("Error in job_send_expiry_reminders: %s", e, exc_info=True)
        result["error"] = str(e)
        return result
    finally:
        cursor.close()
        conn.close()


# ─────────────────────────────────────────────
# 2. TANDAI MEMBERSHIP EXPIRED
# ─────────────────────────────────────────────
def job_expire_memberships() -> dict:
    """
    - Duration-based: status 'active' dan end_date < hari ini -> 'expired'.
    - Visit-based (end_date NULL): status 'active' dan visit_remaining <= 0 -> 'expired'.
    Membership 'frozen' tidak di-expire di sini (ditangani auto-unfreeze lebih dulu).
    """
    today = date.today()
    result = {"expired_by_date": 0, "expired_by_visits": 0}
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            UPDATE member_memberships
            SET status = 'expired', updated_at = %s
            WHERE status = 'active'
              AND end_date IS NOT NULL
              AND end_date < %s
            """,
            (datetime.now(), today),
        )
        result["expired_by_date"] = cursor.rowcount

        cursor.execute(
            """
            UPDATE member_memberships
            SET status = 'expired', updated_at = %s
            WHERE status = 'active'
              AND end_date IS NULL
              AND visit_remaining IS NOT NULL
              AND visit_remaining <= 0
            """,
            (datetime.now(),),
        )
        result["expired_by_visits"] = cursor.rowcount
        conn.commit()

        logger.info("Expire memberships job done — %s", result)
        return result
    except Exception as e:
        conn.rollback()
        logger.error("Error in job_expire_memberships: %s", e, exc_info=True)
        result["error"] = str(e)
        return result
    finally:
        cursor.close()
        conn.close()


# ─────────────────────────────────────────────
# 3. AUTO-UNFREEZE
# ─────────────────────────────────────────────
def job_auto_unfreeze_memberships() -> dict:
    """
    Membership 'frozen' dengan frozen_until <= hari ini -> 'active', end_date
    diperpanjang sebanyak (frozen_until - frozen_at) hari. Membership antrian
    milik user yang sama digeser agar tidak overlap.
    """
    today = date.today()
    result = {"unfrozen": 0, "queued_shifted": 0}
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT * FROM member_memberships
            WHERE status = 'frozen' AND frozen_until IS NOT NULL AND frozen_until <= %s
            FOR UPDATE
            """,
            (today,),
        )
        rows = cursor.fetchall()
        for m in rows:
            res = unfreeze_membership_row(cursor, m, today)
            if res["updated"]:
                result["unfrozen"] += 1
                result["queued_shifted"] += res["shifted"]
                logger.info(
                    "Auto-unfreeze membership #%s: +%s hari, end_date baru %s",
                    m["id"], res["frozen_days"], res["new_end_date"],
                )
        conn.commit()
        logger.info("Auto-unfreeze job done — %s", result)
        return result
    except Exception as e:
        conn.rollback()
        logger.error("Error in job_auto_unfreeze_memberships: %s", e, exc_info=True)
        result["error"] = str(e)
        return result
    finally:
        cursor.close()
        conn.close()


# ─────────────────────────────────────────────
# 4. AUTO-RENEW -> TRANSAKSI PENDING
# ─────────────────────────────────────────────
def _resolve_branch(cursor, membership: dict):
    """Cabang untuk transaksi renew: cabang transaksi asal -> default_branch user -> check-in terakhir -> cabang aktif pertama."""
    if membership.get("orig_branch_id"):
        return membership["orig_branch_id"]
    if membership.get("default_branch_id"):
        return membership["default_branch_id"]
    cursor.execute(
        "SELECT branch_id FROM member_checkins WHERE user_id = %s ORDER BY checkin_time DESC LIMIT 1",
        (membership["user_id"],),
    )
    row = cursor.fetchone()
    if row:
        return row["branch_id"]
    cursor.execute("SELECT id FROM branches WHERE is_active = 1 ORDER BY id LIMIT 1")
    row = cursor.fetchone()
    return row["id"] if row else None


def job_auto_renew_memberships() -> dict:
    """
    Membership auto_renew = 1 yang berakhir besok/hari ini (atau sudah berakhir dalam
    `subscription_retry_days` hari terakhir untuk retry) -> buat TRANSAKSI PENDING
    untuk paket yang sama (member harus bayar; membership dibuat saat transaksi
    di-approve, dengan aturan extend).

    Idempotent / retry:
      - dilewati jika sudah ada transaksi auto-renew untuk membership tsb yang
        masih 'pending' atau sudah 'paid';
      - dilewati jika user sudah punya membership lain yang berakhir setelahnya
        (sudah perpanjang manual) atau transaksi pending lain untuk paket yang sama;
      - jika percobaan sebelumnya gagal/kedaluwarsa, dicoba lagi selama masih dalam
        jendela retry dan jumlah percobaan <= 1 + subscription_retry_count.
    Paket harian (duration_days < 7) dan visit-based tidak di-auto-renew.
    """
    today = date.today()
    result = {"eligible": 0, "created": 0, "skipped": 0}
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        settings = _get_settings(cursor, [
            "tax_enabled", "tax_percentage", "service_charge_enabled", "service_charge_percentage",
            "subscription_retry_days", "subscription_retry_count",
        ])
        tax_enabled = settings.get("tax_enabled", "false") == "true"
        tax_percentage = float(settings.get("tax_percentage", "0") or 0)
        sc_enabled = settings.get("service_charge_enabled", "false") == "true"
        sc_percentage = float(settings.get("service_charge_percentage", "0") or 0)
        retry_days = max(0, _int_setting(settings, "subscription_retry_days", 3))
        retry_count = max(0, _int_setting(settings, "subscription_retry_count", 3))

        cursor.execute(
            """
            SELECT mm.id, mm.user_id, mm.package_id, mm.end_date, mm.transaction_id,
                   mp.name AS package_name, mp.package_type, mp.duration_days, mp.visit_quota,
                   mp.class_quota, mp.price, mp.is_active AS package_active,
                   u.name AS member_name, u.email AS member_email, u.default_branch_id,
                   t.branch_id AS orig_branch_id, t.payment_method AS orig_payment_method
            FROM member_memberships mm
            JOIN membership_packages mp ON mp.id = mm.package_id
            JOIN users u ON u.id = mm.user_id AND u.is_active = 1
            LEFT JOIN transactions t ON t.id = mm.transaction_id
            WHERE mm.auto_renew = 1
              AND mm.status IN ('active', 'expired')
              AND mm.end_date IS NOT NULL
              AND mm.end_date BETWEEN %s AND %s
              AND mp.duration_days IS NOT NULL
              AND mp.duration_days >= 7
            """,
            (today - timedelta(days=retry_days), today + timedelta(days=1)),
        )
        rows = cursor.fetchall()
        result["eligible"] = len(rows)

        for m in rows:
            marker = f"{AUTO_RENEW_MARKER}{m['id']} "
            # Lock user's transactions rows we inspect to avoid double-insert on concurrent runs
            cursor.execute(
                """
                SELECT * FROM transactions
                WHERE user_id = %s AND notes LIKE %s
                FOR UPDATE
                """,
                (m["user_id"], marker + "%"),
            )
            attempts = cursor.fetchall()
            if any(a["payment_status"] in ("pending", "paid", "partial") for a in attempts):
                result["skipped"] += 1
                continue
            # Member membatalkan / admin menolak tagihan auto-renew -> jangan dicoba lagi
            if any(a.get("failure_type") in ("cancelled", "rejected") for a in attempts):
                result["skipped"] += 1
                continue
            if len(attempts) >= 1 + retry_count:
                result["skipped"] += 1
                continue
            if not m["package_active"]:
                result["skipped"] += 1
                continue

            # Sudah diperpanjang manual (membership lain berakhir setelah ini)?
            cursor.execute(
                """
                SELECT id FROM member_memberships
                WHERE user_id = %s AND id <> %s AND status IN ('active', 'frozen')
                  AND end_date IS NOT NULL AND end_date > %s
                LIMIT 1
                """,
                (m["user_id"], m["id"], m["end_date"]),
            )
            if cursor.fetchone():
                result["skipped"] += 1
                continue

            # Ada transaksi pending lain untuk paket membership yang sama?
            cursor.execute(
                """
                SELECT t.id FROM transactions t
                JOIN transaction_items ti ON ti.transaction_id = t.id
                WHERE t.user_id = %s AND t.payment_status = 'pending'
                  AND ti.item_type = 'membership' AND ti.item_id = %s
                LIMIT 1
                """,
                (m["user_id"], m["package_id"]),
            )
            if cursor.fetchone():
                result["skipped"] += 1
                continue

            branch_id = _resolve_branch(cursor, m)
            if not branch_id:
                result["skipped"] += 1
                logger.warning("Auto-renew membership #%s skipped: no branch", m["id"])
                continue
            cursor.execute("SELECT code FROM branches WHERE id = %s", (branch_id,))
            branch_row = cursor.fetchone()
            branch_code = branch_row["code"] if branch_row else ""

            # Pricing — sama dengan member checkout (tanpa promo/voucher)
            # Pajak & service dibulatkan ke rupiah utuh (sama dengan price_cart)
            subtotal = float(m["price"])
            tax_amount = float(round(subtotal * tax_percentage / 100)) if tax_enabled else 0.0
            sc_amount = float(round(subtotal * sc_percentage / 100)) if sc_enabled else 0.0
            grand_total = subtotal + tax_amount + sc_amount

            transaction_code = next_transaction_code(cursor, branch_code)
            attempt_no = len(attempts) + 1
            notes = f"{marker}(percobaan {attempt_no}) — menunggu pembayaran member (auto_renew=True)"

            cursor.execute(
                """
                INSERT INTO transactions
                (transaction_code, branch_id, user_id, staff_id, customer_name,
                 subtotal, discount_type, discount_value, discount_amount, subtotal_after_discount,
                 tax_percentage, tax_amount, service_charge_percentage, service_charge_amount,
                 grand_total, payment_method, payment_status, paid_amount, paid_at,
                 promo_ids, promo_discount, voucher_codes, voucher_discount, notes, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    transaction_code, branch_id, m["user_id"], None, None,
                    subtotal, None, 0, 0, subtotal,
                    tax_percentage if tax_enabled else 0, tax_amount,
                    sc_percentage if sc_enabled else 0, sc_amount,
                    grand_total, m["orig_payment_method"], "pending", 0, None,
                    None, 0, None, 0, notes, datetime.now(),
                ),
            )
            transaction_id = cursor.lastrowid

            metadata = {
                "details": {
                    "id": m["package_id"],
                    "name": m["package_name"],
                    "package_type": m["package_type"],
                    "duration_days": m["duration_days"],
                    "visit_quota": m["visit_quota"],
                    "class_quota": m["class_quota"],
                },
                "auto_renew": True,
                "renew_from_membership_id": m["id"],
            }
            cursor.execute(
                """
                INSERT INTO transaction_items
                (transaction_id, item_type, item_id, item_name, quantity, unit_price,
                 discount_type, discount_value, discount_amount, subtotal,
                 trx_discount_amount, promo_discount_amount, voucher_discount_amount, net_amount,
                 metadata, created_at)
                VALUES (%s, 'membership', %s, %s, 1, %s, NULL, 0, 0, %s, 0, 0, 0, %s, %s, %s)
                """,
                (transaction_id, m["package_id"], m["package_name"], subtotal, subtotal, subtotal,
                 json.dumps(metadata), datetime.now()),
            )

            cursor.execute(
                """
                INSERT INTO notifications (branch_id, user_id, type, title, message, data, created_at)
                VALUES (%s, %s, 'billing', %s, %s, %s, %s)
                """,
                (
                    branch_id, m["user_id"], "Perpanjangan Otomatis Membership",
                    f"Tagihan perpanjangan {m['package_name']} sebesar "
                    f"Rp {int(grand_total):,}".replace(",", ".")
                    + " telah dibuat. Silakan lakukan pembayaran dalam 24 jam.",
                    json.dumps({"action": "view_transaction", "kind": "membership_auto_renew",
                                "transaction_id": transaction_id, "membership_id": m["id"]}),
                    datetime.now(),
                ),
            )
            conn.commit()
            result["created"] += 1
            logger.info("Auto-renew: pending transaction #%s for membership #%s", transaction_id, m["id"])

            if m["member_email"]:
                try:
                    _send_auto_renew_notification(m["member_email"], m["member_name"], m["package_name"], grand_total)
                except Exception as e:
                    logger.warning("Auto-renew email failed for membership #%s: %s", m["id"], e)

        conn.commit()
        logger.info("Auto-renew job done — %s", result)
        return result
    except Exception as e:
        conn.rollback()
        logger.error("Error in job_auto_renew_memberships: %s", e, exc_info=True)
        result["error"] = str(e)
        return result
    finally:
        cursor.close()
        conn.close()


def _send_auto_renew_notification(to_email: str, username: str, package_name: str, price) -> bool:
    """Kirim email bahwa tagihan auto-renew sudah dibuat (menunggu pembayaran)."""
    from app.utils.email import send_email

    price_formatted = f"Rp {int(price):,}".replace(",", ".")
    subject = "Membership Auto-Renew — Menunggu Pembayaran | Moolai Gym"

    body = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <style>
            body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
            .container {{ max-width: 600px; margin: 0 auto; padding: 20px; background-color: #f9f9f9; border-radius: 10px; }}
            .header {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 20px; text-align: center; border-radius: 10px 10px 0 0; }}
            .content {{ background-color: white; padding: 30px; border-radius: 0 0 10px 10px; }}
            .info-box {{ background-color: #e8f5e9; border: 1px solid #4caf50; padding: 15px; border-radius: 5px; margin: 20px 0; }}
            .footer {{ text-align: center; margin-top: 20px; font-size: 12px; color: #666; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>Auto-Renew Membership</h1>
            </div>
            <div class="content">
                <p>Halo <strong>{username}</strong>,</p>
                <p>Tagihan perpanjangan otomatis membership Anda telah dibuat. Berikut detailnya:</p>
                <div class="info-box">
                    <p><strong>Paket:</strong> {package_name}</p>
                    <p><strong>Biaya:</strong> {price_formatted}</p>
                    <p><strong>Status:</strong> Menunggu Pembayaran</p>
                </div>
                <p>Silakan lakukan pembayaran melalui aplikasi dalam 24 jam. Membership baru akan aktif
                   setelah pembayaran disetujui dan dimulai sehari setelah membership Anda saat ini berakhir.</p>
                <p>Jika Anda ingin membatalkan auto-renew, Anda bisa menonaktifkannya melalui aplikasi.</p>
                <p>Salam sehat,<br><strong>Tim Moolai Gym</strong></p>
                <div class="footer">
                    <p>&copy; Moolai Gym. All rights reserved.</p>
                </div>
            </div>
        </div>
    </body>
    </html>
    """

    return send_email(to_email, subject, body)
