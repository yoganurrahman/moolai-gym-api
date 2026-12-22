"""
Transactions Router - Checkout, History, Approve/Reject Payment
Hybrid transaction system for all item types
"""
import json
import logging
import math
import uuid
from datetime import datetime, date, timedelta
from typing import Optional, List

from fastapi import APIRouter, HTTPException, status, Depends, Query, Response
from pydantic import BaseModel, Field

from app.services.transaction_code import next_transaction_code
from app.services import finance
from app.services.points import quote_points, on_payment_completed as points_on_payment_completed, on_refund as points_on_refund
from app.db import get_db_connection
from app.services.notify import fmt_rp, notify
from app.middleware import verify_bearer_token, verify_pin_token, check_permission, has_permission, get_branch_id, require_branch_id, get_user_branch_scope
from app.utils.helpers import verify_password
from app.services.pt_service import cancel_pt_booking
from app.services.invoice_pdf import invoice_filename, load_invoice_data, render_invoice_pdf

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/transactions", tags=["CMS - Transactions"])


# ============== Request/Response Models ==============

class TransactionItem(BaseModel):
    item_type: str = Field(..., pattern=r"^(membership|class_pass|pt_package|product|rental|service)$")
    item_id: int
    quantity: int = Field(1, ge=1, le=1000)
    discount_type: Optional[str] = Field(None, pattern=r"^(percentage|fixed)$")
    discount_value: Optional[float] = Field(None, ge=0)
    trainer_id: Optional[int] = None  # Wajib untuk pt_package (kecuali paket terkunci ke 1 trainer)


class CheckoutRequest(BaseModel):
    items: List[TransactionItem]
    payment_method: str = Field(..., pattern=r"^[a-z0-9_]{2,30}$")  # kode payment_options
    user_id: Optional[int] = None  # Member ID (CMS staff checkout for registered member)
    customer_name: Optional[str] = None  # For walk-in customer
    customer_phone: Optional[str] = None
    customer_email: Optional[str] = None
    discount_type: Optional[str] = Field(None, pattern=r"^(percentage|fixed)$")
    discount_value: Optional[float] = Field(None, ge=0)
    promo_ids: Optional[List[int]] = None
    voucher_codes: Optional[List[str]] = None
    use_points: bool = False  # pakai poin member (maks. sesuai pengaturan)
    notes: Optional[str] = None
    # Wajib untuk payment_method == 'cash' (PIN kasir sendiri): transaksi tunai di
    # kasir langsung lunas & item langsung aktif. Non-tunai tetap pending (approve).
    pin: Optional[str] = None


class RefundRequest(BaseModel):
    pin: str = Field(..., min_length=1)
    reason: str = Field(..., min_length=1, max_length=255)  # wajib, tidak boleh kosong (dicek juga setelah strip)
    # Nominal yang dikembalikan. Kosong = penuh (paid_amount). Harus 0 < x <= paid_amount.
    refund_amount: Optional[float] = None


# ============== Helper Functions ==============

MAX_PIN_ATTEMPTS = 3
PIN_LOCKOUT_DURATION_MINUTES = 15


def verify_pin_inline(cursor, conn, user_id: int, pin: str):
    """Verify PIN inline for sensitive operations. Raises HTTPException on failure."""
    cursor.execute(
        "SELECT pin, has_pin, failed_pin_attempts, pin_locked_until FROM users WHERE id = %s",
        (user_id,),
    )
    user = cursor.fetchone()
    if not user or not user["has_pin"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error_code": "PIN_NOT_SET", "message": "PIN belum diatur"},
        )

    if user["pin_locked_until"] and datetime.now() < user["pin_locked_until"]:
        remaining = int((user["pin_locked_until"] - datetime.now()).total_seconds() / 60)
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail={"error_code": "PIN_LOCKED", "message": f"PIN terkunci. Coba lagi dalam {remaining} menit."},
        )

    if not verify_password(pin, user["pin"]):
        failed = (user["failed_pin_attempts"] or 0) + 1
        if failed >= MAX_PIN_ATTEMPTS:
            locked_until = datetime.now() + timedelta(minutes=PIN_LOCKOUT_DURATION_MINUTES)
            cursor.execute(
                "UPDATE users SET failed_pin_attempts = %s, pin_locked_until = %s WHERE id = %s",
                (failed, locked_until, user_id),
            )
            conn.commit()
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail={"error_code": "PIN_LOCKED", "message": f"Terlalu banyak percobaan. PIN terkunci selama {PIN_LOCKOUT_DURATION_MINUTES} menit."},
            )
        cursor.execute("UPDATE users SET failed_pin_attempts = %s WHERE id = %s", (failed, user_id))
        conn.commit()
        remaining = MAX_PIN_ATTEMPTS - failed
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error_code": "INVALID_PIN", "message": f"PIN salah. Sisa percobaan: {remaining}"},
        )

    # Reset failed attempts on success
    cursor.execute("UPDATE users SET failed_pin_attempts = 0, pin_locked_until = NULL WHERE id = %s", (user_id,))


def get_item_details(cursor, item_type: str, item_id: int, branch_id: int = None):
    """Get item details based on type"""
    if item_type == "membership":
        cursor.execute(
            "SELECT id, name, price, package_type, duration_days, visit_quota, class_quota FROM membership_packages WHERE id = %s AND is_active = 1",
            (item_id,),
        )
    elif item_type == "class_pass":
        cursor.execute(
            "SELECT id, name, price, class_count, valid_days FROM class_packages WHERE id = %s AND is_active = 1",
            (item_id,),
        )
    elif item_type == "pt_package":
        cursor.execute(
            "SELECT id, name, price, session_count, valid_days, trainer_id FROM pt_packages WHERE id = %s AND is_active = 1",
            (item_id,),
        )
    elif item_type in ("product", "rental"):
        if branch_id:
            cursor.execute(
                """
                SELECT p.id, p.name, p.price, bps.stock, p.is_rental
                FROM products p
                LEFT JOIN branch_product_stock bps ON bps.product_id = p.id AND bps.branch_id = %s
                WHERE p.id = %s AND p.is_active = 1
                """,
                (branch_id, item_id),
            )
        else:
            cursor.execute(
                "SELECT id, name, price, 0 AS stock, is_rental FROM products WHERE id = %s AND is_active = 1",
                (item_id,),
            )
    else:
        return None

    return cursor.fetchone()




# Mapping item_type di cart ke applicable_to di promo/voucher
ITEM_TYPE_TO_APPLICABLE = {
    "product": "product",
    "rental": "product",
    "membership": "membership",
    "pt_package": "pt",
    "class_pass": "class",
}

# Item paket — hanya untuk member terdaftar dan diaktifkan saat approve
PACKAGE_ITEM_TYPES = ("membership", "class_pass", "pt_package")

# Nilai yang dipakai untuk transaksi pending yang gagal (lihat migration
# 20261219_a_transactions.sql). payment_status selalu 'failed', jenisnya
# dibedakan lewat kolom failure_type.
FAILURE_REJECTED = "rejected"   # ditolak admin (reject-payment)
FAILURE_CANCELLED = "cancelled"  # dibatalkan member sendiri
FAILURE_EXPIRED = "expired"     # kedaluwarsa 24 jam (job domain F)


# Kolom uang per baris item (dikonversi Decimal → float di respons)
ITEM_MONEY_KEYS = (
    "unit_price", "discount_value", "discount_amount", "subtotal",
    "trx_discount_amount", "promo_discount_amount", "voucher_discount_amount", "points_discount_amount", "net_amount",
)


def _parse_json(value, default=None):
    if value is None or value == "":
        return default
    if isinstance(value, (list, dict)):
        return value
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return default


def filter_applicable_items(transaction_items, applicable_to, applicable_items_json):
    """Filter transaction items yang sesuai dengan applicable_to dan applicable_items.
    Returns list of matching items."""
    if applicable_to == "all" and not applicable_items_json:
        return transaction_items

    applicable_item_ids = _parse_json(applicable_items_json)
    if applicable_item_ids is not None and not isinstance(applicable_item_ids, list):
        applicable_item_ids = None
    if applicable_item_ids is not None:
        applicable_item_ids = {int(x) for x in applicable_item_ids if str(x).lstrip("-").isdigit()}

    matched = []
    for item in transaction_items:
        item_applicable = ITEM_TYPE_TO_APPLICABLE.get(item["item_type"], item["item_type"])

        # Check applicable_to
        if applicable_to != "all" and item_applicable != applicable_to:
            continue

        # Check applicable_items (specific IDs)
        if applicable_item_ids and int(item["item_id"]) not in applicable_item_ids:
            continue

        matched.append(item)

    return matched


def dedupe_promo_ids(promo_ids):
    """Hapus duplikat promo id (urutan dipertahankan)."""
    seen, out = set(), []
    for pid in promo_ids or []:
        try:
            pid = int(pid)
        except (TypeError, ValueError):
            continue
        if pid not in seen:
            seen.add(pid)
            out.append(pid)
    return out


def normalize_voucher_codes(codes):
    """Uppercase + trim + hapus duplikat kode voucher (urutan dipertahankan)."""
    seen, out = set(), []
    for c in codes or []:
        c = (c or "").strip().upper()
        if c and c not in seen:
            seen.add(c)
            out.append(c)
    return out


def count_pending_reservations(cursor, kind: str, value, user_id: int = None, exclude_transaction_id: int = None):
    """Jumlah transaksi PENDING yang sudah memakai promo/voucher ini.

    Transaksi pending dianggap "reservasi" kuota promo/voucher. Begitu statusnya
    berubah (paid → tercatat di discount_usages; failed/refunded → dilepas)
    reservasi otomatis hilang, jadi reject/cancel/expire tidak perlu melepas
    apa pun secara eksplisit.
    """
    col = "promo_ids" if kind == "promo" else "voucher_codes"
    sql = (
        f"SELECT COUNT(*) AS cnt FROM transactions WHERE payment_status = 'pending' "
        f"AND {col} IS NOT NULL AND JSON_VALID({col}) AND JSON_CONTAINS({col}, %s)"
    )
    params = [json.dumps(value)]
    if user_id:
        sql += " AND user_id = %s"
        params.append(user_id)
    if exclude_transaction_id:
        sql += " AND id <> %s"
        params.append(exclude_transaction_id)
    cursor.execute(sql, params)
    return cursor.fetchone()["cnt"]


def count_discount_usages(cursor, kind: str, discount_id: int, user_id: int, exclude_transaction_id: int = None):
    sql = "SELECT COUNT(*) AS cnt FROM discount_usages WHERE discount_type = %s AND discount_id = %s AND user_id = %s"
    params = [kind, discount_id, user_id]
    if exclude_transaction_id:
        sql += " AND (transaction_id IS NULL OR transaction_id <> %s)"
        params.append(exclude_transaction_id)
    cursor.execute(sql, params)
    return cursor.fetchone()["cnt"]


def _fmt_rp(value: float) -> str:
    return f"Rp {value:,.0f}".replace(",", ".")


def _compute_discount(dtype, discount_value, max_discount, applicable_subtotal, matched_items):
    if dtype == "percentage":
        d = applicable_subtotal * (float(discount_value or 0) / 100)
        if max_discount:
            d = min(d, float(max_discount))
    elif dtype == "free_item":
        cheapest = min(i["unit_price"] for i in matched_items) if matched_items else 0
        d = min(cheapest, applicable_subtotal)
    else:  # fixed
        d = min(float(discount_value or 0), applicable_subtotal)
    return max(0.0, d)


def _allocate_whole(amount, weights):
    """Bagi `amount` (rupiah utuh) proporsional ke `weights` dalam rupiah utuh
    (metode sisa terbesar) — jumlah hasil selalu == amount."""
    amount = int(round(amount))
    total = sum(max(0.0, w) for w in weights)
    if amount <= 0 or total <= 0:
        return [0.0] * len(weights)
    raw = [amount * max(0.0, w) / total for w in weights]
    base = [int(r) for r in raw]
    left = amount - sum(base)
    order = sorted(range(len(raw)), key=lambda k: raw[k] - base[k], reverse=True)
    for k in order[:left]:
        base[k] += 1
    return [float(b) for b in base]


def lock_discount_rows(cursor, promo_ids=(), voucher_codes=(), promo_row_ids=(), voucher_row_ids=()):
    """Kunci baris promo / voucher dalam urutan tetap (promo id naik, lalu voucher
    id naik) di semua jalur (checkout, approve, refund) supaya dua transaksi dengan
    kombinasi diskon yang sama tidak deadlock karena urutan input berbeda."""
    pids = sorted({int(p) for p in list(promo_ids) + list(promo_row_ids)})
    if pids:
        cursor.execute(
            f"SELECT id FROM promos WHERE id IN ({','.join(['%s'] * len(pids))}) ORDER BY id FOR UPDATE",
            pids,
        )
        cursor.fetchall()
    vids = sorted({int(v) for v in voucher_row_ids})
    codes = sorted(set(voucher_codes))
    if codes:
        cursor.execute(
            f"SELECT id FROM vouchers WHERE code IN ({','.join(['%s'] * len(codes))})",
            codes,
        )
        vids = sorted(set(vids) | {r["id"] for r in cursor.fetchall()})
    if vids:
        cursor.execute(
            f"SELECT id FROM vouchers WHERE id IN ({','.join(['%s'] * len(vids))}) ORDER BY id FOR UPDATE",
            vids,
        )
        cursor.fetchall()


