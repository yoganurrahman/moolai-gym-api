"""
Bayar transaksi pending online lewat Midtrans Snap (pola TRAVEL visa_gateway:
satu sesi per percobaan, lunas idempoten).

Alur: member membuka sesi (POST /api/member/transactions/{id}/midtrans) → Snap
di browser → Midtrans memberi tahu lewat webhook (/api/webhooks/midtrans) dan
aplikasi menanyakan status (POST .../midtrans/check). Keduanya lewat [apply_status]:
- lunas: metode bayar transaksi = 'qris' (QRIS / VA / CC / Lainnya → akun
  Midtrans di Keuangan) lalu _complete_payment (jalur sama dengan approve:
  item aktif, stok, promo/voucher, poin, Keuangan); sesi lain dihentikan;
- dana masuk tapi transaksi tidak bisa menerimanya (batal / kedaluwarsa / sudah
  lunas / jumlah beda) → sesi 'needs_refund', kasir/admin diberi tahu;
- gagal / kedaluwarsa → sesi ditutup, member bisa membuka sesi baru.
Urutan kunci: baris transaksi → sesi (sama di semua jalur).
"""
import logging
import math
import time
from datetime import datetime, timedelta

from fastapi import HTTPException, status as http

from app.services import midtrans as mt
from app.services.notify import fmt_rp, notify, notify_staff

logger = logging.getLogger(__name__)

PURPOSE = "transaction"


def _err(code: int, error_code: str, message: str) -> HTTPException:
    return HTTPException(status_code=code, detail={"error_code": error_code, "message": message})


def _from_mt(e: mt.MidtransError) -> HTTPException:
    return _err(e.status if e.status < 500 else 502, e.code, e.message)


def available(cursor) -> bool:
    return mt.is_ready(mt.read_settings(cursor))


def _lock_transaction(cursor, transaction_id: int) -> dict:
    cursor.execute("SELECT * FROM transactions WHERE id = %s FOR UPDATE", (transaction_id,))
    t = cursor.fetchone()
    if not t:
        raise _err(http.HTTP_404_NOT_FOUND, "TRANSACTION_NOT_FOUND", "Transaksi tidak ditemukan")
    return t


def void_pending(cursor, transaction_id: int, new_status: str = "cancelled", keep: int = None) -> list:
    """Tutup sesi yang masih menunggu (diganti sesi baru / transaksi batal).
    Hasil: order_id Midtrans untuk di-expire setelah commit."""
    cursor.execute(
        """
        SELECT id, gateway_order_id FROM payment_gateway_sessions
        WHERE purpose = %s AND reference_id = %s AND status = 'pending' FOR UPDATE
        """,
        (PURPOSE, transaction_id),
    )
    rows = [r for r in cursor.fetchall() if r["id"] != keep]
    for r in rows:
        cursor.execute("UPDATE payment_gateway_sessions SET status = %s WHERE id = %s", (new_status, r["id"]))
    return [r["gateway_order_id"] for r in rows]


def expire_after_commit(gateway_order_ids: list) -> None:
    """Hentikan sesi lama di Midtrans setelah transaksi DB tersimpan (gagal diabaikan)."""
    if not gateway_order_ids:
        return
    from app.db import get_db_connection

    conn = get_db_connection()
    try:
        cfg = mt.read_settings(conn.cursor(dictionary=True))
    finally:
        conn.close()
    for gid in gateway_order_ids:
        mt.expire(cfg, gid)


