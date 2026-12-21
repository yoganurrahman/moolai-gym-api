"""
Poin & referral (1 poin = Rp1 potongan).

- Saldo = users.points_balance (cache) = SUM(remaining) lot di point_ledger.
- Baris ledger positif (earn / return / referral / adjust+) adalah lot dengan
  tanggal hangus; pemakaian (redeem / clawback / adjust-) memotong lot FIFO
  (yang paling cepat hangus lebih dulu).
- Transaksi PENDING yang memakai poin = reservasi: poin yang bisa dipakai =
  saldo - poin transaksi pending lain. Poin baru dipotong saat lunas
  (on_payment_completed) sehingga reject / cancel / expire tidak perlu
  mengembalikan apa pun.
- Urutan kunci: users (pemilik poin) → lot point_ledger → referrals.
"""
import calendar
import logging
import secrets
from datetime import date, datetime, timedelta

from fastapi import HTTPException, status

from app.services.notify import notify

logger = logging.getLogger(__name__)

REFERRAL_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # tanpa 0/O/1/I

SETTINGS_DEFAULTS = {
    "points_enabled": True,
    "points_earn_percent": 1.0,
    "points_redeem_min": 1000,
    "points_redeem_max_percent": 50.0,
    "points_expiry_months": 12,
    "referral_enabled": True,
    "referral_referrer_points": 20000,
    "referral_referee_points": 10000,
    "referral_min_purchase": 150000,
    "referral_hold_days": 7,
    "referral_monthly_cap": 10,
}

TYPE_LABELS = {
    "earn": "Poin belanja",
    "redeem": "Dipakai belanja",
    "return": "Poin dikembalikan",
    "clawback": "Poin ditarik (refund)",
    "expire": "Poin hangus",
    "adjust": "Penyesuaian admin",
    "referral": "Bonus referral",
}


def _error(code: int, error_code: str, message: str) -> HTTPException:
    return HTTPException(status_code=code, detail={"error_code": error_code, "message": message})


def load_points_settings(cursor) -> dict:
    keys = list(SETTINGS_DEFAULTS)
    cursor.execute(
        f"SELECT `key`, `value` FROM settings WHERE `key` IN ({','.join(['%s'] * len(keys))})", keys
    )
    raw = {r["key"]: r["value"] for r in cursor.fetchall()}
    out = {}
    for key, default in SETTINGS_DEFAULTS.items():
        value = raw.get(key)
        try:
            if value is None:
                out[key] = default
            elif isinstance(default, bool):
                out[key] = str(value).strip().lower() in ("1", "true", "yes", "on")
            elif isinstance(default, float):
                out[key] = max(0.0, float(value))
            else:
                out[key] = max(0, int(float(value)))
        except (TypeError, ValueError):
            out[key] = default
    out["points_redeem_max_percent"] = min(100.0, out["points_redeem_max_percent"])
    return out


def add_months(day: date, months: int) -> date:
    m = day.month - 1 + months
    y, m = day.year + m // 12, m % 12 + 1
    return date(y, m, min(day.day, calendar.monthrange(y, m)[1]))


def lot_expiry(settings: dict, today: date = None):
    months = settings["points_expiry_months"]
    return add_months(today or date.today(), months) if months > 0 else None


def lock_user(cursor, user_id: int) -> int:
    cursor.execute("SELECT points_balance FROM users WHERE id = %s FOR UPDATE", (user_id,))
    row = cursor.fetchone()
    if not row:
        raise _error(status.HTTP_404_NOT_FOUND, "MEMBER_NOT_FOUND", "Member tidak ditemukan")
    return int(row["points_balance"] or 0)


def reserved_points(cursor, user_id: int, exclude_transaction_id: int = None) -> int:
    sql = "SELECT COALESCE(SUM(points_used), 0) AS n FROM transactions WHERE user_id = %s AND payment_status = 'pending'"
    params = [user_id]
    if exclude_transaction_id:
        sql += " AND id <> %s"
        params.append(exclude_transaction_id)
    cursor.execute(sql, params)
    return int(cursor.fetchone()["n"] or 0)