def apply_discounts(cursor, transaction_items, base_amount, buyer_user_id, promo_ids, voucher_codes, lock: bool = False):
    """Hitung diskon promo + voucher (bertingkat per item) di atas base_amount.

    - is_stackable=0 → tidak bisa digabung DI ITEM YANG SAMA: tidak boleh
      berbagi baris item dengan promo/voucher lain (baris berbeda boleh).
      Dipilih kombinasi sah dengan potongan terbesar, sisanya ditolak dengan
      alasan. Potongan dibagi ke baris item dalam rupiah utuh
      (`item_allocations`).

    - promo_ids / voucher_codes dideduplikasi di sini.
    - Kuota (usage_limit), per_user_limit dan is_single_use menghitung juga
      transaksi PENDING (reservasi).
    - min_purchase dan applicable_to / applicable_items dicek untuk promo
      DAN voucher.
    - lock=True → baris promo/voucher dikunci (SELECT ... FOR UPDATE) supaya
      dua checkout bersamaan tidak melewati kuota.

    Returns dict: promo_discount, voucher_discount, applied_promo_ids,
    applied_voucher_codes, breakdown, rejected, remaining.
    """
    lock_sql = " FOR UPDATE" if lock else ""
    if lock:
        lock_discount_rows(
            cursor, dedupe_promo_ids(promo_ids), normalize_voucher_codes(voucher_codes),
        )
    remaining = max(0.0, float(base_amount))
    result = {
        "promo_discount": 0.0,
        "voucher_discount": 0.0,
        "applied_promo_ids": [],
        "applied_voucher_codes": [],
        "breakdown": {"promos": [], "vouchers": []},
        "rejected": [],
    }

    def reject(kind, ident, name, message):
        entry = {"type": kind, "name": name, "message": message}
        entry["id" if kind == "promo" else "code"] = ident
        result["rejected"].append(entry)

    def applicable_subtotal_for(row):
        applicable_to = row.get("applicable_to") or "all"
        restricted = applicable_to != "all" or bool(_parse_json(row.get("applicable_items")))
        matched = filter_applicable_items(transaction_items, applicable_to, row.get("applicable_items"))
        if restricted:
            return restricted, matched, sum(i["subtotal"] for i in matched)
        return restricted, matched, float(base_amount)

    is_new_member = None
    # Kandidat yang lolos validasi (kuota, limit, cakupan, min. belanja)
    candidates = []

    # ---------- Promos ----------
    for pid in dedupe_promo_ids(promo_ids):
        cursor.execute(
            f"""
            SELECT * FROM promos
            WHERE id = %s AND is_active = 1 AND start_date <= NOW() AND end_date >= NOW()
            {lock_sql}
            """,
            (pid,),
        )
        promo = cursor.fetchone()
        if not promo:
            reject("promo", pid, None, "Promo tidak ditemukan atau sudah tidak berlaku")
            continue
        name = promo["name"]

        if (promo.get("member_only") or promo.get("new_member_only")) and not buyer_user_id:
            reject("promo", pid, name, f"Promo '{name}' khusus member terdaftar")
            continue
        if promo.get("new_member_only"):
            if is_new_member is None:
                cursor.execute(
                    "SELECT COUNT(*) AS cnt FROM transactions WHERE user_id = %s AND payment_status = 'paid'",
                    (buyer_user_id,),
                )
                is_new_member = cursor.fetchone()["cnt"] == 0
            if not is_new_member:
                reject("promo", pid, name, f"Promo '{name}' khusus member baru")
                continue

        if promo.get("usage_limit") is not None:
            used = (promo.get("usage_count") or 0) + count_pending_reservations(cursor, "promo", pid)
            if used >= promo["usage_limit"]:
                reject("promo", pid, name, f"Kuota promo '{name}' sudah habis")
                continue

        per_user_limit = promo.get("per_user_limit") or 0
        if per_user_limit > 0 and buyer_user_id:
            used = count_discount_usages(cursor, "promo", pid, buyer_user_id) + count_pending_reservations(
                cursor, "promo", pid, user_id=buyer_user_id
            )
            if used >= per_user_limit:
                reject("promo", pid, name, f"Promo '{name}' sudah mencapai batas penggunaan (termasuk transaksi yang masih pending)")
                continue

        restricted, matched, applicable_subtotal = applicable_subtotal_for(promo)
        if restricted and not matched:
            reject("promo", pid, name, f"Promo '{name}' tidak berlaku untuk item di keranjang")
            continue

        min_purchase = float(promo.get("min_purchase") or 0)
        if min_purchase > 0 and applicable_subtotal < min_purchase:
            reject("promo", pid, name, f"Promo '{name}' membutuhkan minimum pembelian {_fmt_rp(min_purchase)}")
            continue

        candidates.append({
            "kind": "promo", "id": pid, "name": name, "row": promo,
            "dtype": promo["promo_type"], "matched": matched, "restricted": restricted,
            "stackable": bool(promo.get("is_stackable", 1)),
        })

    # ---------- Vouchers ----------
    for code in normalize_voucher_codes(voucher_codes):
        cursor.execute(
            f"""
            SELECT * FROM vouchers
            WHERE code = %s AND is_active = 1 AND start_date <= NOW() AND end_date >= NOW()
            {lock_sql}
            """,
            (code,),
        )
        voucher = cursor.fetchone()
        if not voucher:
            reject("voucher", code, code, f"Voucher {code} tidak ditemukan atau sudah tidak berlaku")
            continue
        vcode = voucher["code"]

        if voucher.get("usage_limit") is not None:
            used = (voucher.get("usage_count") or 0) + count_pending_reservations(cursor, "voucher", vcode)
            if used >= voucher["usage_limit"]:
                reject("voucher", vcode, vcode, f"Kuota voucher {vcode} sudah habis")
                continue

        if voucher.get("is_single_use") and buyer_user_id:
            used = count_discount_usages(cursor, "voucher", voucher["id"], buyer_user_id) + count_pending_reservations(
                cursor, "voucher", vcode, user_id=buyer_user_id
            )
            if used > 0:
                reject("voucher", vcode, vcode, f"Voucher {vcode} sudah pernah digunakan (atau dipakai di transaksi yang masih pending)")
                continue

        restricted, matched, applicable_subtotal = applicable_subtotal_for(voucher)
        if restricted and not matched:
            reject("voucher", vcode, vcode, f"Voucher {vcode} tidak berlaku untuk item di keranjang")
            continue

        min_purchase = float(voucher.get("min_purchase") or 0)
        if min_purchase > 0 and applicable_subtotal < min_purchase:
            reject("voucher", vcode, vcode, f"Voucher {vcode} membutuhkan minimum pembelian {_fmt_rp(min_purchase)}")
            continue

        candidates.append({
            "kind": "voucher", "id": voucher["id"], "code": vcode, "name": vcode, "row": voucher,
            "dtype": voucher["voucher_type"], "matched": matched, "restricted": restricted,
            "stackable": bool(voucher.get("is_stackable", 1)),
        })

    # ---------- Pilih kombinasi ----------
    # "Tidak bisa digabung" berlaku PER ITEM: promo/voucher is_stackable=0 tidak
    # boleh berbagi baris item dengan promo/voucher lain; di baris berbeda boleh.
    # Dari semua kombinasi yang sah dipilih potongan terbesar. Promo dipakai
    # utuh atau tidak sama sekali (syarat & batas maks dihitung dari cakupannya).
    n_items = len(transaction_items)
    if transaction_items and all("_base" in i for i in transaction_items):
        base_item_amounts = [float(i["_base"]) for i in transaction_items]
    else:
        item_amounts = [float(i["subtotal"]) for i in transaction_items]
        items_total = sum(item_amounts)
        factor = (float(base_amount) / items_total) if items_total > 0 else 0.0
        base_item_amounts = [a * factor for a in item_amounts]

    for c in candidates:
        if c["restricted"]:
            c["idx"] = frozenset(k for k, it in enumerate(transaction_items) if it in c["matched"])
        else:
            c["idx"] = frozenset(range(n_items))

    def conflicts(a, b):
        return (not a["stackable"] or not b["stackable"]) and bool(a["idx"] & b["idx"])

    def evaluate(option):
        """Potongan bertingkat per item: tiap promo/voucher dihitung dari sisa
        harga item yang dicakupnya (setelah potongan sebelumnya), lalu dibagi
        ke baris-baris itu dalam rupiah utuh."""
        rem = list(base_item_amounts)
        applied, zero = [], []
        for c in option:
            idx = sorted(c["idx"])
            applicable = sum(rem[k] for k in idx) if transaction_items else float(base_amount)
            row = c["row"]
            d = _compute_discount(
                c["dtype"], row.get("discount_value"), row.get("max_discount"),
                applicable, c["matched"] if c["restricted"] else transaction_items,
            )
            # Dibulatkan ke rupiah utuh
            d = float(round(min(d, applicable)))
            if d <= 0:
                zero.append(c)
                continue
            alloc = {}
            if transaction_items:
                if c["dtype"] == "free_item":
                    # Gratis 1 item → potongan di baris termurah dulu
                    cheapest = min(idx, key=lambda k: transaction_items[k]["unit_price"])
                    first = min(d, float(int(rem[cheapest])))
                    alloc[cheapest] = first
                    rest = [k for k in idx if k != cheapest]
                    left = d - first
                    if left > 0 and rest:
                        for k, a in zip(rest, _allocate_whole(left, [rem[k] for k in rest])):
                            alloc[k] = alloc.get(k, 0.0) + a
                else:
                    for k, a in zip(idx, _allocate_whole(d, [rem[k] for k in idx])):
                        alloc[k] = a
                for k, a in alloc.items():
                    rem[k] -= a
            applied.append((c, d, alloc))
        total = round(sum(d for _, d, _ in applied), 2)
        return total, applied, zero, (sum(rem) if transaction_items else max(0.0, float(base_amount) - total))

    if len(candidates) <= 12:
        # Semua subset yang sah (urutan kandidat dipertahankan: promo → voucher)
        options = []
        for mask in range(1, 1 << len(candidates)):
            opt = [c for b, c in enumerate(candidates) if mask >> b & 1]
            if all(not conflicts(a, b) for i, a in enumerate(opt) for b in opt[i + 1:]):
                options.append(opt)
    else:
        stackables = [c for c in candidates if c["stackable"]]
        options = ([stackables] if stackables else []) + [[c] for c in candidates if not c["stackable"]]

    best = None
    for opt in options:
        ev = evaluate(opt)
        # Seri → utamakan yang memakai lebih banyak promo/voucher
        if best is None or (ev[0], len(ev[1])) > (best[1][0], len(best[1][1])):
            best = (opt, ev)

    chosen = best[0] if best else []
    remaining = best[1][3] if best else remaining
    chosen_ids = {id(c) for c in chosen}

    def label_of(c, lower=False):
        if c["kind"] == "promo":
            return f"{'promo' if lower else 'Promo'} '{c['name']}'"
        return f"{'voucher' if lower else 'Voucher'} {c['name']}"

    def item_names(idx):
        names = [transaction_items[k]["item_name"] for k in sorted(idx)]
        return ", ".join(names[:2]) + (f" +{len(names) - 2}" if len(names) > 2 else "")

    for c in candidates:
        if id(c) in chosen_ids:
            continue
        other = next((o for o in chosen if conflicts(c, o)), None)
        if other is None:
            msg = f"{label_of(c)} tidak bisa digabung dengan promo/voucher lain — dipakai kombinasi dengan potongan terbesar"
        elif not c["stackable"]:
            msg = (f"{label_of(c)} tidak bisa digabung dengan {label_of(other, True)} pada "
                   f"{item_names(c['idx'] & other['idx'])} — dipakai kombinasi dengan potongan terbesar")
        else:
            msg = (f"{label_of(c)} tidak bisa dipakai bersama {label_of(other, True)} pada "
                   f"{item_names(c['idx'] & other['idx'])} ({label_of(other, True)} tidak bisa digabung)")
        reject(c["kind"], c["id"] if c["kind"] == "promo" else c["code"], c["name"], msg)

    # Rincian potongan per baris item (untuk refund & faktur per baris)
    result["item_allocations"] = [[] for _ in transaction_items]
    if best:
        for c in best[1][2]:
            reject(c["kind"], c["id"] if c["kind"] == "promo" else c["code"], c["name"],
                   f"{label_of(c)} tidak memberikan potongan untuk keranjang ini")
        for c, d, alloc in best[1][1]:
            if c["kind"] == "promo":
                result["promo_discount"] += d
                result["applied_promo_ids"].append(c["id"])
                result["breakdown"]["promos"].append({"id": c["id"], "name": c["name"], "amount": d})
            else:
                result["voucher_discount"] += d
                result["applied_voucher_codes"].append(c["code"])
                result["breakdown"]["vouchers"].append({"id": c["id"], "code": c["code"], "amount": d})
            for k, a in alloc.items():
                if a > 0:
                    entry = {"type": c["kind"], "id": c["id"], "name": c["name"], "amount": a}
                    if c["kind"] == "voucher":
                        entry["code"] = c["code"]
                    result["item_allocations"][k].append(entry)

    result["promo_discount"] = round(result["promo_discount"], 2)
    result["voucher_discount"] = round(result["voucher_discount"], 2)
    result["remaining"] = round(max(0.0, remaining), 2)
    return result