def start(cursor, transaction_id: int, user_id: int, staff: bool = False) -> tuple:
    """Buka sesi Snap untuk transaksi pending. Member: hanya transaksinya sendiri.
    staff=True: kasir CMS (termasuk pelanggan walk-in tanpa akun; akses cabang
    dicek pemanggil). Hasil: (data untuk aplikasi, sesi lama yang perlu
    di-expire setelah commit)."""
    from app.tasks.nightly_jobs import PENDING_TRANSACTION_TTL_HOURS

    cfg = mt.read_settings(cursor)
    if not mt.is_ready(cfg):
        raise _err(400, "MIDTRANS_NOT_CONFIGURED", "Pembayaran online belum diaktifkan")
    t = _lock_transaction(cursor, transaction_id)
    if not staff and t["user_id"] != user_id:
        raise _err(http.HTTP_404_NOT_FOUND, "TRANSACTION_NOT_FOUND", "Transaksi tidak ditemukan")
    if t["payment_status"] != "pending":
        raise _err(400, "TRANSACTION_NOT_PENDING",
                   "Transaksi ini sudah dibayar" if t["payment_status"] == "paid" else "Transaksi sudah dibatalkan")
    if t.get("payment_submitted_at") or t.get("payment_proof"):
        raise _err(400, "PAYMENT_WAITING", "Bukti bayar sudah dikirim dan menunggu verifikasi kasir")
    amount = int(math.ceil(float(t["grand_total"] or 0)))
    if amount <= 0:
        raise _err(400, "NOTHING_TO_PAY", "Tidak ada tagihan yang perlu dibayar")
    deadline = t["created_at"] + timedelta(hours=PENDING_TRANSACTION_TTL_HOURS)
    minutes = int((deadline - datetime.now()).total_seconds() // 60)
    if minutes < 5:
        raise _err(400, "PAY_DEADLINE", "Batas waktu bayar transaksi ini sudah habis")

    stale = void_pending(cursor, transaction_id)
    # Data pelanggan: akun member, atau isian walk-in di kasir
    u = {}
    if t["user_id"]:
        cursor.execute("SELECT name, email, phone FROM users WHERE id = %s", (t["user_id"],))
        u = cursor.fetchone() or {}
    u = {"name": u.get("name") or t.get("customer_name"), "email": u.get("email") or t.get("customer_email"),
         "phone": u.get("phone") or t.get("customer_phone")}
    first, _, last = (u.get("name") or "Pelanggan").strip().partition(" ")
    customer = {"first_name": first[:50], "last_name": last[:50]}
    if u.get("email"):
        customer["email"] = u["email"]
    if u.get("phone"):
        customer["phone"] = str(u["phone"])
    # Unik per percobaan (milidetik); maks. 50 karakter Midtrans
    gateway_order_id = f"{t['transaction_code']}-{time.time_ns() // 1_000_000}"[:50]
    try:
        snap = mt.create_snap(
            cfg, order_id=gateway_order_id, amount=amount, item_name=f"Pembelian {t['transaction_code']}",
            customer=customer, expiry_minutes=minutes, custom=(transaction_id, t["transaction_code"], PURPOSE),
        )
    except mt.MidtransError as e:
        raise _from_mt(e) from e
    cursor.execute(
        """
        INSERT INTO payment_gateway_sessions (purpose, reference_id, gateway, gateway_order_id, amount,
                                              snap_token, redirect_url, expires_at, created_by, created_at)
        VALUES (%s, %s, 'midtrans', %s, %s, %s, %s, %s, %s, %s)
        """,
        (PURPOSE, transaction_id, gateway_order_id, amount, snap["token"], snap["redirect_url"], deadline,
         user_id, datetime.now()),
    )
    return {
        "session_id": cursor.lastrowid, "transaction_id": transaction_id, "gateway_order_id": gateway_order_id,
        "amount": amount, "token": snap["token"], "redirect_url": snap["redirect_url"],
        "client_key": cfg["client_key"], "is_production": cfg["is_production"],
        **({} if cfg["is_production"] else {"simulator_url": mt.SIMULATOR}),
    }, stale


def apply_status(cursor, session_id: int, status: dict) -> tuple:
    """Terapkan status Midtrans ke satu sesi (idempoten). Hasil: (paid | needs_refund |
    failed | pending | duplicate, sesi lain yang perlu di-expire setelah commit)."""
    from app.routers.cms.transactions import _complete_payment

    cursor.execute("SELECT reference_id FROM payment_gateway_sessions WHERE id = %s", (session_id,))
    ref = cursor.fetchone()
    if not ref:
        return "pending", []
    t = _lock_transaction(cursor, ref["reference_id"])
    cursor.execute("SELECT * FROM payment_gateway_sessions WHERE id = %s FOR UPDATE", (session_id,))
    s = cursor.fetchone()
    if s["status"] in ("paid", "needs_refund"):
        return "duplicate", []
    result = mt.outcome(status)
    common = (status.get("payment_type"), status.get("transaction_id"), status.get("transaction_status"))
    if result == "pending":
        cursor.execute(
            """
            UPDATE payment_gateway_sessions SET payment_type = COALESCE(%s, payment_type),
                   gateway_transaction_id = COALESCE(%s, gateway_transaction_id),
                   gateway_status = COALESCE(%s, gateway_status)
            WHERE id = %s
            """,
            (*common, session_id),
        )
        return "pending", []
    if result == "failed":
        cursor.execute(
            """
            UPDATE payment_gateway_sessions SET status = %s, payment_type = COALESCE(%s, payment_type),
                   gateway_transaction_id = COALESCE(%s, gateway_transaction_id), gateway_status = %s
            WHERE id = %s AND status IN ('pending', 'cancelled')
            """,
            ("expired" if status.get("transaction_status") == "expire" else "failed", *common, session_id),
        )
        return "failed", []

    # Lunas di Midtrans
    gross = float(status.get("gross_amount") or 0)
    method_label = mt.METHOD_LABEL.get(status.get("payment_type") or "", "Midtrans")
    problem = None
    if t["payment_status"] != "pending":
        problem = "transaksi sudah " + ("lunas" if t["payment_status"] in ("paid", "refunded") else "dibatalkan")
    elif s["status"] == "cancelled" and t.get("payment_submitted_at"):
        # Sesi dihentikan karena member beralih ke bayar manual & sudah submit
        problem = "member sudah beralih ke bayar manual (menunggu verifikasi kasir)"
    elif abs(gross - float(s["amount"])) > 1 or gross + 1 < float(t["grand_total"] or 0):
        problem = f"jumlah {fmt_rp(gross)} tidak sesuai tagihan {fmt_rp(t['grand_total'])}"
    if problem:
        cursor.execute(
            """
            UPDATE payment_gateway_sessions SET status = 'needs_refund', paid_at = %s, payment_type = %s,
                   gateway_transaction_id = %s, gateway_status = %s, note = %s
            WHERE id = %s
            """,
            (datetime.now(), *common, f"Perlu refund: {problem}"[:255], session_id),
        )
        notify_staff(
            cursor, branch_id=t["branch_id"], permission="transaction.approve", ntype="warning",
            title="Dana Midtrans perlu dikembalikan",
            message=(f"{t['transaction_code']}: {fmt_rp(gross)} masuk lewat Midtrans, tetapi {problem}. "
                     "Kembalikan dana dari dashboard Midtrans."),
            data={"target": "transaction", "transaction_id": t["id"]},
        )
        return "needs_refund", []

    now = datetime.now()
    cursor.execute(
        """
        UPDATE transactions SET payment_method = %s, payment_submitted_at = %s,
               notes = CONCAT_WS('\\n', NULLIF(notes, ''), %s), updated_at = %s
        WHERE id = %s AND payment_status = 'pending'
        """,
        (mt.PAYMENT_OPTION_CODE, now, f"Dibayar online Midtrans ({method_label}) · {s['gateway_order_id']}",
         now, t["id"]),
    )
    t = _lock_transaction(cursor, t["id"])
    # Jalur sama dengan approve-payment: item aktif, stok, promo/voucher, poin, Keuangan
    _complete_payment(cursor, t, None)
    cursor.execute(
        """
        UPDATE payment_gateway_sessions SET status = 'paid', paid_at = %s, payment_type = %s,
               gateway_transaction_id = %s, gateway_status = %s
        WHERE id = %s
        """,
        (now, *common, session_id),
    )
    stale = void_pending(cursor, t["id"], keep=session_id)
    if t["user_id"]:  # walk-in kasir tidak punya akun
        notify(
            cursor, t["user_id"], ntype="success", branch_id=t["branch_id"],
            title="Pembayaran berhasil",
            message=(f"Pembayaran {fmt_rp(gross)} untuk {t['transaction_code']} lewat {method_label} "
                     "sudah diterima. Paket kamu sudah aktif."),
            data={"target": "transaction", "transaction_id": t["id"]},
        )
    return "paid", stale


def check(cursor, transaction_id: int) -> tuple:
    """Tanya Midtrans status sesi terbaru transaksi ini lalu terapkan (aplikasi setelah Snap ditutup)."""
    cfg = mt.read_settings(cursor)
    cursor.execute(
        """
        SELECT id, gateway_order_id, status FROM payment_gateway_sessions
        WHERE purpose = %s AND reference_id = %s ORDER BY id DESC LIMIT 1
        """,
        (PURPOSE, transaction_id),
    )
    s = cursor.fetchone()
    sandbox = {} if cfg["is_production"] else {"simulator_url": mt.SIMULATOR}
    if not s:
        return {"outcome": "none", **sandbox}, []
    if s["status"] != "pending":
        result, stale = {"paid": "paid", "needs_refund": "needs_refund"}.get(s["status"], "failed"), []
    else:
        try:
            st = mt.get_status(cfg, s["gateway_order_id"])
        except mt.MidtransError as e:
            raise _from_mt(e) from e
        result, stale = apply_status(cursor, s["id"], st) if st else ("pending", [])
        if sandbox:
            sandbox["simulator_url"] = mt.simulator_url(st)
    cursor.execute("SELECT payment_status FROM transactions WHERE id = %s", (transaction_id,))
    t = cursor.fetchone() or {}
    return {"outcome": "paid" if result == "duplicate" else result,
            "payment_status": t.get("payment_status"), **sandbox}, stale


def handle_notification(cursor, n: dict) -> tuple:
    """Webhook: cocokkan tanda tangan, pastikan ulang status ke Midtrans, lalu terapkan."""
    cfg = mt.read_settings(cursor)
    if not mt.verify_signature(cfg, n):
        return "invalid_signature", []
    cursor.execute("SELECT id FROM payment_gateway_sessions WHERE gateway_order_id = %s", (n.get("order_id"),))
    s = cursor.fetchone()
    if not s:
        return "unknown_order", []
    try:
        st = mt.get_status(cfg, n["order_id"]) or n
    except mt.MidtransError:
        st = n  # tanda tangan cocok: isi notifikasi bisa dipercaya bila Midtrans sedang tak terjangkau
    return apply_status(cursor, s["id"], st)


def latest_session(cursor, transaction_id: int):
    cursor.execute(
        """
        SELECT id, status, payment_type, gateway_status, amount, note, paid_at, created_at
        FROM payment_gateway_sessions WHERE purpose = %s AND reference_id = %s ORDER BY id DESC LIMIT 1
        """,
        (PURPOSE, transaction_id),
    )
    return cursor.fetchone()