def points_summary(cursor, user_id: int) -> dict:
    """Saldo, poin tertahan (transaksi pending), & poin yang segera hangus."""
    cursor.execute("SELECT points_balance FROM users WHERE id = %s", (user_id,))
    row = cursor.fetchone()
    balance = int(row["points_balance"] or 0) if row else 0
    reserved = reserved_points(cursor, user_id)
    cursor.execute(
        """
        SELECT expires_at, SUM(remaining) AS n FROM point_ledger
        WHERE user_id = %s AND remaining > 0 AND expires_at IS NOT NULL
        GROUP BY expires_at ORDER BY expires_at LIMIT 1
        """,
        (user_id,),
    )
    nxt = cursor.fetchone()
    return {
        "balance": balance,
        "reserved": reserved,
        "available": max(0, balance - reserved),
        "next_expiry_date": nxt["expires_at"].isoformat() if nxt else None,
        "next_expiry_points": int(nxt["n"]) if nxt else 0,
    }


# ─────────────────────────────────────────────
# Mutasi ledger
# ─────────────────────────────────────────────

def _insert(cursor, user_id, ptype, delta, balance_after, *, remaining=0, expires_at=None,
            transaction_id=None, referral_id=None, note=None, created_by=None) -> int:
    cursor.execute(
        """
        INSERT INTO point_ledger (user_id, type, delta, balance_after, remaining, expires_at,
                                  transaction_id, referral_id, note, created_by, created_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (user_id, ptype, delta, balance_after, remaining, expires_at, transaction_id, referral_id,
         (note or None) and note[:255], created_by, datetime.now()),
    )
    ledger_id = cursor.lastrowid
    cursor.execute("UPDATE users SET points_balance = %s WHERE id = %s", (balance_after, user_id))
    # Keuangan: beban program poin ↔ kewajiban poin (redeem/return ikut entri penjualan)
    from app.services import finance
    finance.safe_sync(cursor, finance.sync_point_row, ledger_id)
    return ledger_id


def credit(cursor, user_id: int, amount: int, ptype: str, *, settings=None, expires_at="auto", **kw) -> int:
    """Tambah lot poin. User HARUS sudah dikunci (lock_user) oleh pemanggil."""
    amount = int(amount)
    if amount <= 0:
        return 0
    if expires_at == "auto":
        expires_at = lot_expiry(settings or load_points_settings(cursor))
    balance = lock_user(cursor, user_id)
    _insert(cursor, user_id, ptype, amount, balance + amount, remaining=amount, expires_at=expires_at, **kw)
    return amount


def debit(cursor, user_id: int, amount: int, ptype: str, *, allow_partial=False, **kw) -> int:
    """Kurangi poin dari lot FIFO (paling cepat hangus dulu). allow_partial=False
    → error bila saldo kurang; True → potong sebanyak yang ada. Returns jumlah terpotong."""
    amount = int(amount)
    if amount <= 0:
        return 0
    balance = lock_user(cursor, user_id)
    cursor.execute(
        """
        SELECT id, remaining FROM point_ledger
        WHERE user_id = %s AND remaining > 0
        ORDER BY expires_at IS NULL, expires_at, id
        FOR UPDATE
        """,
        (user_id,),
    )
    lots = cursor.fetchall()
    have = sum(int(r["remaining"]) for r in lots)
    if have < amount:
        if not allow_partial:
            raise _error(status.HTTP_409_CONFLICT, "POINTS_INSUFFICIENT",
                         f"Poin tidak cukup (saldo {have:,}, dibutuhkan {amount:,})".replace(",", "."))
        amount = have
    if amount <= 0:
        return 0
    left = amount
    for lot in lots:
        if left <= 0:
            break
        take = min(left, int(lot["remaining"]))
        cursor.execute("UPDATE point_ledger SET remaining = remaining - %s WHERE id = %s", (take, lot["id"]))
        left -= take
    _insert(cursor, user_id, ptype, -amount, max(0, balance - amount), **kw)
    return amount


# ─────────────────────────────────────────────
# Checkout: berapa poin yang dipakai
# ─────────────────────────────────────────────

def quote_points(cursor, user_id, base_amount: float, use_points: bool, exclude_transaction_id: int = None) -> dict:
    """Poin yang bisa / akan dipakai untuk belanja senilai base_amount (sebelum pajak)."""
    out = {"enabled": False, "available": 0, "max_usable": 0, "min_redeem": 0, "used": 0, "message": None}
    if not user_id:
        return out
    s = load_points_settings(cursor)
    if not s["points_enabled"]:
        return out
    cursor.execute("SELECT points_balance FROM users WHERE id = %s", (user_id,))
    row = cursor.fetchone()
    balance = int(row["points_balance"] or 0) if row else 0
    available = max(0, balance - reserved_points(cursor, user_id, exclude_transaction_id))
    cap = int(float(base_amount or 0) * s["points_redeem_max_percent"] / 100)
    max_usable = min(available, cap)
    out.update({"enabled": True, "available": available, "max_usable": max_usable, "min_redeem": s["points_redeem_min"]})
    if use_points:
        if available <= 0:
            out["message"] = ("Poin kamu sedang dipakai transaksi yang belum dibayar" if balance > 0
                              else "Kamu belum punya poin")
        elif max_usable < s["points_redeem_min"]:
            out["message"] = (f"Minimal pakai {s['points_redeem_min']:,} poin".replace(",", ".")
                              if available < s["points_redeem_min"]
                              else "Total belanja terlalu kecil untuk memakai poin")
        else:
            out["used"] = max_usable
    return out


# ─────────────────────────────────────────────
# Lunas & refund
# ─────────────────────────────────────────────

def on_payment_completed(cursor, transaction: dict) -> dict:
    """Dipanggil _complete_payment (baris transaksi sudah dikunci). Potong poin
    yang dipakai, beri poin belanja, & cek kualifikasi referral."""
    user_id = transaction.get("user_id")
    if not user_id:
        return {}
    s = load_points_settings(cursor)
    tid = transaction["id"]
    code = transaction.get("transaction_code")
    lock_user(cursor, user_id)

    used = int(transaction.get("points_used") or 0)
    if used:
        debit(cursor, user_id, used, "redeem", transaction_id=tid, note=f"Potongan transaksi {code}")

    earned = 0
    if s["points_enabled"] and s["points_earn_percent"] > 0:
        base = float(transaction.get("subtotal_after_discount") or 0)
        earned = int(base * s["points_earn_percent"] / 100)
        if earned > 0:
            credit(cursor, user_id, earned, "earn", settings=s, transaction_id=tid, note=f"Belanja {code}")
            cursor.execute("UPDATE transactions SET points_earned = %s WHERE id = %s", (earned, tid))

    _qualify_referral(cursor, transaction, s)
    return {"used": used, "earned": earned}


def on_refund(cursor, transaction: dict, refund_amount: float, paid_amount: float, actor_id=None) -> dict:
    """Refund (penuh / sebagian, proporsional): kembalikan poin yang dipakai,
    tarik poin belanja yang didapat, batalkan referral yang belum cair."""
    user_id = transaction.get("user_id")
    if not user_id:
        return {}
    ratio = 1.0 if not paid_amount else min(1.0, max(0.0, float(refund_amount) / float(paid_amount)))
    tid = transaction["id"]
    code = transaction.get("transaction_code")
    lock_user(cursor, user_id)

    returned = int(round(int(transaction.get("points_used") or 0) * ratio))
    if returned:
        credit(cursor, user_id, returned, "return", transaction_id=tid, created_by=actor_id,
               note=f"Refund transaksi {code}")
    clawed = int(round(int(transaction.get("points_earned") or 0) * ratio))
    if clawed:
        clawed = debit(cursor, user_id, clawed, "clawback", allow_partial=True, transaction_id=tid,
                       created_by=actor_id, note=f"Refund transaksi {code}")

    cursor.execute(
        """
        UPDATE referrals SET status = 'void', void_reason = %s
        WHERE transaction_id = %s AND status = 'qualified'
        """,
        (f"Transaksi {code} di-refund"[:255], tid),
    )
    return {"returned": returned, "clawed_back": clawed, "referral_voided": cursor.rowcount}


def adjust(cursor, user_id: int, delta: int, reason: str, actor_id: int) -> dict:
    lock_user(cursor, user_id)
    if delta > 0:
        credit(cursor, user_id, delta, "adjust", note=reason, created_by=actor_id)
    else:
        balance = lock_user(cursor, user_id)
        available = balance - reserved_points(cursor, user_id)
        if -delta > available:
            raise _error(status.HTTP_400_BAD_REQUEST, "POINTS_INSUFFICIENT",
                         f"Poin yang bisa dikurangi maksimal {max(0, available):,}".replace(",", "."))
        debit(cursor, user_id, -delta, "adjust", note=reason, created_by=actor_id)
    return {"balance": lock_user(cursor, user_id)}


# ─────────────────────────────────────────────
# Referral
# ─────────────────────────────────────────────

def ensure_referral_code(cursor, user_id: int) -> str:
    cursor.execute("SELECT name, referral_code FROM users WHERE id = %s", (user_id,))
    row = cursor.fetchone()
    if not row:
        raise _error(status.HTTP_404_NOT_FOUND, "MEMBER_NOT_FOUND", "Member tidak ditemukan")
    if row["referral_code"]:
        return row["referral_code"]
    prefix = "".join(ch for ch in (row["name"] or "").upper() if ch.isalpha())[:4] or "FIT"
    for _ in range(20):
        code = prefix + "".join(secrets.choice(REFERRAL_ALPHABET) for _ in range(4))
        cursor.execute("SELECT id FROM users WHERE referral_code = %s", (code,))
        if cursor.fetchone():
            continue
        cursor.execute(
            "UPDATE users SET referral_code = %s WHERE id = %s AND referral_code IS NULL", (code, user_id)
        )
        cursor.execute("SELECT referral_code FROM users WHERE id = %s", (user_id,))
        return cursor.fetchone()["referral_code"]
    raise _error(status.HTTP_500_INTERNAL_SERVER_ERROR, "REFERRAL_CODE_FAILED", "Gagal membuat kode referral")


def _norm_phone(p) -> str:
    digits = "".join(ch for ch in str(p or "") if ch.isdigit())
    if digits.startswith("62"):
        digits = "0" + digits[2:]
    return digits


def referral_eligibility(cursor, user_id: int):
    """None bila boleh memasukkan kode referral, selain itu alasan penolakan."""
    s = load_points_settings(cursor)
    if not s["referral_enabled"]:
        return "Program referral sedang tidak aktif"
    cursor.execute("SELECT id FROM referrals WHERE referee_id = %s", (user_id,))
    if cursor.fetchone():
        return "Kamu sudah memakai kode referral"
    cursor.execute(
        "SELECT COUNT(*) AS n FROM transactions WHERE user_id = %s AND payment_status IN ('paid', 'refunded')",
        (user_id,),
    )
    if cursor.fetchone()["n"]:
        return "Kode referral hanya untuk member yang belum pernah bertransaksi"
    return None


def apply_referral_code(cursor, user_id: int, code: str) -> dict:
    """Catat referral (status pending). Hadiah menyusul setelah pembelian pertama."""
    code = (code or "").strip().upper()
    if not code:
        raise _error(status.HTTP_400_BAD_REQUEST, "REFERRAL_CODE_REQUIRED", "Kode referral wajib diisi")
    reason = referral_eligibility(cursor, user_id)
    if reason:
        raise _error(status.HTTP_400_BAD_REQUEST, "REFERRAL_NOT_ELIGIBLE", reason)
    cursor.execute(
        "SELECT id, name, email, phone, IFNULL(is_active, 1) AS is_active FROM users WHERE referral_code = %s", (code,)
    )
    referrer = cursor.fetchone()
    if not referrer or not referrer["is_active"]:
        raise _error(status.HTTP_400_BAD_REQUEST, "REFERRAL_CODE_INVALID", "Kode referral tidak ditemukan")
    if referrer["id"] == user_id:
        raise _error(status.HTTP_400_BAD_REQUEST, "REFERRAL_SELF", "Tidak bisa memakai kode referral sendiri")
    cursor.execute("SELECT email, phone FROM users WHERE id = %s", (user_id,))
    me = cursor.fetchone()
    same_phone = _norm_phone(me["phone"]) and _norm_phone(me["phone"]) == _norm_phone(referrer["phone"])
    if same_phone or (me["email"] or "").lower() == (referrer["email"] or "").lower():
        raise _error(status.HTTP_400_BAD_REQUEST, "REFERRAL_SELF", "Tidak bisa memakai kode referral sendiri")
    cursor.execute(
        "INSERT INTO referrals (referrer_id, referee_id, code, status, created_at) VALUES (%s, %s, %s, 'pending', %s)",
        (referrer["id"], user_id, code, datetime.now()),
    )
    return {"referral_id": cursor.lastrowid, "referrer_name": referrer["name"]}


def _qualify_referral(cursor, transaction: dict, s: dict) -> None:
    if not s["referral_enabled"]:
        return
    cursor.execute(
        "SELECT * FROM referrals WHERE referee_id = %s AND status = 'pending' FOR UPDATE", (transaction["user_id"],)
    )
    ref = cursor.fetchone()
    if not ref or float(transaction.get("grand_total") or 0) < s["referral_min_purchase"]:
        return
    now = datetime.now()
    cursor.execute(
        """
        UPDATE referrals SET status = 'qualified', transaction_id = %s, qualified_at = %s, release_at = %s
        WHERE id = %s AND status = 'pending'
        """,
        (transaction["id"], now, now + timedelta(days=s["referral_hold_days"]), ref["id"]),
    )
    days = s["referral_hold_days"]
    notify(
        cursor, ref["referrer_id"], ntype="promo",
        title="Teman kamu sudah bergabung",
        message=(f"Referral kamu berhasil. Bonus poin cair dalam {days} hari." if days
                 else "Referral kamu berhasil. Bonus poin segera masuk."),
        data={"target": "points"},
    )


def release_referral(cursor, referral_id: int, s: dict = None) -> bool:
    """Cairkan hadiah referral yang sudah lewat masa tahan. Kunci: kedua user
    (urut id) → baris referral."""
    s = s or load_points_settings(cursor)
    cursor.execute("SELECT referrer_id, referee_id FROM referrals WHERE id = %s", (referral_id,))
    head = cursor.fetchone()
    if not head:
        return False
    for uid in sorted({head["referrer_id"], head["referee_id"]}):
        lock_user(cursor, uid)
    cursor.execute(
        "SELECT * FROM referrals WHERE id = %s AND status = 'qualified' AND release_at <= NOW() FOR UPDATE",
        (referral_id,),
    )
    ref = cursor.fetchone()
    if not ref:
        return False
    cursor.execute(
        """
        SELECT COUNT(*) AS n FROM referrals
        WHERE referrer_id = %s AND status = 'rewarded' AND referrer_points > 0
          AND rewarded_at >= DATE_FORMAT(NOW(), '%%Y-%%m-01')
        """,
        (ref["referrer_id"],),
    )
    capped = s["referral_monthly_cap"] and cursor.fetchone()["n"] >= s["referral_monthly_cap"]
    referrer_pts = 0 if capped else s["referral_referrer_points"]
    referee_pts = s["referral_referee_points"]
    cursor.execute("SELECT name FROM users WHERE id = %s", (ref["referee_id"],))
    referee_name = (cursor.fetchone() or {}).get("name") or "teman"
    cursor.execute("SELECT name FROM users WHERE id = %s", (ref["referrer_id"],))
    referrer_name = (cursor.fetchone() or {}).get("name") or "teman"

    if referrer_pts:
        credit(cursor, ref["referrer_id"], referrer_pts, "referral", settings=s, referral_id=ref["id"],
               note=f"Mengajak {referee_name}")
        notify(cursor, ref["referrer_id"], ntype="success", title="Bonus referral masuk",
               message=f"{referrer_pts:,} poin dari ajakan {referee_name} sudah masuk.".replace(",", "."),
               data={"target": "points"})
    if referee_pts:
        credit(cursor, ref["referee_id"], referee_pts, "referral", settings=s, referral_id=ref["id"],
               note=f"Diajak {referrer_name}")
        notify(cursor, ref["referee_id"], ntype="success", title="Bonus member baru",
               message=f"{referee_pts:,} poin selamat datang sudah masuk. Pakai untuk potongan belanja!".replace(",", "."),
               data={"target": "points"})
    cursor.execute(
        """
        UPDATE referrals SET status = 'rewarded', rewarded_at = %s, referrer_points = %s, referee_points = %s,
               void_reason = %s
        WHERE id = %s
        """,
        (datetime.now(), referrer_pts, referee_pts,
         "Batas hadiah bulanan pengajak tercapai" if capped else None, ref["id"]),
    )
    return True


# ─────────────────────────────────────────────
# Riwayat
# ─────────────────────────────────────────────

def ledger_rows(cursor, user_id: int, limit: int = 50, offset: int = 0):
    cursor.execute(
        """
        SELECT pl.id, pl.type, pl.delta, pl.balance_after, pl.remaining, pl.expires_at, pl.note,
               pl.transaction_id, t.transaction_code, pl.created_at, u.name AS created_by_name
        FROM point_ledger pl
        LEFT JOIN transactions t ON t.id = pl.transaction_id
        LEFT JOIN users u ON u.id = pl.created_by
        WHERE pl.user_id = %s
        ORDER BY pl.id DESC
        LIMIT %s OFFSET %s
        """,
        (user_id, limit, offset),
    )
    rows = cursor.fetchall()
    for r in rows:
        r["label"] = TYPE_LABELS.get(r["type"], r["type"])
    return rows


def referral_rows(cursor, referrer_id: int):
    cursor.execute(
        """
        SELECT r.id, r.status, r.created_at, r.qualified_at, r.release_at, r.rewarded_at,
               r.referrer_points, r.void_reason, u.name AS referee_name
        FROM referrals r JOIN users u ON u.id = r.referee_id
        WHERE r.referrer_id = %s ORDER BY r.id DESC LIMIT 100
        """,
        (referrer_id,),
    )
    return cursor.fetchall()