def _manual_discount(dtype, value, base, label):
    """Diskon manual (item / transaksi): persentase 0-100, nominal <= base."""
    if not dtype or not value:
        return 0.0
    value = float(value)
    if dtype == "percentage":
        if value > 100:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"error_code": "INVALID_DISCOUNT", "message": f"Diskon persentase {label} maksimal 100%"},
            )
        amount = base * value / 100
    else:
        amount = value
    return round(max(0.0, min(amount, base)), 2)


def validate_trainer_for_branch(cursor, trainer_id: int, branch_id: int, package_trainer_id: int = None):
    """Trainer PT harus ada, aktif, ditugaskan di cabang transaksi, dan cocok
    dengan trainer paket (kalau paket dikunci ke trainer tertentu)."""
    cursor.execute(
        """
        SELECT t.id, u.name FROM trainers t JOIN users u ON u.id = t.user_id
        WHERE t.id = %s AND t.is_active = 1 AND IFNULL(u.is_active, 1) = 1
        """,
        (trainer_id,),
    )
    trainer = cursor.fetchone()
    if not trainer:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error_code": "TRAINER_NOT_FOUND", "message": "Trainer tidak ditemukan atau tidak aktif"},
        )
    cursor.execute(
        "SELECT id FROM trainer_branches WHERE trainer_id = %s AND branch_id = %s",
        (trainer_id, branch_id),
    )
    if not cursor.fetchone():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error_code": "TRAINER_NOT_IN_BRANCH", "message": f"Trainer {trainer['name']} tidak bertugas di cabang ini"},
        )
    if package_trainer_id and int(package_trainer_id) != int(trainer_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error_code": "TRAINER_MISMATCH", "message": "Paket PT ini hanya untuk trainer tertentu"},
        )
    return trainer


def load_tax_settings(cursor):
    cursor.execute(
        "SELECT `key`, `value` FROM settings WHERE `key` IN ('tax_enabled', 'tax_percentage', 'service_charge_enabled', 'service_charge_percentage')"
    )
    s = {row["key"]: row["value"] for row in cursor.fetchall()}
    return {
        "tax_enabled": s.get("tax_enabled", "false") == "true",
        "tax_percentage": float(s.get("tax_percentage", "0") or 0),
        "service_charge_enabled": s.get("service_charge_enabled", "false") == "true",
        "service_charge_percentage": float(s.get("service_charge_percentage", "0") or 0),
    }


# Kolom `image` untuk kartu item transaksi (alias tabel item: ti):
# produk → foto produk, paket kelas → foto jenis kelas, paket PT → foto
# trainer; membership tanpa gambar.
ITEM_IMAGE_SQL = """
CASE ti.item_type
  WHEN 'product' THEN COALESCE(
    (SELECT i.file_path FROM images i
     WHERE i.category = 'product' AND i.reference_id = ti.item_id AND i.is_active = 1
     ORDER BY i.sort_order, i.id LIMIT 1),
    (SELECT p.image FROM products p WHERE p.id = ti.item_id))
  WHEN 'rental' THEN
    (SELECT i.file_path FROM images i
     WHERE i.category = 'product' AND i.reference_id = ti.item_id AND i.is_active = 1
     ORDER BY i.sort_order, i.id LIMIT 1)
  WHEN 'class_pass' THEN
    (SELECT i.file_path FROM class_packages cp
     JOIN images i ON i.category = 'class' AND i.reference_id = cp.class_type_id
                  AND i.is_active = 1
     WHERE cp.id = ti.item_id
     ORDER BY i.sort_order, i.id LIMIT 1)
  WHEN 'pt_package' THEN
    (SELECT i.file_path FROM pt_packages pp
     JOIN images i ON i.category = 'pt' AND i.is_active = 1
                  AND i.reference_id = COALESCE(
                    JSON_UNQUOTE(JSON_EXTRACT(ti.metadata, '$.trainer_id')),
                    pp.trainer_id)
     WHERE pp.id = ti.item_id
     ORDER BY i.sort_order, i.id LIMIT 1)
END AS image
"""


def reserved_stock(cursor, branch_id: int, product_id: int, exclude_transaction_id: int = None) -> int:
    """Qty produk yang sudah direservasi transaksi PENDING (belum dipotong dari
    stok karena stok baru dipotong saat approve) di cabang yang sama."""
    sql = (
        "SELECT COALESCE(SUM(ti.quantity), 0) AS qty FROM transaction_items ti "
        "JOIN transactions t ON t.id = ti.transaction_id "
        "WHERE t.payment_status = 'pending' AND t.branch_id = %s "
        "AND ti.item_type = 'product' AND ti.item_id = %s"
    )
    params = [branch_id, product_id]
    if exclude_transaction_id:
        sql += " AND t.id <> %s"
        params.append(exclude_transaction_id)
    cursor.execute(sql, params)
    return int(cursor.fetchone()["qty"] or 0)


def _check_product_stock(cursor, branch_id: int, product_qty: dict, *, lock: bool, respect_reservations: bool):
    """Validasi stok produk (non-rental) per cabang. lock=True → baris
    branch_product_stock dikunci supaya checkout bersamaan untuk produk yang
    sama diserialisasi (hitungan reservasi tidak balapan). Urutan kunci:
    stok → promo/voucher (sama seperti approve)."""
    for product_id in sorted(product_qty):
        name, qty = product_qty[product_id]
        cursor.execute(
            "SELECT stock FROM branch_product_stock WHERE branch_id = %s AND product_id = %s"
            + (" FOR UPDATE" if lock else ""),
            (branch_id, product_id),
        )
        row = cursor.fetchone()
        stock = int(row["stock"] or 0) if row else 0
        reserved = reserved_stock(cursor, branch_id, product_id) if respect_reservations else 0
        available = max(0, stock - reserved)
        if available < qty:
            message = f"Stok {name} tidak mencukupi"
            if reserved and stock >= qty:
                message += f" (tersedia {available}, sebagian stok sedang dipesan di transaksi yang menunggu pembayaran)"
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"error_code": "INSUFFICIENT_STOCK", "message": message},
            )


def price_cart(
    cursor,
    items,
    branch_id: int,
    buyer_user_id: Optional[int],
    promo_ids=None,
    voucher_codes=None,
    discount_type: Optional[str] = None,
    discount_value: Optional[float] = None,
    lock: bool = False,
    respect_reservations: bool = True,
    use_points: bool = False,
):
    """Single source of truth harga keranjang (dipakai checkout CMS, checkout
    member, dan endpoint quote). Validasi item, stok, trainer PT, diskon manual,
    promo, voucher, pajak & service charge. Raise HTTPException untuk item
    yang tidak valid; promo/voucher yang tidak berlaku dikembalikan di
    `rejected` (checkout memperlakukannya sebagai error).

    respect_reservations=True → stok yang tersedia dikurangi qty yang sudah
    "direservasi" transaksi PENDING lain (checkout member & POS non-tunai).
    POS tunai memakai False karena stok langsung dipotong (guarded decrement)."""
    if not items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error_code": "EMPTY_CART", "message": "Keranjang kosong"},
        )

    transaction_items = []
    subtotal = 0.0
    product_qty = {}  # product_id -> [nama, total qty di keranjang]

    for item in items:
        item_type = item.item_type
        quantity = int(item.quantity or 1)
        item_details = get_item_details(cursor, item_type, item.item_id, branch_id=branch_id)

        if not item_details:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "error_code": "ITEM_NOT_FOUND",
                    "message": f"Item {item_type} dengan ID {item.item_id} tidak ditemukan",
                },
            )

        if item_type in PACKAGE_ITEM_TYPES and not buyer_user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error_code": "MEMBER_REQUIRED",
                    "message": f"{item_details['name']}: paket membership/kelas/PT hanya bisa dibeli oleh member terdaftar",
                },
            )

        # Stok produk dicek setelah loop (qty produk yang sama digabung)
        if item_type == "product" and not item_details.get("is_rental"):
            entry = product_qty.setdefault(int(item.item_id), [item_details["name"], 0])
            entry[1] += quantity

        trainer_id = getattr(item, "trainer_id", None)
        if item_type == "pt_package":
            package_trainer_id = item_details.get("trainer_id")
            trainer_id = trainer_id or package_trainer_id
            if not trainer_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"error_code": "TRAINER_REQUIRED", "message": "Trainer harus dipilih untuk paket PT"},
                )
            validate_trainer_for_branch(cursor, trainer_id, branch_id, package_trainer_id)
        else:
            trainer_id = None

        unit_price = float(item_details["price"])
        item_total = unit_price * quantity
        item_discount_type = getattr(item, "discount_type", None)
        item_discount_value = getattr(item, "discount_value", None)
        # Rupiah utuh (total & potongan per baris tanpa sen)
        item_discount_amount = float(round(_manual_discount(item_discount_type, item_discount_value, item_total, "item")))
        item_subtotal = float(round(max(0.0, item_total - item_discount_amount)))
        subtotal += item_subtotal

        transaction_items.append({
            "item_type": item_type,
            "item_id": item.item_id,
            "item_name": item_details["name"],
            "quantity": quantity,
            "unit_price": unit_price,
            "discount_type": item_discount_type if item_discount_amount else None,
            "discount_value": float(item_discount_value or 0) if item_discount_amount else 0,
            "discount_amount": item_discount_amount,
            "subtotal": item_subtotal,
            "details": item_details,
            "trainer_id": trainer_id,
        })

    _check_product_stock(cursor, branch_id, product_qty, lock=lock, respect_reservations=respect_reservations)

    subtotal = round(subtotal, 2)
    transaction_discount_amount = float(round(_manual_discount(discount_type, discount_value, subtotal, "transaksi")))
    # Diskon manual level transaksi juga dibagi ke baris item (proporsional)
    trx_allocs = _allocate_whole(transaction_discount_amount, [i["subtotal"] for i in transaction_items])
    for item, a in zip(transaction_items, trx_allocs):
        item["trx_discount_amount"] = a
        item["_base"] = item["subtotal"] - a
    base_amount = round(max(0.0, subtotal - transaction_discount_amount), 2)

    disc = apply_discounts(cursor, transaction_items, base_amount, buyer_user_id, promo_ids, voucher_codes, lock=lock)

    # Potongan per baris: net_amount = dasar pajak baris (jumlahnya == header)
    for item, allocs in zip(transaction_items, disc["item_allocations"]):
        item.pop("_base", None)
        item["promo_discount_amount"] = float(sum(a["amount"] for a in allocs if a["type"] == "promo"))
        item["voucher_discount_amount"] = float(sum(a["amount"] for a in allocs if a["type"] == "voucher"))
        breakdown = list(allocs)
        if item["trx_discount_amount"] > 0:
            breakdown.insert(0, {"type": "manual", "name": "Diskon transaksi", "amount": item["trx_discount_amount"]})
        item["item_discount_breakdown"] = breakdown
        item["net_amount"] = round(
            item["subtotal"] - item["trx_discount_amount"] - item["promo_discount_amount"] - item["voucher_discount_amount"], 2
        )
    subtotal_after_discount = round(sum(i["net_amount"] for i in transaction_items), 2)

    # Poin (1 poin = Rp1): potongan terakhir sebelum pajak, dibagi ke baris item
    points = quote_points(cursor, buyer_user_id, subtotal_after_discount, use_points)
    point_allocs = _allocate_whole(points["used"], [i["net_amount"] for i in transaction_items])
    for item, a in zip(transaction_items, point_allocs):
        item["points_discount_amount"] = a
        if a:
            item["net_amount"] = round(item["net_amount"] - a, 2)
            item["item_discount_breakdown"].append({"type": "points", "name": "Poin", "amount": a})
    points_discount = float(points["used"])
    subtotal_after_discount = round(sum(i["net_amount"] for i in transaction_items), 2)

    tax = load_tax_settings(cursor)
    # Pajak & service dibulatkan ke rupiah utuh (total selalu tanpa sen)
    tax_amount = float(round(subtotal_after_discount * tax["tax_percentage"] / 100)) if tax["tax_enabled"] else 0.0
    service_charge_amount = (
        float(round(subtotal_after_discount * tax["service_charge_percentage"] / 100)) if tax["service_charge_enabled"] else 0.0
    )
    grand_total = round(max(0.0, subtotal_after_discount + tax_amount + service_charge_amount), 2)

    return {
        "transaction_items": transaction_items,
        "subtotal": subtotal,
        "transaction_discount_amount": transaction_discount_amount,
        "discount_type": discount_type if transaction_discount_amount else None,
        "discount_value": float(discount_value or 0) if transaction_discount_amount else 0,
        "promo_discount": disc["promo_discount"],
        "voucher_discount": disc["voucher_discount"],
        "discount_amount": round(
            transaction_discount_amount + disc["promo_discount"] + disc["voucher_discount"] + points_discount, 2
        ),
        "points_used": points["used"],
        "points_discount": points_discount,
        "points": points,
        "applied_promo_ids": disc["applied_promo_ids"],
        "applied_voucher_codes": disc["applied_voucher_codes"],
        "breakdown": disc["breakdown"],
        "rejected": disc["rejected"],
        "subtotal_after_discount": subtotal_after_discount,
        "tax_enabled": tax["tax_enabled"],
        "tax_percentage": tax["tax_percentage"] if tax["tax_enabled"] else 0,
        "tax_amount": tax_amount,
        "service_charge_enabled": tax["service_charge_enabled"],
        "service_charge_percentage": tax["service_charge_percentage"] if tax["service_charge_enabled"] else 0,
        "service_charge_amount": service_charge_amount,
        "grand_total": grand_total,
    }


