"""
Keuangan sederhana di atas pembukuan berpasangan (double-entry).

Baris jurnal (fin_lines) selalu ke salah satu:
  - account_id  : akun kas / bank / e-wallet (aset kas)
  - category_id : kategori (pendapatan / beban / modal / kewajiban / aset sistem)
Setiap entri seimbang (total debit == total kredit), sehingga Neraca selalu
seimbang dan Laba Rugi cocok dengan Arus Kas.

Catatan OTOMATIS (source_type + source_id unik, bisa dihitung ulang kapan saja):
  transaction     : penjualan lunas   Dr Kas (grand total) + Dr Kewajiban Poin (poin dipakai)
                                       Cr Pendapatan per jenis item, Cr Pajak Terutang, Cr Service Charge
  refund          : kebalikan penjualan secara proporsional (nominal refund)
  point           : poin didapat / referral / penyesuaian / ditarik / hangus
                    (Beban Program Poin ↔ Kewajiban Poin; hangus → Pendapatan Poin Hangus)
  stock_log       : produk berharga modal > 0 — HPP saat terjual, persediaan masuk/keluar;
                    pembelian stok dibayar dari akun (harga modal 0 → beban Pembelian Stok)
  stock_opening   : stok yang sudah ada sebelum tercatat di log (nilai awal persediaan)
  account_opening : saldo awal akun kas / bank
Catatan MANUAL (source_type 'manual'): uang keluar/masuk, modal, setor pajak,
transfer antar akun, penyesuaian kas. Tidak diedit — dibatalkan (void) dengan alasan.

Hitung ulang semua catatan otomatis:  ./venv/bin/python -m app.services.finance rebuild
"""
import logging
from datetime import date, datetime, timedelta
from decimal import Decimal

from fastapi import HTTPException, status

logger = logging.getLogger(__name__)

AUTO_SOURCES = ("transaction", "refund", "point", "stock_log", "stock_opening", "cost_change", "account_opening")
REVENUE_BY_ITEM = {
    "membership": "revenue_membership",
    "class_pass": "revenue_class_pass",
    "pt_package": "revenue_pt_package",
    "product": "revenue_product",
    "rental": "revenue_rental",
    "service": "revenue_service",
}
# Poin: redeem & return sudah termasuk di entri penjualan / refund
POINT_TYPES_BOOKED = ("earn", "referral", "adjust", "clawback", "expire")
STOCK_OPENING_ID = 1000  # source_id = product_id * 1000 + branch_id
# Baris akun yang benar-benar uang (kas / bank / e-wallet); akun utang (payable) bukan kas
CASH_LINE_SQL = "l.account_id IN (SELECT id FROM fin_accounts WHERE type <> 'payable')"


def _err(code: int, error_code: str, message: str) -> HTTPException:
    return HTTPException(status_code=code, detail={"error_code": error_code, "message": message})


def _num(v) -> float:
    return float(v or 0)


def _day(v):
    if v is None:
        return date.today()
    return v.date() if isinstance(v, datetime) else v


# ─────────────────────────────────────────────
# Lookup
# ─────────────────────────────────────────────

def category_id(cursor, system_key: str) -> int:
    cursor.execute("SELECT id FROM fin_categories WHERE system_key = %s", (system_key,))
    row = cursor.fetchone()
    if not row:
        raise RuntimeError(f"Kategori sistem '{system_key}' tidak ada (jalankan migrasi keuangan)")
    return row["id"]


def fallback_account_id(cursor):
    cursor.execute(
        "SELECT id FROM fin_accounts ORDER BY is_active DESC, (type = 'cash') DESC, sort_order, id LIMIT 1"
    )
    row = cursor.fetchone()
    return row["id"] if row else None


def account_for_method(cursor, code, branch_id):
    """Akun tujuan metode bayar: akun khusus cabang → akun default → akun kas pertama."""
    cursor.execute(
        """
        SELECT COALESCE(pa.account_id, po.default_account_id) AS account_id
        FROM payment_options po
        LEFT JOIN payment_option_accounts pa ON pa.payment_option_id = po.id AND pa.branch_id = %s
        WHERE po.code = %s
        """,
        (branch_id, code),
    )
    row = cursor.fetchone()
    return (row and row["account_id"]) or fallback_account_id(cursor)


def ensure_payment_option(cursor, code: str, channel: str) -> dict:
    """Metode bayar harus aktif & tampil di kanal itu ('pos' / 'member')."""
    cursor.execute("SELECT * FROM payment_options WHERE code = %s", (code,))
    row = cursor.fetchone()
    flag = "show_pos" if channel == "pos" else "show_member"
    if not row or not row["is_active"] or not row[flag]:
        raise _err(status.HTTP_400_BAD_REQUEST, "PAYMENT_METHOD_UNAVAILABLE", "Metode pembayaran tidak tersedia")
    return row


# ─────────────────────────────────────────────
# Posting
# ─────────────────────────────────────────────