def raise_if_discount_rejected(pricing):
    """Checkout: promo/voucher yang dikirim tapi tidak berlaku → 400 dengan
    alasan yang jelas (bukan diabaikan diam-diam sehingga total berbeda)."""
    if pricing["rejected"]:
        first = pricing["rejected"][0]
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error_code": "DISCOUNT_NOT_APPLICABLE",
                "message": first["message"],
                "rejected": pricing["rejected"],
            },
        )


def quote_response(pricing):
    """Bentuk respons quote (dry-run) — angka persis sama dengan checkout."""
    return {
        "subtotal": pricing["subtotal"],
        "transaction_discount": pricing["transaction_discount_amount"],
        "promo_discount": pricing["promo_discount"],
        "voucher_discount": pricing["voucher_discount"],
        "points_used": pricing["points_used"],
        "points_discount": pricing["points_discount"],
        "points": pricing["points"],
        "discount_amount": pricing["discount_amount"],
        "subtotal_after_discount": pricing["subtotal_after_discount"],
        "tax_percentage": pricing["tax_percentage"],
        "tax_amount": pricing["tax_amount"],
        "service_charge_percentage": pricing["service_charge_percentage"],
        "service_charge_amount": pricing["service_charge_amount"],
        "grand_total": pricing["grand_total"],
        "applied_promo_ids": pricing["applied_promo_ids"],
        "applied_voucher_codes": pricing["applied_voucher_codes"],
        "discount_breakdown": pricing["breakdown"],
        "rejected": pricing["rejected"],
        "items": [
            {
                "item_type": i["item_type"],
                "item_id": i["item_id"],
                "name": i["item_name"],
                "quantity": i["quantity"],
                "unit_price": i["unit_price"],
                "discount_amount": i["discount_amount"],
                "subtotal": i["subtotal"],
                "trx_discount_amount": i["trx_discount_amount"],
                "promo_discount_amount": i["promo_discount_amount"],
                "voucher_discount_amount": i["voucher_discount_amount"],
                "points_discount_amount": i["points_discount_amount"],
                "net_amount": i["net_amount"],
                "discount_breakdown": i["item_discount_breakdown"],
                "trainer_id": i["trainer_id"],
            }
            for i in pricing["transaction_items"]
        ],
    }


def insert_transaction(cursor, pricing, *, branch_id, branch_code, buyer_user_id, staff_id, payment_method,
                       notes, customer_name=None, customer_phone=None, customer_email=None, auto_renew=False):
    """Insert transaksi pending + item-nya. Returns (transaction_id, transaction_code)."""
    transaction_code = next_transaction_code(cursor, branch_code)
    promo_ids_json = json.dumps(pricing["applied_promo_ids"]) if pricing["applied_promo_ids"] else None
    voucher_codes_json = json.dumps(pricing["applied_voucher_codes"]) if pricing["applied_voucher_codes"] else None
    breakdown = pricing["breakdown"]
    breakdown_json = json.dumps(breakdown) if (breakdown["promos"] or breakdown["vouchers"]) else None
    now = datetime.now()

    cursor.execute(
        """
        INSERT INTO transactions
        (transaction_code, branch_id, user_id, staff_id, customer_name, customer_phone, customer_email,
         subtotal, discount_type, discount_value, discount_amount, subtotal_after_discount,
         tax_percentage, tax_amount, service_charge_percentage, service_charge_amount,
         grand_total, payment_method, payment_status, paid_amount, paid_at,
         promo_ids, promo_discount, voucher_codes, voucher_discount, discount_breakdown, notes, created_at,
         points_used, points_discount)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s)
        """,
        (
            transaction_code, branch_id, buyer_user_id, staff_id, customer_name, customer_phone, customer_email,
            pricing["subtotal"], pricing["discount_type"], pricing["discount_value"], pricing["discount_amount"],
            pricing["subtotal_after_discount"],
            pricing["tax_percentage"], pricing["tax_amount"],
            pricing["service_charge_percentage"], pricing["service_charge_amount"],
            pricing["grand_total"], payment_method, "pending", 0, None,
            promo_ids_json, pricing["promo_discount"], voucher_codes_json, pricing["voucher_discount"],
            breakdown_json, notes, now,
            pricing.get("points_used", 0), pricing.get("points_discount", 0),
        ),
    )
    transaction_id = cursor.lastrowid

    for item in pricing["transaction_items"]:
        metadata = {"details": {k: v for k, v in item["details"].items() if k not in ["price"]}}
        if item.get("trainer_id"):
            metadata["trainer_id"] = item["trainer_id"]
        if auto_renew and item["item_type"] == "membership":
            # Dibaca saat approve → member_memberships.auto_renew = 1
            metadata["auto_renew"] = True
        cursor.execute(
            """
            INSERT INTO transaction_items
            (transaction_id, item_type, item_id, item_name, quantity, unit_price,
             discount_type, discount_value, discount_amount, subtotal,
             trx_discount_amount, promo_discount_amount, voucher_discount_amount, points_discount_amount, net_amount,
             discount_breakdown, metadata, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                transaction_id, item["item_type"], item["item_id"], item["item_name"], item["quantity"],
                item["unit_price"], item["discount_type"], item["discount_value"], item["discount_amount"],
                item["subtotal"], item["trx_discount_amount"], item["promo_discount_amount"],
                item["voucher_discount_amount"], item.get("points_discount_amount", 0), item["net_amount"],
                json.dumps(item["item_discount_breakdown"]) if item["item_discount_breakdown"] else None,
                json.dumps(metadata, default=str), now,
            ),
        )
    return transaction_id, transaction_code


def checkout_response_data(pricing, transaction_id, transaction_code):
    data = quote_response(pricing)
    data.update({
        "transaction_id": transaction_id,
        "transaction_code": transaction_code,
        "payment_status": "pending",
    })
    return data


def set_read_committed(cursor):
    """READ COMMITTED supaya hitungan reservasi setelah SELECT ... FOR UPDATE
    melihat transaksi yang baru di-commit oleh request lain."""
    cursor.execute("SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED")


# ============== Endpoints ==============

def _resolve_cms_buyer(cursor, request: CheckoutRequest, auth: dict):
    """Tentukan pembeli & staff.
    1. request.user_id → staff checkout untuk member terdaftar
    2. request.customer_name / tanpa user_id → walk-in (user_id NULL)
    """
    if request.user_id:
        cursor.execute(
            "SELECT id FROM users WHERE id = %s AND IFNULL(is_active, 1) = 1",
            (request.user_id,),
        )
        if not cursor.fetchone():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "MEMBER_NOT_FOUND", "message": "Member tidak ditemukan atau tidak aktif"},
            )
        return request.user_id, auth.get("user_id")
    return None, auth.get("user_id")


def _cms_price(cursor, request: CheckoutRequest, buyer_user_id, branch_id, lock=False):
    is_cash = request.payment_method == "cash"
    return price_cart(
        cursor,
        request.items,
        branch_id,
        buyer_user_id,
        promo_ids=request.promo_ids,
        voucher_codes=request.voucher_codes,
        discount_type=request.discount_type,
        discount_value=request.discount_value,
        lock=lock,
        respect_reservations=not is_cash,
        use_points=request.use_points,
    )


@router.post("/quote")
def quote_checkout(
    request: CheckoutRequest,
    auth: dict = Depends(verify_bearer_token),
    branch_id: int = Depends(require_branch_id),
):
    """Dry-run checkout POS: total persis seperti checkout, tanpa menyimpan apa pun."""
    check_permission(auth, "transaction.create")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        buyer_user_id, _ = _resolve_cms_buyer(cursor, request, auth)
        pricing = _cms_price(cursor, request, buyer_user_id, branch_id)
        return {"success": True, "data": quote_response(pricing)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error during quote: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "QUOTE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/checkout")
def checkout(
    request: CheckoutRequest,
    auth: dict = Depends(verify_bearer_token),
    branch_id: int = Depends(require_branch_id),
):
    """
    Create a new transaction with multiple items.
    Supports membership, class pass, PT package, products, rentals.

    - payment_method 'cash' (kasir): WAJIB `pin` kasir → transaksi langsung
      'paid' (approved_by = kasir), item diaktifkan, stok dipotong, pemakaian
      promo/voucher dicatat — lewat jalur yang sama dengan approve-payment.
    - Non-tunai: transaksi 'pending' menunggu approve (transaction.update),
      kecuali total Rp0 (voucher / promo 100%) → langsung lunas tanpa PIN.
    """
    check_permission(auth, "transaction.create")

    is_cash = request.payment_method == "cash"
    pin = (request.pin or "").strip()
    if is_cash and not pin:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error_code": "PIN_REQUIRED", "message": "PIN kasir wajib diisi untuk transaksi tunai"},
        )

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        set_read_committed(cursor)
        # Metode bayar dinamis (Settings → Keuangan): harus aktif & tampil di kasir
        finance.ensure_payment_option(cursor, request.payment_method, "pos")

        if is_cash:
            # PIN kasir sendiri (lockout sama dengan approve/refund)
            verify_pin_inline(cursor, conn, auth["user_id"], pin)

        buyer_user_id, staff_id = _resolve_cms_buyer(cursor, request, auth)

        if buyer_user_id:
            # Urutan kunci sama dengan approve: user member → stok → promo/voucher
            # (transaksi Rp0 non-tunai juga langsung diaktifkan di bawah)
            cursor.execute("SELECT id FROM users WHERE id = %s FOR UPDATE", (buyer_user_id,))

        # Get branch code
        cursor.execute("SELECT code FROM branches WHERE id = %s", (branch_id,))
        branch_row = cursor.fetchone()
        if not branch_row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "BRANCH_NOT_FOUND", "message": "Branch tidak ditemukan"},
            )

        pricing = _cms_price(cursor, request, buyer_user_id, branch_id, lock=True)
        raise_if_discount_rejected(pricing)

        transaction_id, transaction_code = insert_transaction(
            cursor,
            pricing,
            branch_id=branch_id,
            branch_code=branch_row["code"],
            buyer_user_id=buyer_user_id,
            staff_id=staff_id,
            payment_method=request.payment_method,
            notes=request.notes,
            customer_name=None if buyer_user_id else (request.customer_name or "Walk-in Customer"),
            customer_phone=request.customer_phone,
            customer_email=request.customer_email,
        )

        data = checkout_response_data(pricing, transaction_id, transaction_code)
        # Tagihan Rp0 (mis. voucher gratis 100%) tidak perlu dibayar / di-approve
        free = float(pricing["grand_total"] or 0) <= 0

        if is_cash or free:
            # Tunai di kasir / Rp0: langsung lunas lewat jalur yang sama dengan approve-payment
            transaction = _lock_pending_transaction(cursor, transaction_id)
            _complete_payment(cursor, transaction, auth["user_id"])
            conn.commit()
            data.update({"payment_status": "paid", "paid_amount": pricing["grand_total"], "approved_by": auth["user_id"]})
            return {
                "success": True,
                "message": ("Transaksi Rp0 lunas, item telah diaktifkan" if free and not is_cash
                            else "Transaksi tunai berhasil, item telah diaktifkan"),
                "data": data,
            }

        # Non-tunai: aktivasi item, potong stok & catat promo/voucher dilakukan
        # saat approve-payment. Checkout hanya membuat transaksi pending + item.
        conn.commit()

        # QRIS / VA / CC / Lainnya + Midtrans aktif → kasir membuka halaman bayar
        # Midtrans; lunas otomatis saat dikonfirmasi (tanpa approve)
        from app.services import midtrans as mt, transaction_gateway as tg
        online = request.payment_method == mt.PAYMENT_OPTION_CODE and tg.available(cursor)
        data["online_payment"] = online
        return {
            "success": True,
            "message": ("Transaksi dibuat, lanjutkan pembayaran online" if online
                        else "Transaksi berhasil dibuat, menunggu persetujuan"),
            "data": data,
        }

    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error during checkout: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "CHECKOUT_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/my-history")
def get_my_transaction_history(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    auth: dict = Depends(verify_bearer_token),
):
    """Get transaction history for logged-in member"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Count total
        cursor.execute(
            "SELECT COUNT(*) as total FROM transactions WHERE user_id = %s",
            (auth["user_id"],),
        )
        total = cursor.fetchone()["total"]

        # Get transactions
        offset = (page - 1) * limit
        cursor.execute(
            """
            SELECT * FROM transactions
            WHERE user_id = %s
            ORDER BY created_at DESC
            LIMIT %s OFFSET %s
            """,
            (auth["user_id"], limit, offset),
        )
        transactions = cursor.fetchall()

        # Get items for each transaction
        for trx in transactions:
            cursor.execute(
                "SELECT * FROM transaction_items WHERE transaction_id = %s",
                (trx["id"],),
            )
            trx["items"] = cursor.fetchall()

            # Format decimals
            for key in ["subtotal", "discount_amount", "subtotal_after_discount", "tax_amount", "service_charge_amount", "grand_total", "paid_amount", "refund_amount"]:
                if trx.get(key):
                    trx[key] = float(trx[key])

            for item in trx["items"]:
                for key in ITEM_MONEY_KEYS:
                    if item.get(key) is not None:
                        item[key] = float(item[key])
                item["discount_breakdown"] = _parse_json(item.get("discount_breakdown"))

        return {
            "success": True,
            "data": transactions,
            "pagination": {
                "page": page,
                "limit": limit,
                "total": total,
                "total_pages": (total + limit - 1) // limit,
            },
        }

    except Exception as e:
        logger.error(f"Error getting transaction history: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_HISTORY_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/{transaction_id}/invoice")
def download_transaction_invoice(transaction_id: int, auth: dict = Depends(verify_bearer_token)):
    """Invoice PDF transaksi (A4). Pemilik transaksi atau staff dengan
    transaction.view di cabangnya."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        trx = load_invoice_data(cursor, transaction_id)
        if not trx:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "TRANSACTION_NOT_FOUND", "message": "Transaksi tidak ditemukan"},
            )
        if trx["user_id"] != auth["user_id"]:
            check_permission(auth, "transaction.view")
            _ensure_branch_access(cursor, auth, trx["branch_id"])
    finally:
        cursor.close()
        conn.close()
    pdf = render_invoice_pdf(trx)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{invoice_filename(trx)}"'},
    )


@router.get("/{transaction_id}")
def get_transaction(transaction_id: int, auth: dict = Depends(verify_bearer_token)):
    """Get transaction detail"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Get transaction
        cursor.execute(
            """
            SELECT t.*, b.name as branch_name, b.code as branch_code,
                   approver.name as approved_by_name,
                   refunder.name as refunded_by_name,
                   failer.name as failed_by_name,
                   cashier.name as staff_name
            FROM transactions t
            LEFT JOIN branches b ON t.branch_id = b.id
            LEFT JOIN users approver ON t.approved_by = approver.id
            LEFT JOIN users refunder ON t.refunded_by = refunder.id
            LEFT JOIN users failer ON t.failed_by = failer.id
            LEFT JOIN users cashier ON t.staff_id = cashier.id
            WHERE t.id = %s
            """,
            (transaction_id,),
        )
        transaction = cursor.fetchone()

        if not transaction:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "TRANSACTION_NOT_FOUND", "message": "Transaksi tidak ditemukan"},
            )

        # Check permission - member can only view their own
        if transaction["user_id"] != auth["user_id"]:
            check_permission(auth, "transaction.view")
            # Staff/role terbatas hanya boleh melihat transaksi cabangnya sendiri
            _ensure_branch_access(cursor, auth, transaction["branch_id"])

        # Get items
        cursor.execute(
            f"""
            SELECT ti.*, {ITEM_IMAGE_SQL},
                   (SELECT u.name FROM trainers tr JOIN users u ON u.id = tr.user_id
                    WHERE tr.id = JSON_UNQUOTE(JSON_EXTRACT(ti.metadata, '$.trainer_id'))) AS trainer_name
            FROM transaction_items ti WHERE ti.transaction_id = %s ORDER BY ti.id
            """,
            (transaction_id,),
        )
        transaction["items"] = cursor.fetchall()

        # Get member/customer info
        if transaction["user_id"]:
            cursor.execute(
                "SELECT id, name, email, phone FROM users WHERE id = %s",
                (transaction["user_id"],),
            )
            transaction["member"] = cursor.fetchone()

        # Format decimals
        for key in ["subtotal", "discount_amount", "promo_discount", "voucher_discount", "points_discount", "subtotal_after_discount", "tax_amount", "service_charge_amount", "grand_total", "paid_amount", "refund_amount"]:
            if transaction.get(key):
                transaction[key] = float(transaction[key])
        transaction["discount_breakdown"] = _parse_json(transaction.get("discount_breakdown"))
        transaction["payment_submitted"] = bool(transaction.get("payment_submitted_at") or transaction.get("payment_proof"))
        from app.services import transaction_gateway as tg
        session = tg.latest_session(cursor, transaction_id)
        if session:
            session["amount"] = float(session["amount"])
        transaction["online_payment"] = session

        for item in transaction["items"]:
            for key in ITEM_MONEY_KEYS:
                if item.get(key) is not None:
                    item[key] = float(item[key])
            item["discount_breakdown"] = _parse_json(item.get("discount_breakdown"))

        return {
            "success": True,
            "data": transaction,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting transaction: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_TRANSACTION_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("")
def get_all_transactions(
    user_id: Optional[int] = Query(None),
    payment_status: Optional[str] = Query(None),
    payment_method: Optional[str] = Query(None),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=100),
    auth: dict = Depends(verify_bearer_token),
    branch_id: Optional[int] = Depends(get_branch_id),
):
    """Get all transactions (CMS)"""
    check_permission(auth, "transaction.view")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        where_clauses = []
        params = []

        if branch_id:
            where_clauses.append("t.branch_id = %s")
            params.append(branch_id)

        if user_id:
            where_clauses.append("t.user_id = %s")
            params.append(user_id)

        if payment_status:
            where_clauses.append("t.payment_status = %s")
            params.append(payment_status)

        if payment_method:
            where_clauses.append("t.payment_method = %s")
            params.append(payment_method)

        if date_from:
            where_clauses.append("DATE(t.created_at) >= %s")
            params.append(date_from)

        if date_to:
            where_clauses.append("DATE(t.created_at) <= %s")
            params.append(date_to)

        where_sql = " WHERE " + " AND ".join(where_clauses) if where_clauses else ""

        # Count total
        cursor.execute(f"SELECT COUNT(*) as total FROM transactions t{where_sql}", params)
        total = cursor.fetchone()["total"]

        # Get summary
        cursor.execute(
            f"""
            SELECT
                COUNT(*) as total_transactions,
                SUM(grand_total) as total_revenue,
                SUM(CASE WHEN payment_status = 'paid' THEN grand_total ELSE 0 END) as paid_amount,
                SUM(CASE WHEN payment_status = 'refunded'
                         THEN COALESCE(refund_amount, NULLIF(paid_amount, 0), grand_total) ELSE 0 END) as refunded_amount
            FROM transactions t
            {where_sql}
            """,
            params,
        )
        summary = cursor.fetchone()
        for key in ["total_revenue", "paid_amount", "refunded_amount"]:
            if summary.get(key):
                summary[key] = float(summary[key])

        # Get transactions
        offset = (page - 1) * limit
        cursor.execute(
            f"""
            SELECT t.*, u.name as member_name, u.email as member_email,
                   s.name as staff_name,
                   b.name as branch_name, b.code as branch_code
            FROM transactions t
            LEFT JOIN users u ON t.user_id = u.id
            LEFT JOIN users s ON t.staff_id = s.id
            LEFT JOIN branches b ON t.branch_id = b.id
            {where_sql}
            ORDER BY t.created_at DESC
            LIMIT %s OFFSET %s
            """,
            params + [limit, offset],
        )
        transactions = cursor.fetchall()

        # Format decimals
        for trx in transactions:
            for key in ["subtotal", "discount_amount", "promo_discount", "voucher_discount", "points_discount", "subtotal_after_discount", "tax_amount", "service_charge_amount", "grand_total", "paid_amount", "refund_amount"]:
                if trx.get(key):
                    trx[key] = float(trx[key])
            trx["discount_breakdown"] = _parse_json(trx.get("discount_breakdown"))
            trx["payment_submitted"] = bool(trx.get("payment_submitted_at") or trx.get("payment_proof"))

        return {
            "success": True,
            "data": transactions,
            "summary": summary,
            "pagination": {
                "page": page,
                "limit": limit,
                "total": total,
                "total_pages": (total + limit - 1) // limit,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting transactions: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_TRANSACTIONS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()



REFUND_BOOKING_REASON = "Refund transaksi"


def _revert_discount_usages(cursor, transaction_id: int):
    """Kembalikan kuota promo/voucher yang dipakai transaksi ini."""
    cursor.execute(
        "SELECT id, discount_type, discount_id FROM discount_usages WHERE transaction_id = %s FOR UPDATE",
        (transaction_id,),
    )
    usages = cursor.fetchall()
    lock_discount_rows(
        cursor,
        promo_row_ids=[u["discount_id"] for u in usages if u["discount_type"] == "promo"],
        voucher_row_ids=[u["discount_id"] for u in usages if u["discount_type"] != "promo"],
    )
    for u in usages:
        table = "promos" if u["discount_type"] == "promo" else "vouchers"
        cursor.execute(
            f"UPDATE {table} SET usage_count = GREATEST(IFNULL(usage_count, 0) - 1, 0) WHERE id = %s",
            (u["discount_id"],),
        )
    if usages:
        cursor.execute("DELETE FROM discount_usages WHERE transaction_id = %s", (transaction_id,))
    return len(usages)


def _round_100(value: float) -> float:
    """Bulatkan ke kelipatan Rp 100 terdekat (setengah ke atas), tidak pernah negatif."""
    return float(max(0, math.floor(max(0.0, value) / 100.0 + 0.5) * 100))


def _refund_base_amount(transaction: dict) -> float:
    """Nominal yang benar-benar dibayar (paid_amount; transaksi lama → grand_total)."""
    paid = float(transaction.get("paid_amount") or 0)
    return paid if paid > 0 else float(transaction.get("grand_total") or 0)


def _membership_units(m: dict, details: dict, qty: int, today: date):
    """(total, terpakai, satuan) satu baris membership. Durasi: hari inklusif;
    visit-based: kunjungan."""
    if m["end_date"] is None:
        total = int(details.get("visit_quota") or 0) * qty
        if m.get("visit_remaining") is not None:
            total = max(total, int(m["visit_remaining"]))
            used = total - int(m["visit_remaining"])
        else:
            used = 0
        if m["status"] in ("expired", "cancelled"):
            used = total
        return total, max(0, used), "kunjungan"
    total = (m["end_date"] - m["start_date"]).days + 1
    if m["status"] in ("expired", "cancelled"):
        return total, total, "hari"
    ref_day = today
    if m["status"] == "frozen" and m.get("frozen_at"):
        # Hari-hari selama freeze tidak dihitung terpakai
        frozen_at = m["frozen_at"]
        ref_day = min(today, frozen_at.date() if isinstance(frozen_at, datetime) else frozen_at)
    used = (min(ref_day, m["end_date"]) - m["start_date"]).days + 1
    return total, max(0, min(total, used)), "hari"


def _build_refund_preview(cursor, transaction: dict) -> dict:
    """Saran nominal refund prorata per item (tidak mengunci / mengubah apa pun).

    - membership : hari terpakai (inklusif) vs total hari (visit-based: kunjungan)
    - class pass : kredit terpakai vs total (booking mendatang yang akan dibatalkan
                   refund tidak dihitung terpakai)
    - paket PT   : sesi terpakai (attended + no_show + booking yang sudah mulai) vs total
    - produk     : penuh (stok dikembalikan)
    Nilai item = bagian item dari nominal yang dibayar (proporsional subtotal item,
    sudah termasuk diskon transaksi & pajak). Dibulatkan ke Rp 100, tidak negatif.
    """
    transaction_id = transaction["id"]
    now = datetime.now()
    today = now.date()
    paid = _refund_base_amount(transaction)

    cursor.execute("SELECT * FROM transaction_items WHERE transaction_id = %s ORDER BY id", (transaction_id,))
    items = cursor.fetchall()
    # Bobot = harga bersih per baris (setelah semua potongan); data lama → subtotal
    def _net(i):
        return float(i["net_amount"]) if i.get("net_amount") is not None else float(i["subtotal"] or 0)

    subtotal_sum = sum(_net(i) for i in items)

    cursor.execute("SELECT * FROM member_memberships WHERE transaction_id = %s", (transaction_id,))
    memberships = cursor.fetchall()
    cursor.execute("SELECT * FROM member_class_passes WHERE transaction_id = %s", (transaction_id,))
    passes = cursor.fetchall()
    cursor.execute("SELECT * FROM member_pt_sessions WHERE transaction_id = %s", (transaction_id,))
    pt_sessions = cursor.fetchall()

    result_items = []
    for item in items:
        share = paid * _net(item) / subtotal_sum if subtotal_sum > 0 else 0.0
        metadata = _parse_json(item.get("metadata"), {}) or {}
        details = metadata.get("details", {}) or {}
        qty = max(1, int(item.get("quantity") or 1))
        total_units, used_units, note = None, None, None
        item_type = item["item_type"]

        if item_type == "membership":
            rows = [m for m in memberships if m["package_id"] == item["item_id"]]
            total_units = used_units = 0
            unit = "hari"
            for m in rows:
                t, u, unit = _membership_units(m, details, qty, today)
                total_units += t
                used_units += u
            note = f"Terpakai {used_units} dari {total_units} {unit}" if rows else "Membership tidak ditemukan"
        elif item_type == "class_pass":
            rows = [p for p in passes if p["class_package_id"] == item["item_id"]]
            total_units = used_units = 0
            for p in rows:
                total = int(p["total_classes"] or 0)
                if p["status"] == "expired":
                    used = total
                else:
                    cursor.execute(
                        """
                        SELECT COUNT(*) AS cnt FROM class_bookings cb
                        JOIN class_schedules cs ON cs.id = cb.schedule_id
                        WHERE cb.class_pass_id = %s AND cb.status = 'booked'
                          AND TIMESTAMP(cb.class_date, cs.start_time) > %s
                        """,
                        (p["id"], now),
                    )
                    future_booked = cursor.fetchone()["cnt"]
                    used = max(0, int(p["used_classes"] or 0) - future_booked)
                total_units += total
                used_units += min(total, used)
            note = f"Terpakai {used_units} dari {total_units} kelas" if rows else "Class pass tidak ditemukan"
        elif item_type == "pt_package":
            rows = [s for s in pt_sessions if s["pt_package_id"] == item["item_id"]]
            total_units = used_units = 0
            for s in rows:
                total = int(s["total_sessions"] or 0)
                if s["status"] == "expired":
                    used = total
                else:
                    cursor.execute(
                        """
                        SELECT COUNT(*) AS cnt FROM pt_bookings
                        WHERE member_pt_session_id = %s
                          AND (status IN ('attended', 'no_show')
                               OR (status = 'booked' AND TIMESTAMP(booking_date, start_time) <= %s))
                        """,
                        (s["id"], now),
                    )
                    used = cursor.fetchone()["cnt"]
                total_units += total
                used_units += min(total, used)
            note = f"Terpakai {used_units} dari {total_units} sesi" if rows else "Paket PT tidak ditemukan"
        elif item_type == "product":
            note = "Produk dikembalikan ke stok (refund penuh)"
        else:
            note = "Refund penuh"

        if total_units:
            suggested = share * (total_units - used_units) / total_units
        elif total_units == 0 and item_type in PACKAGE_ITEM_TYPES:
            suggested = 0.0
        else:
            suggested = share
        result_items.append({
            "item_type": item_type,
            "item_name": item["item_name"],
            "subtotal": float(item["subtotal"] or 0),
            "total_units": total_units,
            "used_units": used_units,
            "suggested_amount": _round_100(suggested),
            "note": note,
        })

    suggested_total = min(paid, sum(i["suggested_amount"] for i in result_items))
    return {
        "paid_amount": paid,
        "suggested_amount": suggested_total,
        "items": result_items,
    }


@router.get("/{transaction_id}/refund-preview")
def refund_preview(transaction_id: int, auth: dict = Depends(verify_bearer_token)):
    """Saran nominal refund prorata (hanya baca). Dipakai dialog refund CMS."""
    check_permission(auth, "transaction.update")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT * FROM transactions WHERE id = %s", (transaction_id,))
        transaction = cursor.fetchone()
        if transaction:
            _ensure_branch_access(cursor, auth, transaction["branch_id"])
        if not transaction or transaction["payment_status"] != "paid":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "TRANSACTION_NOT_FOUND", "message": "Transaksi tidak ditemukan atau sudah di-refund"},
            )
        return {"success": True, "data": _build_refund_preview(cursor, transaction)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error building refund preview: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "REFUND_PREVIEW_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


def _promote_waitlist_after_refund(sessions: set) -> None:
    """Promosi waitlist untuk kursi yang lepas karena refund. Dijalankan SETELAH
    refund di-commit, di koneksi/transaksi terpisah: gagal (termasuk deadlock /
    lock wait yang di-raise ulang oleh promote_sessions_waitlist) hanya dicatat dan
    tidak pernah membatalkan atau setengah-membatalkan refund."""
    if not sessions:
        return
    conn = None
    cursor = None
    try:
        from app.routers.cms.memberships import promote_sessions_after_commit

        # Koneksi baru: satu transaksi per sesi + retry deadlock/lock wait (helper domain B)
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        promote_sessions_after_commit(conn, cursor, sessions, "refund")
    except Exception as e:  # noqa: BLE001
        if conn is not None:
            try:
                conn.rollback()
            except Exception:  # noqa: BLE001
                pass
        logger.warning(f"Promosi waitlist setelah refund gagal ({sessions}): {e}", exc_info=True)
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


@router.post("/{transaction_id}/refund")
def refund_transaction(
    transaction_id: int,
    request: RefundRequest,
    auth: dict = Depends(verify_bearer_token),
):
    """Refund transaksi (PIN + alasan wajib; refund_amount opsional, default penuh).

    Semua perubahan dalam SATU transaksi DB (tidak pernah setengah jalan).
    Urutan kunci: baris transaksi → entitlement (membership, antrian membership,
    class pass, paket PT) → booking → stok → promo/voucher. class_schedules tidak
    dikunci; promosi waitlist dijalankan setelah commit di transaksi terpisah.
    Hanya booking yang BELUM mulai (tanggal+jam mulai > sekarang) yang dibatalkan.
    """
    check_permission(auth, "transaction.update")

    reason = (request.reason or "").strip()
    if not reason:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error_code": "REASON_REQUIRED", "message": "Alasan refund wajib diisi"},
        )

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    promote_sessions = set()

    try:
        # Verify PIN inline
        verify_pin_inline(cursor, conn, auth["user_id"], request.pin)

        # 1) Lock transaction row — cegah refund ganda bersamaan
        cursor.execute(
            "SELECT * FROM transactions WHERE id = %s FOR UPDATE",
            (transaction_id,),
        )
        transaction = cursor.fetchone()

        if transaction:
            _ensure_branch_access(cursor, auth, transaction["branch_id"])
        if not transaction or transaction["payment_status"] != "paid":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "TRANSACTION_NOT_FOUND", "message": "Transaksi tidak ditemukan atau sudah di-refund"},
            )

        paid = _refund_base_amount(transaction)
        refund_amount = paid if request.refund_amount is None else round(float(request.refund_amount), 2)
        if not (0 < refund_amount <= paid):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error_code": "INVALID_REFUND_AMOUNT",
                    "message": f"Nominal refund harus lebih dari 0 dan maksimal {_fmt_rp(paid)}",
                },
            )

        now = datetime.now()
        today = now.date()
        cancel_reason = f"Refund: {reason}"[:255]

        # Kunci member (urutan sama dengan approve: transaksi → member → stok)
        # supaya geser antrian membership tidak balapan dengan approve / unfreeze
        if transaction["user_id"]:
            cursor.execute("SELECT id FROM users WHERE id = %s FOR UPDATE", (transaction["user_id"],))

        # 2) Lock entitlement rows
        cursor.execute(
            """
            SELECT * FROM member_memberships
            WHERE transaction_id = %s AND status IN ('active', 'frozen')
            ORDER BY start_date DESC, id DESC
            FOR UPDATE
            """,
            (transaction_id,),
        )
        memberships = cursor.fetchall()
        membership_ids = [m["id"] for m in memberships]
        if memberships:
            # Membership antrian milik user yang sama (akan digeser maju)
            cursor.execute(
                """
                SELECT id FROM member_memberships
                WHERE user_id = %s AND status = 'active' AND start_date > %s
                ORDER BY id
                FOR UPDATE
                """,
                (transaction["user_id"], today),
            )
            cursor.fetchall()

        cursor.execute(
            "SELECT id FROM member_class_passes WHERE transaction_id = %s AND status = 'active' ORDER BY id FOR UPDATE",
            (transaction_id,),
        )
        pass_ids = [r["id"] for r in cursor.fetchall()]

        cursor.execute(
            "SELECT id FROM member_pt_sessions WHERE transaction_id = %s AND status = 'active' ORDER BY id FOR UPDATE",
            (transaction_id,),
        )
        pt_ids = [r["id"] for r in cursor.fetchall()]

        # Update status transaksi (guarded)
        cursor.execute(
            """
            UPDATE transactions
            SET payment_status = 'refunded', refund_amount = %s, refunded_at = %s, refunded_by = %s,
                refund_reason = %s, updated_at = %s
            WHERE id = %s AND payment_status = 'paid'
            """,
            (refund_amount, now, auth["user_id"], (reason or "")[:255] or None, now, transaction_id),
        )
        if cursor.rowcount != 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"error_code": "TRANSACTION_ALREADY_PROCESSED", "message": "Transaksi sudah diproses oleh admin lain"},
            )

        # Membership: batalkan, lalu geser membership antrian agar tidak ada jeda
        # (seperti unfreeze_membership_row, tapi mundur sebanyak sisa hari yang dihapus).
        # Diproses dari start_date terbaru supaya beberapa membership dalam satu
        # transaksi tetap bergeser dengan benar.
        shifted_memberships = 0
        for m in memberships:
            cursor.execute(
                """
                UPDATE member_memberships
                SET status = 'cancelled', cancelled_at = %s, cancellation_reason = %s, updated_at = %s
                WHERE id = %s
                """,
                (now, cancel_reason, now, m["id"]),
            )
            if m["end_date"] is None or m["end_date"] < today:
                continue
            removed_days = (m["end_date"] - max(m["start_date"], today)).days + 1
            if removed_days <= 0:
                continue
            ph = ",".join(["%s"] * len(membership_ids))
            cursor.execute(
                f"""
                UPDATE member_memberships
                SET start_date = DATE_SUB(start_date, INTERVAL %s DAY),
                    end_date = CASE WHEN end_date IS NULL THEN NULL
                                    ELSE DATE_SUB(end_date, INTERVAL %s DAY) END,
                    updated_at = %s
                WHERE user_id = %s AND id NOT IN ({ph})
                  AND status = 'active'
                  AND start_date > %s
                """,
                [removed_days, removed_days, now, m["user_id"]] + membership_ids + [m["end_date"]],
            )
            shifted_memberships += cursor.rowcount

        # 3) Booking: hanya yang belum mulai. SELECT biasa (tanpa kunci) untuk
        # menentukan kandidat, lalu UPDATE per id dengan guard status (mengunci
        # baris booking saja, bukan class_schedules).
        cancelled_bookings = {"class": 0, "pt": 0}
        class_conds, class_params = [], []
        if membership_ids:
            class_conds.append(f"cb.membership_id IN ({','.join(['%s'] * len(membership_ids))})")
            class_params += membership_ids
        if pass_ids:
            class_conds.append(f"cb.class_pass_id IN ({','.join(['%s'] * len(pass_ids))})")
            class_params += pass_ids
        if class_conds:
            cursor.execute(
                f"""
                SELECT cb.id, cb.schedule_id, cb.class_date
                FROM class_bookings cb
                JOIN class_schedules cs ON cs.id = cb.schedule_id
                WHERE ({' OR '.join(class_conds)})
                  AND cb.status = 'booked'
                  AND TIMESTAMP(cb.class_date, cs.start_time) > %s
                ORDER BY cb.id
                """,
                class_params + [now],
            )
            for b in cursor.fetchall():
                cursor.execute(
                    """
                    UPDATE class_bookings
                    SET status = 'cancelled', cancelled_at = %s, cancellation_reason = %s, updated_at = %s
                    WHERE id = %s AND status = 'booked'
                    """,
                    (now, REFUND_BOOKING_REASON, now, b["id"]),
                )
                if cursor.rowcount == 1:
                    cancelled_bookings["class"] += 1
                    promote_sessions.add((b["schedule_id"], b["class_date"]))

        if pass_ids:
            ph = ",".join(["%s"] * len(pass_ids))
            cursor.execute(
                f"UPDATE member_class_passes SET status = 'expired', updated_at = %s WHERE id IN ({ph})",
                [now] + pass_ids,
            )

        if pt_ids:
            ph = ",".join(["%s"] * len(pt_ids))
            # Batalkan booking PT yang belum mulai lewat helper domain PT (status
            # guard + cancelled_at), TANPA refund sesi karena paketnya di-refund.
            cursor.execute(
                f"""
                SELECT id FROM pt_bookings
                WHERE member_pt_session_id IN ({ph}) AND status = 'booked'
                  AND TIMESTAMP(booking_date, start_time) > %s
                ORDER BY id
                """,
                pt_ids + [now],
            )
            for b in cursor.fetchall():
                if cancel_pt_booking(cursor, b["id"], reason=REFUND_BOOKING_REASON, refund=False,
                                     cancelled_by="silent"):
                    cancelled_bookings["pt"] += 1
            # Baru setelah itu paket di-expire (refresh_package_status di helper
            # tidak boleh menimpa status expired ini).
            cursor.execute(
                f"UPDATE member_pt_sessions SET status = 'expired', updated_at = %s WHERE id IN ({ph})",
                [now] + pt_ids,
            )

        # 4) Kembalikan stok produk ke branch_product_stock cabang transaksi
        cursor.execute(
            "SELECT * FROM transaction_items WHERE transaction_id = %s AND item_type = 'product' ORDER BY item_id",
            (transaction_id,),
        )
        product_items = cursor.fetchall()
        rental_ids = _rental_product_ids(cursor, product_items)
        for item in product_items:
            if int(item["item_id"]) in rental_ids:
                continue  # sewa tidak memotong stok saat approve
            cursor.execute(
                "SELECT stock FROM branch_product_stock WHERE branch_id = %s AND product_id = %s FOR UPDATE",
                (transaction["branch_id"], item["item_id"]),
            )
            branch_row = cursor.fetchone()
            current_stock = branch_row["stock"] if branch_row else 0
            new_stock = current_stock + item["quantity"]

            if branch_row:
                cursor.execute(
                    "UPDATE branch_product_stock SET stock = stock + %s WHERE branch_id = %s AND product_id = %s",
                    (item["quantity"], transaction["branch_id"], item["item_id"]),
                )
            else:
                cursor.execute(
                    "INSERT INTO branch_product_stock (branch_id, product_id, stock, min_stock) VALUES (%s, %s, %s, 0)",
                    (transaction["branch_id"], item["item_id"], new_stock),
                )

            cursor.execute(
                """
                INSERT INTO product_stock_logs
                (product_id, branch_id, type, quantity, stock_before, stock_after, reference_type, reference_id, notes, created_by, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    item["item_id"], transaction["branch_id"], "in", item["quantity"], current_stock, new_stock,
                    "transaction", transaction_id, f"Refund: {reason}", auth["user_id"], now,
                ),
            )
            finance.safe_sync(cursor, finance.sync_stock_log, cursor.lastrowid)

        # 5) Revert promo/voucher usage
        reverted_discounts = _revert_discount_usages(cursor, transaction_id)
        points_result = points_on_refund(cursor, transaction, refund_amount, paid, auth["user_id"])
        finance.safe_sync(cursor, finance.sync_transaction, transaction_id)

        notify(
            cursor, transaction.get("user_id"), ntype="info", branch_id=transaction["branch_id"],
            title="Refund diproses",
            message=(f"Dana {fmt_rp(refund_amount)} untuk transaksi {transaction['transaction_code']} "
                     "dikembalikan. Paket/item terkait sudah dinonaktifkan."),
            data={"target": "transaction", "transaction_id": transaction_id},
        )

        conn.commit()
    except HTTPException:
        conn.rollback()
        cursor.close()
        conn.close()
        raise
    except Exception as e:
        conn.rollback()
        cursor.close()
        conn.close()
        logger.error(f"Error refunding transaction: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "REFUND_FAILED", "message": str(e)},
        )
    cursor.close()
    conn.close()

    # Kursi kelas yang lepas → promosikan waitlist (FIFO), setelah refund ter-commit
    _promote_waitlist_after_refund(promote_sessions)

    return {
        "success": True,
        "message": "Transaksi berhasil di-refund",
        "data": {
            "transaction_id": transaction_id,
            "payment_status": "refunded",
            "paid_amount": paid,
            "refund_amount": refund_amount,
            "refunded_at": now,
            "cancelled_memberships": len(membership_ids),
            "shifted_memberships": shifted_memberships,
            "cancelled_class_passes": len(pass_ids),
            "cancelled_pt_packages": len(pt_ids),
            "cancelled_class_bookings": cancelled_bookings["class"],
            "cancelled_pt_bookings": cancelled_bookings["pt"],
            "reverted_discount_usages": reverted_discounts,
            "points": points_result,
        },
    }



# ============== Approve / Reject Payment ==============

class ApproveRejectRequest(BaseModel):
    pin: Optional[str] = None
    reason: Optional[str] = None


def _membership_start_date(cursor, user_id: int) -> date:
    """Keputusan bisnis #2: membeli membership saat masih punya yang aktif/frozen
    → membership baru mulai sehari setelah end_date terakhir."""
    cursor.execute(
        """
        SELECT MAX(end_date) AS last_end FROM member_memberships
        WHERE user_id = %s AND status IN ('active', 'frozen') AND end_date IS NOT NULL AND end_date >= CURDATE()
        """,
        (user_id,),
    )
    row = cursor.fetchone()
    today = date.today()
    if row and row["last_end"]:
        return max(today, row["last_end"] + timedelta(days=1))
    return today


def inclusive_end_date(start: date, days: int) -> date:
    """Masa berlaku INKLUSIF hari mulai: paket N hari → berakhir start + (N-1) hari
    (Daily Pass: hari yang sama; 30 hari mulai 20 Des → berakhir 18 Jan)."""
    return start + timedelta(days=max(1, int(days)) - 1)


def _item_paid_share(item: dict, transaction: dict) -> float:
    """Bagian item dari total setelah diskon level transaksi (manual/promo/voucher),
    sebelum pajak = net_amount baris. Data lama: proporsional subtotal."""
    if item.get("net_amount") is not None:
        return float(item["net_amount"])
    item_subtotal = float(item.get("subtotal") or 0)
    trx_subtotal = float(transaction.get("subtotal") or 0)
    after = transaction.get("subtotal_after_discount")
    if trx_subtotal > 0 and after is not None:
        return item_subtotal * float(after) / trx_subtotal
    return item_subtotal


def _activate_items(cursor, transaction: dict, items: list, staff_user_id: int):
    """Aktifkan semua item transaksi. Stok dipotong dari CABANG TRANSAKSI
    (bukan header cabang approver).

    Keputusan bisnis #3 (quantity > 1):
      - membership durasi → SATU baris membership dengan durasi duration_days × qty
        (visit-based: visit_quota × qty, class_quota × qty)
      - class pass → SATU pass dengan class_count × qty kelas, masa berlaku valid_days × qty
      - PT package → SATU paket dengan session_count × qty sesi, masa berlaku valid_days × qty
    Masa berlaku inklusif hari mulai (lihat inclusive_end_date).
    """
    branch_id = transaction["branch_id"]
    target_user_id = transaction["user_id"]
    transaction_id = transaction["id"]
    now = datetime.now()

    if target_user_id and any(i["item_type"] in PACKAGE_ITEM_TYPES for i in items):
        # Serialisasi aktivasi per member (hitung tanggal mulai membership berurutan)
        cursor.execute("SELECT id FROM users WHERE id = %s FOR UPDATE", (target_user_id,))

    # Produk sewa tidak memotong stok (sama dengan cek stok saat checkout)
    rental_ids = _rental_product_ids(cursor, items)
    # Kunci stok semua produk sekaligus, urut product_id (sama dengan cek stok
    # checkout & refund) supaya dua transaksi berisi produk yang sama tidak deadlock
    stock_ids = sorted({
        int(i["item_id"]) for i in items
        if i["item_type"] == "product" and int(i["item_id"]) not in rental_ids
    })
    if stock_ids:
        ph = ",".join(["%s"] * len(stock_ids))
        cursor.execute(
            f"SELECT product_id FROM branch_product_stock WHERE branch_id = %s AND product_id IN ({ph}) "
            "ORDER BY product_id FOR UPDATE",
            [branch_id] + stock_ids,
        )
        cursor.fetchall()

    for item in items:
        metadata = _parse_json(item.get("metadata"), {}) or {}
        details = metadata.get("details", {}) or {}
        qty = max(1, int(item.get("quantity") or 1))

        if item["item_type"] == "product" and int(item["item_id"]) in rental_ids:
            pass  # sewa: tanpa mutasi stok
        elif item["item_type"] == "product":
            cursor.execute(
                "SELECT stock FROM branch_product_stock WHERE branch_id = %s AND product_id = %s FOR UPDATE",
                (branch_id, item["item_id"]),
            )
            stock_row = cursor.fetchone()
            current_stock = stock_row["stock"] if stock_row else 0

            cursor.execute(
                "UPDATE branch_product_stock SET stock = stock - %s WHERE branch_id = %s AND product_id = %s AND stock >= %s",
                (item["quantity"], branch_id, item["item_id"], item["quantity"]),
            )
            if cursor.rowcount == 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "error_code": "INSUFFICIENT_STOCK",
                        "message": f"Stok {item['item_name']} tidak mencukupi di cabang transaksi",
                    },
                )

            cursor.execute(
                """
                INSERT INTO product_stock_logs
                (product_id, branch_id, type, quantity, stock_before, stock_after, reference_type, reference_id, created_by, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    item["item_id"], branch_id, "out", item["quantity"], current_stock,
                    current_stock - item["quantity"], "transaction", transaction_id, staff_user_id, now,
                ),
            )
            finance.safe_sync(cursor, finance.sync_stock_log, cursor.lastrowid)

        elif item["item_type"] == "membership" and target_user_id:
            end_date_m = None
            visit_remaining = None
            if details.get("visit_quota"):
                start_date_m = date.today()
                visit_remaining = int(details["visit_quota"]) * qty
            else:
                start_date_m = _membership_start_date(cursor, target_user_id)
                if details.get("duration_days"):
                    end_date_m = inclusive_end_date(start_date_m, int(details["duration_days"]) * qty)
            class_remaining = int(details["class_quota"]) * qty if details.get("class_quota") else None
            # auto_renew: dari metadata item (member checkout / job auto-renew domain F)
            # atau transaksi lama yang hanya menyimpannya di notes.
            auto_renew = 1 if metadata.get("auto_renew") else 0

            membership_code = f"MBR-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
            cursor.execute(
                """
                INSERT INTO member_memberships
                (user_id, package_id, transaction_id, membership_code, start_date, end_date,
                 visit_remaining, class_remaining, status, auto_renew, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    target_user_id, item["item_id"], transaction_id, membership_code, start_date_m, end_date_m,
                    visit_remaining, class_remaining, "active", auto_renew, now,
                ),
            )

        elif item["item_type"] == "class_pass" and target_user_id:
            start_date_c = date.today()
            expire_date_c = inclusive_end_date(start_date_c, int(details.get("valid_days") or 30) * qty)
            cursor.execute(
                """
                INSERT INTO member_class_passes
                (user_id, class_package_id, transaction_id, total_classes, used_classes,
                 start_date, expire_date, status, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    target_user_id, item["item_id"], transaction_id, int(details.get("class_count") or 1) * qty, 0,
                    start_date_c, expire_date_c, "active", now,
                ),
            )

        elif item["item_type"] == "pt_package" and target_user_id:
            start_date_p = date.today()
            expire_date_p = inclusive_end_date(start_date_p, int(details.get("valid_days") or 90) * qty)
            trainer_id = metadata.get("trainer_id") or details.get("trainer_id")
            total_sessions = int(details.get("session_count") or 1) * qty
            # Harga yang DIBAYAR per sesi (dasar komisi trainer), setelah diskon
            price_per_session = round(_item_paid_share(item, transaction) / total_sessions, 2)
            cursor.execute(
                """
                INSERT INTO member_pt_sessions
                (user_id, pt_package_id, transaction_id, trainer_id, total_sessions, price_per_session,
                 used_sessions, start_date, expire_date, status, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    target_user_id, item["item_id"], transaction_id, trainer_id,
                    total_sessions, price_per_session, 0, start_date_p, expire_date_p, "active", now,
                ),
            )


def _record_discount_usages(cursor, transaction: dict):
    """Catat pemakaian promo/voucher saat approve. Kuota dicek ulang di bawah
    lock; kalau sudah habis → 409 dengan pesan jelas (admin bisa menolak)."""
    transaction_id = transaction["id"]
    user_id = transaction["user_id"]
    now = datetime.now()

    promo_ids = dedupe_promo_ids(_parse_json(transaction.get("promo_ids"), []) or [])
    voucher_codes = normalize_voucher_codes(_parse_json(transaction.get("voucher_codes"), []) or [])
    breakdown = _parse_json(transaction.get("discount_breakdown"), {}) or {}
    promo_amounts = {int(p["id"]): float(p.get("amount") or 0) for p in breakdown.get("promos", []) if p.get("id") is not None}
    voucher_amounts = {str(v["code"]).upper(): float(v.get("amount") or 0) for v in breakdown.get("vouchers", []) if v.get("code")}

    # Fallback untuk transaksi lama tanpa breakdown: bagi rata
    promo_total = float(transaction.get("promo_discount") or 0)
    voucher_total = float(transaction.get("voucher_discount") or 0)
    if promo_ids and not promo_amounts:
        if promo_total <= 0:
            promo_ids = []
        else:
            promo_amounts = {pid: round(promo_total / len(promo_ids), 2) for pid in promo_ids}
    if voucher_codes and not voucher_amounts:
        if voucher_total <= 0:
            voucher_codes = []
        else:
            voucher_amounts = {c: round(voucher_total / len(voucher_codes), 2) for c in voucher_codes}

    def conflict(msg):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error_code": "DISCOUNT_LIMIT_REACHED", "message": msg + ". Tolak transaksi ini lalu buat ulang tanpa diskon tersebut."},
        )

    lock_discount_rows(cursor, promo_ids, voucher_codes)
    for pid in promo_ids:
        cursor.execute("SELECT id, name, usage_limit, usage_count, per_user_limit FROM promos WHERE id = %s FOR UPDATE", (pid,))
        promo = cursor.fetchone()
        if not promo:
            continue
        per_user_limit = promo.get("per_user_limit") or 0
        if per_user_limit > 0 and user_id:
            if count_discount_usages(cursor, "promo", pid, user_id, exclude_transaction_id=transaction_id) >= per_user_limit:
                conflict(f"Promo '{promo['name']}' sudah mencapai batas penggunaan member ini")
        cursor.execute(
            "UPDATE promos SET usage_count = IFNULL(usage_count, 0) + 1 WHERE id = %s AND (usage_limit IS NULL OR IFNULL(usage_count, 0) < usage_limit)",
            (pid,),
        )
        if cursor.rowcount != 1:
            conflict(f"Kuota promo '{promo['name']}' sudah habis")
        cursor.execute(
            """
            INSERT INTO discount_usages (discount_type, discount_id, user_id, transaction_id, discount_amount, used_at)
            VALUES ('promo', %s, %s, %s, %s, %s)
            """,
            (pid, user_id, transaction_id, promo_amounts.get(pid, 0), now),
        )

    for vcode in voucher_codes:
        cursor.execute("SELECT id, code, usage_limit, usage_count, is_single_use FROM vouchers WHERE code = %s FOR UPDATE", (vcode,))
        voucher = cursor.fetchone()
        if not voucher:
            continue
        if voucher.get("is_single_use") and user_id:
            if count_discount_usages(cursor, "voucher", voucher["id"], user_id, exclude_transaction_id=transaction_id) > 0:
                conflict(f"Voucher {voucher['code']} sudah pernah digunakan member ini")
        cursor.execute(
            "UPDATE vouchers SET usage_count = IFNULL(usage_count, 0) + 1 WHERE id = %s AND (usage_limit IS NULL OR IFNULL(usage_count, 0) < usage_limit)",
            (voucher["id"],),
        )
        if cursor.rowcount != 1:
            conflict(f"Kuota voucher {voucher['code']} sudah habis")
        cursor.execute(
            """
            INSERT INTO discount_usages (discount_type, discount_id, user_id, transaction_id, discount_amount, used_at)
            VALUES ('voucher', %s, %s, %s, %s, %s)
            """,
            (voucher["id"], user_id, transaction_id, voucher_amounts.get(vcode.upper(), 0), now),
        )


def _ensure_branch_access(cursor, auth: dict, branch_id) -> None:
    """Staff/role terbatas hanya boleh memproses transaksi di cabangnya sendiri."""
    scope = get_user_branch_scope(auth["user_id"], cursor)
    if scope.get("restricted") and branch_id not in (scope.get("allowed") or []):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error_code": "BRANCH_FORBIDDEN", "message": "Anda tidak memiliki akses ke cabang ini"},
        )


def _check_payment_approve(auth: dict) -> None:
    """Setujui/tolak pembayaran: `transaction.approve` (kasir) atau
    `transaction.update` (admin). Refund tetap hanya transaction.update."""
    perms = auth.get("permission") or []
    if (auth.get("role_name") or "").lower() == "superadmin" or "transaction.approve" in perms:
        return
    check_permission(auth, "transaction.update")


def _lock_pending_transaction(cursor, transaction_id: int):
    cursor.execute("SELECT * FROM transactions WHERE id = %s FOR UPDATE", (transaction_id,))
    transaction = cursor.fetchone()
    if not transaction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error_code": "TRANSACTION_NOT_FOUND", "message": "Transaksi tidak ditemukan"},
        )
    if transaction["payment_status"] != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error_code": "TRANSACTION_NOT_PENDING",
                "message": "Transaksi sudah diproses sebelumnya (status bukan pending)",
            },
        )
    return transaction


def _rental_product_ids(cursor, items) -> set:
    ids = sorted({int(i["item_id"]) for i in items if i["item_type"] == "product"})
    if not ids:
        return set()
    cursor.execute(
        f"SELECT id FROM products WHERE is_rental = 1 AND id IN ({','.join(['%s'] * len(ids))})",
        ids,
    )
    return {r["id"] for r in cursor.fetchall()}


def _complete_payment(cursor, transaction: dict, staff_user_id: int) -> None:
    """Jalur tunggal pelunasan transaksi pending (dipakai approve-payment dan
    checkout POS tunai): aktifkan item + potong stok cabang transaksi, catat
    pemakaian promo/voucher, lalu tandai 'paid' (guarded). Baris transaksi harus
    sudah dikunci (_lock_pending_transaction). Caller yang commit."""
    transaction_id = transaction["id"]
    cursor.execute("SELECT * FROM transaction_items WHERE transaction_id = %s", (transaction_id,))
    items = cursor.fetchall()

    _activate_items(cursor, transaction, items, staff_user_id)
    _record_discount_usages(cursor, transaction)
    # Poin: potong poin yang dipakai, beri poin belanja, cek referral
    points_on_payment_completed(cursor, transaction)

    now = datetime.now()
    cursor.execute(
        """
        UPDATE transactions
        SET payment_status = 'paid', paid_amount = grand_total, paid_at = %s,
            approved_by = %s, approved_at = %s, updated_at = %s
        WHERE id = %s AND payment_status = 'pending'
        """,
        # Pelaku cukup di approved_by (catatan tetap milik kasir/pelanggan)
        (now, staff_user_id, now, now, transaction_id),
    )
    if cursor.rowcount != 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error_code": "TRANSACTION_NOT_PENDING", "message": "Transaksi sudah diproses sebelumnya (status bukan pending)"},
        )
    # Keuangan: kas masuk + pendapatan, pajak & poin (catatan otomatis)
    finance.safe_sync(cursor, finance.sync_transaction, transaction_id)


@router.post("/{transaction_id}/approve-payment")
def approve_payment(
    transaction_id: int,
    request: ApproveRejectRequest = ApproveRejectRequest(),
    auth: dict = Depends(verify_bearer_token),
):
    """Approve pending payment — activate items, deduct stock (cabang transaksi), mark as paid"""
    _check_payment_approve(auth)

    if not request.pin:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error_code": "PIN_REQUIRED", "message": "PIN diperlukan untuk menyetujui pembayaran"},
        )

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Verify PIN inline
        verify_pin_inline(cursor, conn, auth["user_id"], request.pin)

        # Lock transaction — cegah approve/reject/refund bersamaan
        transaction = _lock_pending_transaction(cursor, transaction_id)
        _ensure_branch_access(cursor, auth, transaction["branch_id"])

        _complete_payment(cursor, transaction, auth["user_id"])
        notify(
            cursor, transaction.get("user_id"), ntype="success", branch_id=transaction["branch_id"],
            title="Pembayaran disetujui",
            message=(f"Pembayaran {transaction['transaction_code']} ({fmt_rp(transaction['grand_total'])}) "
                     "sudah diverifikasi. Paket kamu sudah aktif."),
            data={"target": "transaction", "transaction_id": transaction_id},
        )

        conn.commit()

        return {
            "success": True,
            "message": "Pembayaran berhasil disetujui, item telah diaktifkan",
            "data": {"transaction_id": transaction_id, "payment_status": "paid"},
        }

    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error approving payment: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "APPROVE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/{transaction_id}/reject-payment")
def reject_payment(
    transaction_id: int,
    request: ApproveRejectRequest = ApproveRejectRequest(),
    auth: dict = Depends(verify_bearer_token),
):
    """Reject pending payment — mark as failed (failure_type='rejected').
    Tidak butuh PIN (tidak ada item yang diaktifkan / uang yang berpindah),
    tetapi wajib permission transaction.update."""
    _check_payment_approve(auth)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        locked = _lock_pending_transaction(cursor, transaction_id)
        _ensure_branch_access(cursor, auth, locked["branch_id"])

        reason_text = ((request.reason or "").strip() or "Pembayaran ditolak")[:255]
        now = datetime.now()
        cursor.execute(
            """
            UPDATE transactions
            SET payment_status = 'failed', failure_type = %s, failure_reason = %s, failed_at = %s,
                failed_by = %s, updated_at = %s
            WHERE id = %s AND payment_status = 'pending'
            """,
            (FAILURE_REJECTED, reason_text, now, auth["user_id"], now, transaction_id),
        )
        if cursor.rowcount != 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"error_code": "TRANSACTION_NOT_PENDING", "message": "Transaksi sudah diproses sebelumnya (status bukan pending)"},
            )
        # Sesi bayar online yang masih terbuka ikut dihentikan (DB; Midtrans setelah commit)
        from app.services import transaction_gateway as tg
        stale_sessions = tg.void_pending(cursor, transaction_id)
        notify(
            cursor, locked.get("user_id"), ntype="error", branch_id=locked["branch_id"],
            title="Pembayaran ditolak",
            message=f"Pembayaran {locked['transaction_code']} ditolak: {reason_text}.",
            data={"target": "transaction", "transaction_id": transaction_id},
        )

        conn.commit()
        tg.expire_after_commit(stale_sessions)

        return {
            "success": True,
            "message": "Pembayaran ditolak",
        }

    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error rejecting payment: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "REJECT_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


# ============== Bayar online di kasir (Midtrans) ==============

def _cms_gateway(transaction_id: int, auth: dict, fn):
    from app.services import transaction_gateway as tg

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    stale = []
    try:
        cursor.execute("SELECT branch_id FROM transactions WHERE id = %s", (transaction_id,))
        t = cursor.fetchone()
        if not t:
            raise HTTPException(status_code=404, detail={"error_code": "TRANSACTION_NOT_FOUND",
                                                          "message": "Transaksi tidak ditemukan"})
        _ensure_branch_access(cursor, auth, t["branch_id"])
        data, stale = fn(cursor)
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Midtrans kasir error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail={"error_code": "ONLINE_PAYMENT_FAILED", "message": str(e)})
    finally:
        cursor.close()
        conn.close()
    tg.expire_after_commit(stale)
    return {"success": True, "data": data}


@router.post("/{transaction_id}/midtrans")
def cms_start_online_payment(transaction_id: int, auth: dict = Depends(verify_bearer_token)):
    """Kasir: buka halaman bayar Midtrans (QRIS / VA / e-wallet / kartu) untuk transaksi pending."""
    check_permission(auth, "transaction.create")
    from app.services import transaction_gateway as tg
    return _cms_gateway(transaction_id, auth, lambda c: tg.start(c, transaction_id, auth["user_id"], staff=True))


@router.post("/{transaction_id}/midtrans/check")
def cms_check_online_payment(transaction_id: int, auth: dict = Depends(verify_bearer_token)):
    """Kasir: cek status pembayaran online terbaru (lunas otomatis bila sudah dibayar)."""
    if not has_permission(auth, "transaction.create"):
        check_permission(auth, "transaction.view")
    from app.services import transaction_gateway as tg
    return _cms_gateway(transaction_id, auth, lambda c: tg.check(c, transaction_id))