def post_entry(cursor, *, entry_date, kind, lines, source_type="manual", source_id=None, branch_id=None,
               account_id=None, category_id_=None, amount=0, direction="none", description=None,
               attachment=None, created_by=None) -> int:
    """Simpan satu entri jurnal. lines: [(account_id|None, category_id|None, debit, credit)].
    Baris 0 dibuang; selisih pembulatan ≤ Rp1 tidak boleh ada (raise)."""
    clean = [(a, c, round(float(d or 0), 2), round(float(k or 0), 2)) for a, c, d, k in lines]
    clean = [l for l in clean if l[2] or l[3]]
    if not clean:
        return 0
    td, tc = round(sum(l[2] for l in clean), 2), round(sum(l[3] for l in clean), 2)
    if abs(td - tc) > 0.001:
        raise RuntimeError(f"Jurnal tidak seimbang ({source_type}#{source_id}): debit {td} ≠ kredit {tc}")
    cursor.execute(
        """
        INSERT INTO fin_entries (entry_date, branch_id, kind, source_type, source_id, account_id, category_id,
                                 amount, direction, description, attachment, created_by, created_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (_day(entry_date), branch_id, kind, source_type, source_id, account_id, category_id_,
         round(float(amount or 0), 2), direction, (description or None) and description[:255],
         attachment, created_by, datetime.now()),
    )
    entry_id = cursor.lastrowid
    cursor.executemany(
        "INSERT INTO fin_lines (entry_id, account_id, category_id, debit, credit) VALUES (%s, %s, %s, %s, %s)",
        [(entry_id, a, c, d, k) for a, c, d, k in clean],
    )
    return entry_id


def delete_auto(cursor, source_type: str, source_id: int) -> None:
    cursor.execute("DELETE FROM fin_entries WHERE source_type = %s AND source_id = %s", (source_type, source_id))


def safe_sync(cursor, fn, *args) -> None:
    """Jalankan sinkronisasi keuangan tanpa pernah menggagalkan aksi utama
    (penjualan / refund / stok). Gagal → dibatalkan ke savepoint & dicatat;
    'hitung ulang' memperbaikinya kemudian."""
    try:
        cursor.execute("SAVEPOINT fin_sync")
        fn(cursor, *args)
        cursor.execute("RELEASE SAVEPOINT fin_sync")
    except Exception as e:  # noqa: BLE001
        try:
            cursor.execute("ROLLBACK TO SAVEPOINT fin_sync")
        except Exception:  # noqa: BLE001
            pass
        logger.error("Sinkronisasi keuangan gagal (%s%s): %s", getattr(fn, "__name__", fn), args, e, exc_info=True)


# ─────────────────────────────────────────────
# Penjualan & refund
# ─────────────────────────────────────────────

def _revenue_by_category(cursor, transaction_id: int) -> dict:
    cursor.execute(
        """
        SELECT ti.item_type, ti.net_amount, ti.subtotal, ti.points_discount_amount, p.is_rental
        FROM transaction_items ti
        LEFT JOIN products p ON ti.item_type = 'product' AND p.id = ti.item_id
        WHERE ti.transaction_id = %s
        """,
        (transaction_id,),
    )
    out = {}
    for it in cursor.fetchall():
        key = "revenue_rental" if it["item_type"] == "product" and it["is_rental"] else \
            REVENUE_BY_ITEM.get(it["item_type"], "other_income")
        base = it["net_amount"] if it["net_amount"] is not None else it["subtotal"]
        out[key] = out.get(key, 0.0) + _num(base) + _num(it["points_discount_amount"])
    return out


def sync_transaction(cursor, transaction_id: int) -> None:
    """(Ulang) catat penjualan & refund satu transaksi sesuai statusnya sekarang."""
    delete_auto(cursor, "transaction", transaction_id)
    delete_auto(cursor, "refund", transaction_id)
    cursor.execute("SELECT * FROM transactions WHERE id = %s", (transaction_id,))
    t = cursor.fetchone()
    if not t or t["payment_status"] not in ("paid", "refunded"):
        return

    cash_account = account_for_method(cursor, t["payment_method"], t["branch_id"])
    revenue = _revenue_by_category(cursor, transaction_id)
    tax, sc = _num(t["tax_amount"]), _num(t["service_charge_amount"])
    grand = _num(t["paid_amount"]) or _num(t["grand_total"])
    points = _num(t.get("points_discount"))
    # Selisih pembulatan (data lama) → baris pendapatan terbesar
    diff = round(grand + points - tax - sc - sum(revenue.values()), 2)
    if revenue and diff:
        biggest = max(revenue, key=revenue.get)
        revenue[biggest] += diff
    elif diff:
        revenue["other_income"] = diff

    lines = [(cash_account, None, grand, 0), (None, category_id(cursor, "points_liability"), points, 0)]
    lines += [(None, category_id(cursor, k), 0, v) for k, v in revenue.items()]
    lines += [(None, category_id(cursor, "tax_payable"), 0, tax),
              (None, category_id(cursor, "income_service_charge"), 0, sc)]
    post_entry(
        cursor, entry_date=t["paid_at"] or t["created_at"], kind="sale", lines=lines,
        source_type="transaction", source_id=transaction_id, branch_id=t["branch_id"],
        account_id=cash_account, amount=grand, direction="in",
        description=f"Penjualan {t['transaction_code']}",
    )

    if t["payment_status"] != "refunded":
        return
    refund = _num(t["refund_amount"])
    ratio = refund / grand if grand else 1.0
    cursor.execute(
        "SELECT COALESCE(SUM(delta), 0) AS n FROM point_ledger WHERE transaction_id = %s AND type = 'return'",
        (transaction_id,),
    )
    returned = _num(cursor.fetchone()["n"])
    tax_r, sc_r = round(tax * ratio), round(sc * ratio)
    revenue_r_total = refund + returned - tax_r - sc_r
    total_rev = sum(revenue.values()) or 1
    keys = list(revenue)
    rev_lines, used = [], 0.0
    for i, k in enumerate(keys):
        v = round(revenue_r_total - used, 2) if i == len(keys) - 1 else round(revenue_r_total * revenue[k] / total_rev, 2)
        used += v
        rev_lines.append((None, category_id(cursor, k), v, 0))
    lines = rev_lines + [
        (None, category_id(cursor, "tax_payable"), tax_r, 0),
        (None, category_id(cursor, "income_service_charge"), sc_r, 0),
        (cash_account, None, 0, refund),
        (None, category_id(cursor, "points_liability"), 0, returned),
    ]
    post_entry(
        cursor, entry_date=t["refunded_at"] or datetime.now(), kind="refund", lines=lines,
        source_type="refund", source_id=transaction_id, branch_id=t["branch_id"],
        account_id=cash_account, amount=refund, direction="out",
        description=f"Refund {t['transaction_code']}",
    )


# ─────────────────────────────────────────────
# Poin
# ─────────────────────────────────────────────

def sync_point_row(cursor, ledger_id: int) -> None:
    delete_auto(cursor, "point", ledger_id)
    cursor.execute(
        """
        SELECT pl.*, t.branch_id AS trx_branch, u.default_branch_id, u.name AS member_name
        FROM point_ledger pl
        LEFT JOIN transactions t ON t.id = pl.transaction_id
        LEFT JOIN users u ON u.id = pl.user_id
        WHERE pl.id = %s
        """,
        (ledger_id,),
    )
    r = cursor.fetchone()
    if not r or r["type"] not in POINT_TYPES_BOOKED or not r["delta"]:
        return
    amount = abs(_num(r["delta"]))
    liability = category_id(cursor, "points_liability")
    if r["type"] == "expire":
        other = category_id(cursor, "income_points_expired")
    else:
        other = category_id(cursor, "points_expense")
    if r["delta"] > 0:   # poin bertambah: beban ↑, kewajiban ↑
        lines = [(None, other, amount, 0), (None, liability, 0, amount)]
    else:                # poin berkurang (ditarik / hangus / dikurangi)
        lines = [(None, liability, amount, 0), (None, other, 0, amount)]
    post_entry(
        cursor, entry_date=r["created_at"], kind="points", lines=lines, source_type="point", source_id=ledger_id,
        branch_id=r["trx_branch"] or r["default_branch_id"], amount=amount,
        description=f"Poin {r['type']} · {r['member_name'] or ''}".strip(" ·"),
    )


# ─────────────────────────────────────────────
# Stok & persediaan
# ─────────────────────────────────────────────

def sync_stock_log(cursor, log_id: int) -> None:
    delete_auto(cursor, "stock_log", log_id)
    cursor.execute(
        """
        SELECT l.*, p.name AS product_name, COALESCE(l.unit_cost, p.cost_price, 0) AS cost, p.is_rental
        FROM product_stock_logs l JOIN products p ON p.id = l.product_id
        WHERE l.id = %s
        """,
        (log_id,),
    )
    l = cursor.fetchone()
    if not l or l["is_rental"]:
        return
    if l["unit_cost"] is None:
        # Snapshot harga modal saat kejadian (sekali; hitung ulang memakai nilai ini)
        cursor.execute("UPDATE product_stock_logs SET unit_cost = %s WHERE id = %s", (l["cost"], log_id))
    qty = int(l["quantity"] or 0)
    value = round(qty * _num(l["cost"]), 2)
    inbound = l["type"] == "in" or (l["type"] == "adjustment" and l["stock_after"] > l["stock_before"])
    paid = _num(l.get("fin_amount"))
    account = l.get("fin_account_id")
    inventory = category_id(cursor, "inventory")
    common = dict(entry_date=l["created_at"], source_type="stock_log", source_id=log_id, branch_id=l["branch_id"])

    if value <= 0:
        # Produk tanpa harga modal: hanya pembelian yang dibayar dari akun (beban)
        if inbound and account and paid > 0:
            post_entry(cursor, kind="purchase", lines=[
                (None, category_id(cursor, "stock_purchase"), paid, 0), (account, None, 0, paid),
            ], account_id=account, category_id_=category_id(cursor, "stock_purchase"), amount=paid,
                direction="out", description=f"Pembelian stok {l['product_name']} ×{qty}", **common)
        return

    if l["reference_type"] == "transaction":
        cogs = category_id(cursor, "cogs")
        lines = [(None, inventory, value, 0), (None, cogs, 0, value)] if inbound else \
            [(None, cogs, value, 0), (None, inventory, 0, value)]
        post_entry(cursor, kind="stock", lines=lines, amount=value,
                   description=f"HPP {l['product_name']} ×{qty}" + (" (refund)" if inbound else ""), **common)
        return

    if inbound and account and paid > 0:
        # Pembelian: persediaan senilai harga modal; selisih harga beli → HPP
        diff = round(paid - value, 2)
        cogs = category_id(cursor, "cogs")
        lines = [(None, inventory, value, 0), (account, None, 0, paid),
                 (None, cogs, diff if diff > 0 else 0, -diff if diff < 0 else 0)]
        post_entry(cursor, kind="purchase", lines=lines, account_id=account, category_id_=inventory, amount=paid,
                   direction="out", description=f"Pembelian stok {l['product_name']} ×{qty}", **common)
    elif inbound:
        post_entry(cursor, kind="stock", lines=[
            (None, inventory, value, 0), (None, category_id(cursor, "opening_equity"), 0, value),
        ], amount=value, description=f"Stok masuk {l['product_name']} ×{qty}", **common)
    else:
        post_entry(cursor, kind="stock", lines=[
            (None, category_id(cursor, "stock_loss"), value, 0), (None, inventory, 0, value),
        ], amount=value, description=f"Stok keluar {l['product_name']} ×{qty}", **common)


def sync_product_inventory(cursor, product_id: int) -> None:
    """Hitung ulang semua catatan persediaan satu produk dari data tersimpan
    (harga modal per kejadian, bukan harga modal terbaru)."""
    cursor.execute("SELECT id FROM product_stock_logs WHERE product_id = %s ORDER BY id", (product_id,))
    for r in cursor.fetchall():
        sync_stock_log(cursor, r["id"])
    cursor.execute("SELECT id FROM product_cost_changes WHERE product_id = %s ORDER BY id", (product_id,))
    for r in cursor.fetchall():
        sync_cost_change(cursor, r["id"])
    _sync_stock_opening(cursor, product_id)


def record_cost_change(cursor, product_id: int, old_cost, new_cost, user_id=None) -> None:
    """Harga modal diubah: catat sisa stok tiap cabang saat ini & nilai ulang
    selisihnya di tanggal perubahan. Riwayat (HPP bulan lalu) tidak berubah."""
    old_cost, new_cost = _num(old_cost), _num(new_cost)
    if round(old_cost - new_cost, 2) == 0:
        return
    cursor.execute("SELECT is_rental FROM products WHERE id = %s", (product_id,))
    p = cursor.fetchone()
    if not p or p["is_rental"]:
        return
    cursor.execute(
        "SELECT branch_id, stock FROM branch_product_stock WHERE product_id = %s AND stock > 0", (product_id,)
    )
    for s in cursor.fetchall():
        cursor.execute(
            """
            INSERT INTO product_cost_changes (product_id, branch_id, quantity, old_cost, new_cost, changed_by, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (product_id, s["branch_id"], s["stock"], old_cost, new_cost, user_id, datetime.now()),
        )
        sync_cost_change(cursor, cursor.lastrowid)


def sync_cost_change(cursor, change_id: int) -> None:
    delete_auto(cursor, "cost_change", change_id)
    cursor.execute(
        """
        SELECT c.*, p.name AS product_name FROM product_cost_changes c
        JOIN products p ON p.id = c.product_id WHERE c.id = %s
        """,
        (change_id,),
    )
    c = cursor.fetchone()
    if not c:
        return
    old, new = _num(c["old_cost"]), _num(c["new_cost"])
    value = round(abs(new - old) * int(c["quantity"]), 2)
    if not value:
        return
    inventory = category_id(cursor, "inventory")
    # Mulai / berhenti memakai harga modal = penilaian awal (modal), bukan untung/rugi
    other = category_id(cursor, "opening_equity" if not old or not new else "stock_loss")
    lines = [(None, inventory, value, 0), (None, other, 0, value)] if new > old else \
        [(None, other, value, 0), (None, inventory, 0, value)]
    post_entry(cursor, entry_date=c["created_at"], kind="stock", lines=lines, source_type="cost_change",
               source_id=change_id, branch_id=c["branch_id"], amount=value,
               description=f"Penyesuaian harga modal {c['product_name']} ({int(old):,} → {int(new):,})".replace(",", "."))


def _sync_stock_opening(cursor, product_id: int) -> None:
    """Stok yang sudah ada sebelum tercatat di log → nilai awal persediaan."""
    cursor.execute(
        "DELETE FROM fin_entries WHERE source_type = 'stock_opening' AND source_id DIV %s = %s",
        (STOCK_OPENING_ID, product_id),
    )
    # Harga modal awal = sebelum perubahan pertama (perubahan dinilai terpisah)
    cursor.execute(
        """
        SELECT p.name, p.is_rental,
               COALESCE((SELECT c.old_cost FROM product_cost_changes c WHERE c.product_id = p.id
                         ORDER BY c.id LIMIT 1), p.cost_price, 0) AS cost
        FROM products p WHERE p.id = %s
        """,
        (product_id,),
    )
    p = cursor.fetchone()
    if not p or p["is_rental"] or _num(p["cost"]) <= 0:
        return
    cursor.execute(
        """
        SELECT s.branch_id, s.stock,
               COALESCE((SELECT SUM(CASE WHEN l.stock_after >= l.stock_before THEN l.quantity ELSE -l.quantity END)
                         FROM product_stock_logs l WHERE l.product_id = s.product_id AND l.branch_id = s.branch_id), 0)
                 AS logged,
               (SELECT MIN(l.created_at) FROM product_stock_logs l
                WHERE l.product_id = s.product_id AND l.branch_id = s.branch_id) AS first_log
        FROM branch_product_stock s WHERE s.product_id = %s
        """,
        (product_id,),
    )
    stocks = cursor.fetchall()
    inventory, opening = category_id(cursor, "inventory"), category_id(cursor, "opening_equity")
    for s in stocks:
        qty = int(s["stock"] or 0) - int(s["logged"] or 0)
        if qty == 0:
            continue
        value = round(abs(qty) * _num(p["cost"]), 2)
        lines = [(None, inventory, value, 0), (None, opening, 0, value)] if qty > 0 else \
            [(None, opening, value, 0), (None, inventory, 0, value)]
        post_entry(cursor, entry_date=(s["first_log"] or datetime.now()) - timedelta(seconds=1), kind="opening",
                   lines=lines, source_type="stock_opening", source_id=product_id * STOCK_OPENING_ID + s["branch_id"],
                   branch_id=s["branch_id"], amount=value, description=f"Saldo awal persediaan {p['name']}")


# ─────────────────────────────────────────────
# Saldo awal akun
# ─────────────────────────────────────────────

def sync_account_opening(cursor, account_id: int) -> None:
    delete_auto(cursor, "account_opening", account_id)
    cursor.execute("SELECT * FROM fin_accounts WHERE id = %s", (account_id,))
    a = cursor.fetchone()
    amount = _num(a and a["opening_balance"])
    if not a or not amount:
        return
    if a["type"] == "payable":
        amount = -amount  # saldo awal utang = kredit akun utang
    opening = category_id(cursor, "opening_equity")
    lines = [(account_id, None, amount, 0), (None, opening, 0, amount)] if amount > 0 else \
        [(None, opening, -amount, 0), (account_id, None, 0, -amount)]
    post_entry(cursor, entry_date=a["opening_date"] or _day(a["created_at"]), kind="opening", lines=lines,
               source_type="account_opening", source_id=account_id, branch_id=a["branch_id"],
               account_id=account_id, amount=abs(amount), direction="in" if amount > 0 else "out",
               description=f"Saldo awal {a['name']}")


# ─────────────────────────────────────────────
# Hitung ulang
# ─────────────────────────────────────────────

def rebuild_all(cursor) -> dict:
    """Hapus & buat ulang semua catatan otomatis dari data sumber. Catatan
    manual tidak disentuh."""
    cursor.execute(
        f"DELETE FROM fin_entries WHERE source_type IN ({','.join(['%s'] * len(AUTO_SOURCES))})", AUTO_SOURCES
    )
    counts = {}
    cursor.execute("SELECT id FROM fin_accounts ORDER BY id")
    for r in cursor.fetchall():
        sync_account_opening(cursor, r["id"])
    cursor.execute("SELECT id FROM transactions WHERE payment_status IN ('paid', 'refunded') ORDER BY id")
    ids = [r["id"] for r in cursor.fetchall()]
    for tid in ids:
        sync_transaction(cursor, tid)
    counts["transactions"] = len(ids)
    cursor.execute(
        f"SELECT id FROM point_ledger WHERE type IN ({','.join(['%s'] * len(POINT_TYPES_BOOKED))}) ORDER BY id",
        POINT_TYPES_BOOKED,
    )
    ids = [r["id"] for r in cursor.fetchall()]
    for pid in ids:
        sync_point_row(cursor, pid)
    counts["points"] = len(ids)
    cursor.execute("SELECT id FROM products ORDER BY id")
    ids = [r["id"] for r in cursor.fetchall()]
    for pid in ids:
        sync_product_inventory(cursor, pid)
    counts["products"] = len(ids)
    cursor.execute(
        f"SELECT COUNT(*) AS n FROM fin_entries WHERE source_type IN ({','.join(['%s'] * len(AUTO_SOURCES))})",
        AUTO_SOURCES,
    )
    counts["entries"] = cursor.fetchone()["n"]
    return counts


# ─────────────────────────────────────────────
# Catatan manual
# ─────────────────────────────────────────────

MANUAL_KINDS = ("expense", "income", "capital", "tax", "transfer", "adjustment")


def create_manual(cursor, data: dict, user_id: int) -> int:
    """data: kind, entry_date, account_id, amount, category_id?, to_account_id?,
    direction? ('in'/'out' untuk capital & adjustment), description, attachment, branch_id?"""
    kind = data["kind"]
    amount = round(float(data["amount"]), 2)
    if kind not in MANUAL_KINDS:
        raise _err(400, "INVALID_KIND", "Jenis catatan tidak dikenal")
    if amount <= 0:
        raise _err(400, "INVALID_AMOUNT", "Nominal harus lebih dari 0")

    account = _active_account(cursor, data.get("account_id"))
    # Cabang catatan: dipilih di form, atau Umum/Pusat (general=True → NULL).
    # Akun milik cabang hanya boleh dipakai untuk cabang itu.
    branch_id = None if data.get("general") else (data.get("branch_id") or account["branch_id"])
    _check_account_branch(cursor, account, branch_id)
    # Akun utang hanya untuk Uang Keluar (beli secara utang) & Transfer (bayar utang)
    if account["type"] == "payable" and kind not in ("expense", "transfer"):
        raise _err(400, "PAYABLE_NOT_ALLOWED", "Akun utang hanya untuk uang keluar atau transfer")
    cat = None
    direction = "out"

    if kind in ("expense", "income"):
        cat = _category(cursor, data.get("category_id"), kind)
        direction = "in" if kind == "income" else "out"
    elif kind == "capital":
        direction = data.get("direction") or "in"
        cat = {"id": category_id(cursor, "capital_in" if direction == "in" else "capital_out")}
    elif kind == "tax":
        cat = {"id": category_id(cursor, "tax_payable")}
    elif kind == "adjustment":
        direction = data.get("direction") or "in"
        cat = {"id": category_id(cursor, "cash_difference")}
    elif kind == "transfer":
        to = _active_account(cursor, data.get("to_account_id"))
        if to["id"] == account["id"]:
            raise _err(400, "SAME_ACCOUNT", "Akun asal dan tujuan tidak boleh sama")
        # Ke akun utang = bayar utang; dari akun utang = terima pinjaman
        debt = "payable" in (account["type"], to["type"])
        kind_ = "debt" if debt else "transfer"
        desc = data.get("description") or (
            f"Bayar {to['name']}" if to["type"] == "payable" else
            f"Pinjaman {account['name']}" if debt else f"Transfer {account['name']} → {to['name']}"
        )
        to_branch = to["branch_id"] or branch_id
        common = dict(entry_date=data["entry_date"], amount=amount, direction="none", description=desc,
                      attachment=data.get("attachment"), created_by=user_id)
        if to_branch == branch_id:
            return post_entry(cursor, kind=kind_, lines=[(to["id"], None, amount, 0), (account["id"], None, 0, amount)],
                              branch_id=branch_id, account_id=account["id"], **common)
        # Antar cabang: dipecah 2 catatan (keluar di cabang asal, masuk di cabang
        # tujuan) lewat pos "Antar Cabang" → tiap cabang tetap seimbang
        inter = category_id(cursor, "interbranch")
        out_id = post_entry(cursor, kind=kind_, lines=[(None, inter, amount, 0), (account["id"], None, 0, amount)],
                            branch_id=branch_id, account_id=account["id"], category_id_=inter, **common)
        in_id = post_entry(cursor, kind=kind_, lines=[(to["id"], None, amount, 0), (None, inter, 0, amount)],
                           branch_id=to_branch, account_id=to["id"], category_id_=inter, **common)
        cursor.execute("UPDATE fin_entries SET pair_id = %s WHERE id = %s", (in_id, out_id))
        cursor.execute("UPDATE fin_entries SET pair_id = %s WHERE id = %s", (out_id, in_id))
        return out_id

    lines = [(account["id"], None, amount, 0), (None, cat["id"], 0, amount)] if direction == "in" else \
        [(None, cat["id"], amount, 0), (account["id"], None, 0, amount)]
    return post_entry(
        cursor, entry_date=data["entry_date"], kind=kind, lines=lines, branch_id=branch_id,
        account_id=account["id"], category_id_=cat["id"], amount=amount, direction=direction,
        description=data.get("description"), attachment=data.get("attachment"), created_by=user_id,
    )


def void_entry(cursor, entry_id: int, reason: str, user_id: int) -> None:
    cursor.execute("SELECT * FROM fin_entries WHERE id = %s FOR UPDATE", (entry_id,))
    e = cursor.fetchone()
    if not e:
        raise _err(404, "ENTRY_NOT_FOUND", "Catatan tidak ditemukan")
    if e["source_type"] != "manual":
        raise _err(400, "AUTO_ENTRY", "Catatan otomatis tidak bisa dibatalkan (ubah dari sumbernya)")
    if e["voided_at"]:
        raise _err(409, "ALREADY_VOIDED", "Catatan sudah dibatalkan")
    # Transfer antar cabang: kedua catatannya ikut dibatalkan
    cursor.execute(
        "UPDATE fin_entries SET voided_at = %s, voided_by = %s, void_reason = %s "
        "WHERE (id = %s OR id = %s) AND voided_at IS NULL",
        (datetime.now(), user_id, reason[:255], entry_id, e.get("pair_id") or entry_id),
    )


def _check_account_branch(cursor, account: dict, branch_id) -> None:
    """Akun milik cabang tertentu hanya untuk catatan cabang itu."""
    if account["branch_id"] and account["branch_id"] != branch_id:
        cursor.execute("SELECT name FROM branches WHERE id = %s", (account["branch_id"],))
        b = cursor.fetchone()
        raise _err(400, "ACCOUNT_OTHER_BRANCH",
                   f"Akun {account['name']} milik cabang {b['name'] if b else '-'}; pilih cabang itu")


def _active_account(cursor, account_id) -> dict:
    cursor.execute("SELECT * FROM fin_accounts WHERE id = %s", (account_id,))
    a = cursor.fetchone()
    if not a or not a["is_active"]:
        raise _err(400, "ACCOUNT_UNAVAILABLE", "Akun kas / bank tidak ditemukan atau nonaktif")
    return a


# Kategori aset yang dipilih lewat form Uang Keluar (beli alat → harta, bukan beban)
EXPENSE_FORM_ASSETS = ("fixed_assets",)


def entry_kind_of(category: dict) -> str:
    """Form catat tempat kategori ini dipilih ('income' / 'expense' / jenisnya)."""
    return "expense" if category.get("system_key") in EXPENSE_FORM_ASSETS else category["kind"]


def _category(cursor, cat_id, kind) -> dict:
    cursor.execute("SELECT * FROM fin_categories WHERE id = %s", (cat_id,))
    c = cursor.fetchone()
    if not c or not c["is_active"] or entry_kind_of(c) != kind:
        raise _err(400, "CATEGORY_UNAVAILABLE", "Kategori tidak sesuai atau nonaktif")
    return c


# ─────────────────────────────────────────────
# Laporan
# ─────────────────────────────────────────────

def _where(alias="e", branch_id=None, start=None, end=None, before=None):
    sql, params = [f"{alias}.voided_at IS NULL"], []
    if branch_id == "general":
        sql.append(f"{alias}.branch_id IS NULL")  # Umum / Pusat
    elif branch_id:
        sql.append(f"{alias}.branch_id = %s")
        params.append(branch_id)
    if start:
        sql.append(f"{alias}.entry_date >= %s")
        params.append(start)
    if end:
        sql.append(f"{alias}.entry_date <= %s")
        params.append(end)
    if before:
        sql.append(f"{alias}.entry_date < %s")
        params.append(before)
    return " AND ".join(sql), params


def account_balances(cursor, as_of=None, branch_id=None) -> list:
    where, params = _where(branch_id=branch_id, end=as_of)
    cursor.execute(
        f"""
        SELECT a.id, a.name, a.type, a.branch_id, a.account_number, a.is_active, b.name AS branch_name,
               COALESCE(SUM(l.debit - l.credit), 0) AS balance
        FROM fin_accounts a
        LEFT JOIN branches b ON b.id = a.branch_id
        LEFT JOIN fin_lines l ON l.account_id = a.id
             AND l.entry_id IN (SELECT e.id FROM fin_entries e WHERE {where})
        GROUP BY a.id ORDER BY a.sort_order, a.id
        """,
        params,
    )
    rows = cursor.fetchall()
    for r in rows:
        # Akun utang: saldo = utang yang belum dibayar (kredit - debit, positif)
        r["is_payable"] = r["type"] == "payable"
        r["balance"] = -_num(r["balance"]) if r["is_payable"] else _num(r["balance"])
    return rows


def _category_totals(cursor, kinds, **kw) -> list:
    where, params = _where(**kw)
    cursor.execute(
        f"""
        SELECT c.id, c.name, c.kind, c.system_key, c.cash_flow_group,
               COALESCE(SUM(l.debit), 0) AS debit, COALESCE(SUM(l.credit), 0) AS credit
        FROM fin_lines l
        JOIN fin_entries e ON e.id = l.entry_id
        JOIN fin_categories c ON c.id = l.category_id
        WHERE {where} AND c.kind IN ({','.join(['%s'] * len(kinds))})
        GROUP BY c.id ORDER BY c.sort_order, c.name
        """,
        params + list(kinds),
    )
    rows = cursor.fetchall()
    for r in rows:
        natural_debit = r["kind"] in ("expense", "asset")
        r["amount"] = round(_num(r["debit"]) - _num(r["credit"]) if natural_debit
                            else _num(r["credit"]) - _num(r["debit"]), 2)
        del r["debit"], r["credit"]
    return [r for r in rows if r["amount"]]


def profit_loss(cursor, start, end, branch_id=None) -> dict:
    rows = _category_totals(cursor, ("income", "expense"), branch_id=branch_id, start=start, end=end)
    income = [r for r in rows if r["kind"] == "income"]
    cogs = [r for r in rows if r["system_key"] == "cogs"]
    expense = [r for r in rows if r["kind"] == "expense" and r["system_key"] != "cogs"]
    t_income = round(sum(r["amount"] for r in income), 2)
    t_cogs = round(sum(r["amount"] for r in cogs), 2)
    t_expense = round(sum(r["amount"] for r in expense), 2)
    return {
        "income": income, "total_income": t_income,
        "cogs": cogs, "total_cogs": t_cogs,
        "gross_profit": round(t_income - t_cogs, 2),
        "expenses": expense, "total_expenses": t_expense,
        "net_profit": round(t_income - t_cogs - t_expense, 2),
    }


def balance_sheet(cursor, as_of, branch_id=None) -> dict:
    accounts = [a for a in account_balances(cursor, as_of=as_of, branch_id=branch_id)
                if a["balance"] or (a["is_active"] and (not branch_id or a["branch_id"] in (None, branch_id)))]
    cats = _category_totals(cursor, ("asset", "liability", "equity"), branch_id=branch_id, end=as_of)
    # Laba ditahan = laba s/d akhir tahun lalu; laba tahun berjalan = 1 Jan s/d as_of
    def _profit(**kw):
        rows = _category_totals(cursor, ("income", "expense"), branch_id=branch_id, **kw)
        return round(sum(r["amount"] if r["kind"] == "income" else -r["amount"] for r in rows), 2)

    year_start = date(_day(as_of).year, 1, 1)
    retained = _profit(before=year_start)
    current = _profit(start=year_start, end=as_of)
    assets = [{"name": a["name"], "amount": a["balance"], "group": "cash"} for a in accounts if not a["is_payable"]] + \
        [{"name": c["name"], "amount": c["amount"], "group": "other"} for c in cats if c["kind"] == "asset"]
    liabilities = [{"name": a["name"], "amount": a["balance"]} for a in accounts if a["is_payable"]] + \
        [{"name": c["name"], "amount": c["amount"]} for c in cats if c["kind"] == "liability"]
    equity = [{"name": c["name"], "amount": c["amount"]} for c in cats if c["kind"] == "equity"]
    equity.append({"name": "Laba Ditahan", "amount": retained})
    equity.append({"name": f"Laba Tahun Berjalan ({year_start.year})", "amount": current})
    t_assets = round(sum(a["amount"] for a in assets), 2)
    t_liab = round(sum(l["amount"] for l in liabilities), 2)
    t_equity = round(sum(e["amount"] for e in equity), 2)
    return {
        "as_of": str(as_of), "assets": assets, "total_assets": t_assets,
        "liabilities": liabilities, "total_liabilities": t_liab,
        "equity": equity, "total_equity": t_equity,
        "balanced": abs(t_assets - t_liab - t_equity) < 0.01,
    }


CASH_FLOW_LABELS = {
    "sale": ("Penerimaan penjualan", "operating"),
    "refund": ("Refund penjualan", "operating"),
    "purchase": ("Pembelian stok", "operating"),
    "tax": ("Setor pajak", "operating"),
    "opening": ("Saldo awal akun", "financing"),
}


def cash_flow(cursor, start, end, branch_id=None, account_id=None) -> dict:
    acc_sql = " AND l.account_id = %s" if account_id else f" AND {CASH_LINE_SQL}"
    acc_params = [account_id] if account_id else []
    where, params = _where(branch_id=branch_id, before=start)
    cursor.execute(
        f"SELECT COALESCE(SUM(l.debit - l.credit), 0) AS n FROM fin_lines l JOIN fin_entries e ON e.id = l.entry_id "
        f"WHERE {where}{acc_sql}",
        params + acc_params,
    )
    opening = _num(cursor.fetchone()["n"])
    where, params = _where(branch_id=branch_id, start=start, end=end)
    cursor.execute(
        f"""
        SELECT e.kind, c.name AS category_name, c.cash_flow_group, c.system_key,
               SUM(l.debit - l.credit) AS net
        FROM fin_lines l
        JOIN fin_entries e ON e.id = l.entry_id
        LEFT JOIN fin_categories c ON c.id = e.category_id
        WHERE {where}{acc_sql}
        GROUP BY e.kind, c.id
        """,
        params + acc_params,
    )
    groups = {"operating": [], "investing": [], "financing": []}
    for r in cursor.fetchall():
        net = round(_num(r["net"]), 2)
        if not net:
            continue
        if r["system_key"] == "interbranch":
            label, group = ("Masuk dari cabang lain" if net > 0 else "Kirim ke cabang lain"), "financing"
        elif r["kind"] == "transfer":
            label, group = ("Transfer masuk" if net > 0 else "Transfer keluar"), "financing"
        elif r["kind"] == "debt":
            label, group = ("Terima pinjaman", "financing") if net > 0 else ("Bayar utang", "operating")
        elif r["kind"] in CASH_FLOW_LABELS:
            label, group = CASH_FLOW_LABELS[r["kind"]]
        else:
            label, group = r["category_name"] or r["kind"], r["cash_flow_group"] or "operating"
        groups[group].append({"name": label, "amount": net})
    totals = {g: round(sum(i["amount"] for i in items), 2) for g, items in groups.items()}
    net_change = round(sum(totals.values()), 2)
    return {
        "opening_balance": round(opening, 2), "groups": groups, "totals": totals,
        "net_change": net_change, "closing_balance": round(opening + net_change, 2),
    }


if __name__ == "__main__":
    import sys

    from app.db import get_db_connection

    logging.basicConfig(level=logging.INFO)
    if sys.argv[1:] != ["rebuild"]:
        print("Usage: python -m app.services.finance rebuild")
        sys.exit(1)
    conn = get_db_connection()
    cur = conn.cursor(dictionary=True)
    try:
        print(rebuild_all(cur))
        conn.commit()
    finally:
        cur.close()
        conn.close()
