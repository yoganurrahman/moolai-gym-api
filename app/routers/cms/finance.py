"""
Keuangan (CMS): akun kas & bank, kategori, metode bayar dinamis, catatan
uang masuk / keluar, dan laporan Laba Rugi, Neraca, Arus Kas.

Izin:
  finance.view       : lihat mutasi & laporan
  finance.manage     : catat semua jenis, batalkan, pengaturan, hitung ulang
  finance.petty_cash : catat UANG KELUAR dari akun kas cabangnya sendiri (wajib foto nota)
"""
import logging
import os
import uuid
from datetime import date, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field

from app.db import get_db_connection
from app.middleware import check_permission, get_user_branch_scope, has_permission, verify_bearer_token
from app.services import finance
from app.utils.image_convert import WEBP_EXT, ImageConvertError, convert_to_webp, validate_upload_type

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/finance", tags=["CMS - Finance"])

ICONS = ("cash", "bank", "qris", "card", "wallet", "other")


# ============== Models ==============

class AccountIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    type: str = Field("cash", pattern=r"^(cash|bank|ewallet|payable)$")
    branch_id: Optional[int] = None
    account_number: Optional[str] = Field(None, max_length=60)
    account_holder: Optional[str] = Field(None, max_length=100)
    opening_balance: float = 0
    opening_date: Optional[date] = None
    is_active: bool = True
    sort_order: int = 0


class CategoryIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    kind: str = Field(..., pattern=r"^(income|expense)$")
    cash_flow_group: str = Field("operating", pattern=r"^(operating|investing|financing)$")
    is_active: bool = True
    sort_order: int = 0


class BranchAccount(BaseModel):
    branch_id: int
    account_id: int


class PaymentOptionIn(BaseModel):
    code: Optional[str] = Field(None, pattern=r"^[a-z0-9_]{2,30}$")  # hanya saat membuat
    name: str = Field(..., min_length=2, max_length=60)
    icon: str = Field("other", pattern=r"^(cash|bank|qris|card|wallet|other)$")
    instructions: Optional[str] = Field(None, max_length=2000)
    default_account_id: Optional[int] = None
    show_pos: bool = True
    show_member: bool = True
    is_active: bool = True
    sort_order: int = 0
    branch_accounts: List[BranchAccount] = []


class EntryIn(BaseModel):
    kind: str = Field(..., pattern=r"^(expense|income|capital|tax|transfer|adjustment)$")
    entry_date: date
    account_id: int
    amount: float = Field(..., gt=0)
    category_id: Optional[int] = None
    to_account_id: Optional[int] = None
    direction: Optional[str] = Field(None, pattern=r"^(in|out)$")
    branch_id: Optional[int] = None
    general: bool = False  # Umum / Pusat (tidak masuk cabang mana pun)
    description: Optional[str] = Field(None, max_length=255)
    attachment: Optional[str] = Field(None, max_length=255)


class VoidIn(BaseModel):
    reason: str = Field(..., min_length=3, max_length=255)


# ============== Helpers ==============

def _fail(e: Exception, code: str):
    logger.error(f"{code}: {e}", exc_info=True)
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                         detail={"error_code": code, "message": str(e)})


def _run(fn, *, write=False):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        result = fn(cursor)
        if write:
            conn.commit()
        return result
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        raise _fail(e, "FINANCE_FAILED")
    finally:
        cursor.close()
        conn.close()


def _money(rows, *keys):
    for r in rows:
        for k in keys:
            if r.get(k) is not None:
                r[k] = float(r[k])
    return rows


# ============== Akun ==============

@router.get("/accounts")
def list_accounts(auth: dict = Depends(verify_bearer_token)):
    """Akun + saldo saat ini. Kas kecil (tanpa finance.view) hanya melihat akun kas cabangnya."""
    if not has_permission(auth, "finance.view"):
        check_permission(auth, "finance.petty_cash")

    def run(cursor):
        rows = finance.account_balances(cursor)
        cursor.execute("SELECT id, account_holder, opening_balance, opening_date, sort_order FROM fin_accounts")
        extra = {r["id"]: r for r in cursor.fetchall()}
        for r in rows:
            e = extra.get(r["id"], {})
            r.update(account_holder=e.get("account_holder"), opening_balance=float(e.get("opening_balance") or 0),
                     opening_date=e.get("opening_date"), sort_order=e.get("sort_order"))
        if not has_permission(auth, "finance.view"):
            branch = get_user_branch_scope(auth["user_id"], cursor)["default"]
            rows = [r for r in rows if r["type"] == "cash" and r["is_active"] and r["branch_id"] in (branch, None)]
            for r in rows:
                r.pop("balance", None)
        return {"success": True, "data": rows}
    return _run(run)


def _save_account(cursor, request: AccountIn, account_id=None):
    values = (request.name.strip(), request.type, request.branch_id, request.account_number,
              request.account_holder, request.opening_balance, request.opening_date,
              1 if request.is_active else 0, request.sort_order)
    if account_id:
        cursor.execute(
            """
            UPDATE fin_accounts SET name=%s, type=%s, branch_id=%s, account_number=%s, account_holder=%s,
                   opening_balance=%s, opening_date=%s, is_active=%s, sort_order=%s WHERE id=%s
            """,
            values + (account_id,),
        )
        if not cursor.rowcount:
            cursor.execute("SELECT id FROM fin_accounts WHERE id = %s", (account_id,))
            if not cursor.fetchone():
                raise HTTPException(404, {"error_code": "ACCOUNT_NOT_FOUND", "message": "Akun tidak ditemukan"})
    else:
        cursor.execute(
            """
            INSERT INTO fin_accounts (name, type, branch_id, account_number, account_holder, opening_balance,
                                      opening_date, is_active, sort_order)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            values,
        )
        account_id = cursor.lastrowid
    finance.sync_account_opening(cursor, account_id)
    return {"success": True, "message": "Akun disimpan", "data": {"id": account_id}}


@router.post("/accounts")
def create_account(request: AccountIn, auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "finance.manage")
    return _run(lambda c: _save_account(c, request), write=True)


@router.put("/accounts/{account_id}")
def update_account(account_id: int, request: AccountIn, auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "finance.manage")
    return _run(lambda c: _save_account(c, request, account_id), write=True)


# ============== Kategori ==============

@router.get("/categories")
def list_categories(auth: dict = Depends(verify_bearer_token)):
    if not has_permission(auth, "finance.view"):
        check_permission(auth, "finance.petty_cash")

    def run(cursor):
        cursor.execute("SELECT * FROM fin_categories ORDER BY FIELD(kind, 'income', 'expense', 'equity', "
                       "'liability', 'asset'), sort_order, name")
        rows = cursor.fetchall()
        for r in rows:
            r["is_system"] = r["system_key"] is not None
            # Kategori sistem yang tidak boleh dipilih manual (diisi otomatis)
            r["entry_kind"] = finance.entry_kind_of(r)
            r["selectable"] = r["entry_kind"] in ("income", "expense") and r["system_key"] not in (
                "revenue_membership", "revenue_class_pass", "revenue_pt_package", "revenue_product",
                "revenue_rental", "revenue_service", "income_service_charge", "income_points_expired",
                "cogs", "points_expense", "cash_difference")
        return {"success": True, "data": rows}
    return _run(run)


def _save_category(cursor, request: CategoryIn, category_id=None):
    if category_id:
        cursor.execute("SELECT * FROM fin_categories WHERE id = %s", (category_id,))
        c = cursor.fetchone()
        if not c:
            raise HTTPException(404, {"error_code": "CATEGORY_NOT_FOUND", "message": "Kategori tidak ditemukan"})
        # Kategori bawaan sistem terkunci; hanya kategori buatan user yang bisa diubah
        if c["system_key"]:
            raise HTTPException(400, {"error_code": "SYSTEM_CATEGORY",
                                      "message": "Kategori bawaan sistem tidak bisa diubah"})
        cursor.execute(
            "UPDATE fin_categories SET name=%s, kind=%s, cash_flow_group=%s, is_active=%s, sort_order=%s WHERE id=%s",
            (request.name.strip(), request.kind, request.cash_flow_group, 1 if request.is_active else 0,
             request.sort_order, category_id),
        )
    else:
        cursor.execute(
            "INSERT INTO fin_categories (name, kind, cash_flow_group, is_active, sort_order) VALUES (%s, %s, %s, %s, %s)",
            (request.name.strip(), request.kind, request.cash_flow_group, 1 if request.is_active else 0,
             request.sort_order or 100),
        )
        category_id = cursor.lastrowid
    return {"success": True, "message": "Kategori disimpan", "data": {"id": category_id}}


@router.post("/categories")
def create_category(request: CategoryIn, auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "finance.manage")
    return _run(lambda c: _save_category(c, request), write=True)


@router.put("/categories/{category_id}")
def update_category(category_id: int, request: CategoryIn, auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "finance.manage")
    return _run(lambda c: _save_category(c, request, category_id), write=True)


# ============== Metode bayar ==============

def payment_options_rows(cursor, channel: Optional[str] = None):
    sql = """
        SELECT po.*, a.name AS default_account_name FROM payment_options po
        LEFT JOIN fin_accounts a ON a.id = po.default_account_id
    """
    if channel == "pos":
        sql += " WHERE po.is_active = 1 AND po.show_pos = 1"
    elif channel == "member":
        sql += " WHERE po.is_active = 1 AND po.show_member = 1"
    cursor.execute(sql + " ORDER BY po.sort_order, po.id")
    rows = cursor.fetchall()
    for r in rows:
        for k in ("show_pos", "show_member", "is_active"):
            r[k] = bool(r[k])
    return rows


@router.get("/payment-options")
def list_payment_options(channel: Optional[str] = Query(None, pattern=r"^(pos|member)$"),
                         auth: dict = Depends(verify_bearer_token)):
    """channel=pos → untuk kasir (semua user CMS). Tanpa channel → pengaturan
    lengkap (finance.manage) termasuk akun per cabang."""
    if not channel:
        check_permission(auth, "finance.manage")

    def run(cursor):
        rows = payment_options_rows(cursor, channel)
        if not channel:
            cursor.execute(
                "SELECT pa.*, a.name AS account_name, b.name AS branch_name FROM payment_option_accounts pa "
                "JOIN fin_accounts a ON a.id = pa.account_id JOIN branches b ON b.id = pa.branch_id"
            )
            per = {}
            for r in cursor.fetchall():
                per.setdefault(r["payment_option_id"], []).append(r)
            for r in rows:
                r["branch_accounts"] = per.get(r["id"], [])
        return {"success": True, "data": rows}
    return _run(run)


def _save_option(cursor, request: PaymentOptionIn, option_id=None):
    values = (request.name.strip(), request.icon, (request.instructions or "").strip() or None,
              request.default_account_id, 1 if request.show_pos else 0, 1 if request.show_member else 0,
              1 if request.is_active else 0, request.sort_order)
    if option_id:
        cursor.execute(
            """
            UPDATE payment_options SET name=%s, icon=%s, instructions=%s, default_account_id=%s, show_pos=%s,
                   show_member=%s, is_active=%s, sort_order=%s WHERE id=%s
            """,
            values + (option_id,),
        )
        cursor.execute("SELECT id FROM payment_options WHERE id = %s", (option_id,))
        if not cursor.fetchone():
            raise HTTPException(404, {"error_code": "NOT_FOUND", "message": "Metode bayar tidak ditemukan"})
    else:
        if not request.code:
            raise HTTPException(400, {"error_code": "CODE_REQUIRED", "message": "Kode metode bayar wajib diisi"})
        cursor.execute("SELECT id FROM payment_options WHERE code = %s", (request.code,))
        if cursor.fetchone():
            raise HTTPException(400, {"error_code": "CODE_EXISTS", "message": "Kode metode bayar sudah dipakai"})
        cursor.execute(
            """
            INSERT INTO payment_options (name, icon, instructions, default_account_id, show_pos, show_member,
                                         is_active, sort_order, code)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            values + (request.code,),
        )
        option_id = cursor.lastrowid
    cursor.execute("DELETE FROM payment_option_accounts WHERE payment_option_id = %s", (option_id,))
    for ba in request.branch_accounts:
        cursor.execute(
            "INSERT INTO payment_option_accounts (payment_option_id, branch_id, account_id) VALUES (%s, %s, %s)",
            (option_id, ba.branch_id, ba.account_id),
        )
    return {"success": True, "message": "Metode bayar disimpan", "data": {"id": option_id}}


@router.post("/payment-options")
def create_payment_option(request: PaymentOptionIn, auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "finance.manage")
    return _run(lambda c: _save_option(c, request), write=True)


@router.put("/payment-options/{option_id}")
def update_payment_option(option_id: int, request: PaymentOptionIn, auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "finance.manage")
    return _run(lambda c: _save_option(c, request, option_id), write=True)


# ============== Catatan ==============

@router.get("/entries")
def list_entries(
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    branch_id: Optional[int] = None,
    account_id: Optional[int] = None,
    kind: Optional[str] = None,
    category_id: Optional[int] = None,
    search: Optional[str] = None,
    include_noncash: bool = False,
    page: int = Query(1, ge=1),
    limit: int = Query(30, ge=1, le=100),
    auth: dict = Depends(verify_bearer_token),
):
    """Mutasi (default: hanya yang menggerakkan kas/bank). Dengan account_id,
    tiap baris membawa saldo berjalan akun itu."""
    check_permission(auth, "finance.view")
    date_to = date_to or date.today()
    date_from = date_from or date_to.replace(day=1)

    def run(cursor):
        where = ["e.entry_date BETWEEN %s AND %s"]
        params = [date_from, date_to]
        if branch_id:
            where.append("e.branch_id = %s")
            params.append(branch_id)
        if kind:
            where.append("e.kind = %s")
            params.append(kind)
        if category_id:
            where.append("e.category_id = %s")
            params.append(category_id)
        if search:
            where.append("e.description LIKE %s")
            params.append(f"%{search}%")
        payable = False
        if account_id:
            cursor.execute("SELECT type FROM fin_accounts WHERE id = %s", (account_id,))
            acc = cursor.fetchone()
            payable = bool(acc and acc["type"] == "payable")
            where.append("EXISTS (SELECT 1 FROM fin_lines x WHERE x.entry_id = e.id AND x.account_id = %s)")
            params.append(account_id)
        elif not include_noncash:
            where.append("EXISTS (SELECT 1 FROM fin_lines x WHERE x.entry_id = e.id AND x.account_id IN (SELECT id FROM fin_accounts WHERE type <> 'payable'))")
        cash_sql = "(SELECT COALESCE(SUM(x.debit - x.credit), 0) FROM fin_lines x WHERE x.entry_id = e.id" + \
            (" AND x.account_id = %s)" if account_id else " AND x.account_id IN (SELECT id FROM fin_accounts WHERE type <> 'payable'))")
        cursor.execute(
            f"""
            SELECT e.*, a.name AS account_name, c.name AS category_name, b.name AS branch_name,
                   u.name AS created_by_name, vu.name AS voided_by_name, {cash_sql} AS cash_delta
            FROM fin_entries e
            LEFT JOIN fin_accounts a ON a.id = e.account_id
            LEFT JOIN fin_categories c ON c.id = e.category_id
            LEFT JOIN branches b ON b.id = e.branch_id
            LEFT JOIN users u ON u.id = e.created_by
            LEFT JOIN users vu ON vu.id = e.voided_by
            WHERE {' AND '.join(where)}
            ORDER BY e.entry_date, e.id
            """,
            ([account_id] if account_id else []) + params,
        )
        rows = _money(list(cursor.fetchall()), "amount", "cash_delta")
        if payable:
            # Akun utang: + = utang bertambah, - = dibayar
            for r in rows:
                r["cash_delta"] = -r["cash_delta"]
        total_in = sum(r["cash_delta"] for r in rows if not r["voided_at"] and r["cash_delta"] > 0)
        total_out = -sum(r["cash_delta"] for r in rows if not r["voided_at"] and r["cash_delta"] < 0)
        if account_id:
            flow = finance.cash_flow(cursor, date_from, date_to, branch_id, account_id)
            running = -flow["opening_balance"] if payable else flow["opening_balance"]
            for r in rows:
                if not r["voided_at"]:
                    running += r["cash_delta"]
                r["running_balance"] = round(running, 2)
        rows.reverse()  # terbaru di atas
        total = len(rows)
        page_rows = rows[(page - 1) * limit: page * limit]
        return {
            "success": True,
            "data": page_rows,
            "summary": {"total_in": round(total_in, 2), "total_out": round(total_out, 2),
                        "net": round(total_in - total_out, 2)},
            "pagination": {"page": page, "limit": limit, "total": total,
                           "total_pages": max(1, (total + limit - 1) // limit)},
        }
    return _run(run)


@router.get("/entries/{entry_id}")
def get_entry(entry_id: int, auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "finance.view")

    def run(cursor):
        cursor.execute(
            """
            SELECT e.*, a.name AS account_name, c.name AS category_name, b.name AS branch_name,
                   u.name AS created_by_name, vu.name AS voided_by_name
            FROM fin_entries e
            LEFT JOIN fin_accounts a ON a.id = e.account_id
            LEFT JOIN fin_categories c ON c.id = e.category_id
            LEFT JOIN branches b ON b.id = e.branch_id
            LEFT JOIN users u ON u.id = e.created_by
            LEFT JOIN users vu ON vu.id = e.voided_by
            WHERE e.id = %s
            """,
            (entry_id,),
        )
        e = cursor.fetchone()
        if not e:
            raise HTTPException(404, {"error_code": "ENTRY_NOT_FOUND", "message": "Catatan tidak ditemukan"})
        cursor.execute(
            """
            SELECT l.debit, l.credit, COALESCE(a.name, c.name) AS name, IF(l.account_id IS NULL, c.kind, 'cash') AS kind
            FROM fin_lines l
            LEFT JOIN fin_accounts a ON a.id = l.account_id
            LEFT JOIN fin_categories c ON c.id = l.category_id
            WHERE l.entry_id = %s ORDER BY l.debit DESC, l.id
            """,
            (entry_id,),
        )
        e["lines"] = _money(cursor.fetchall(), "debit", "credit")
        e["amount"] = float(e["amount"])
        if e["source_type"] in ("transaction", "refund"):
            cursor.execute("SELECT transaction_code FROM transactions WHERE id = %s", (e["source_id"],))
            t = cursor.fetchone()
            e["transaction_code"] = t and t["transaction_code"]
        return {"success": True, "data": e}
    return _run(run)


@router.post("/entries")
def create_entry(request: EntryIn, auth: dict = Depends(verify_bearer_token)):
    manager = has_permission(auth, "finance.manage")
    if not manager:
        check_permission(auth, "finance.petty_cash")

    def run(cursor):
        if not manager:
            # Kas kecil: hanya uang keluar dari akun kas cabang sendiri, wajib nota
            if request.kind != "expense":
                raise HTTPException(403, {"error_code": "PETTY_CASH_ONLY", "message": "Hanya boleh mencatat uang keluar"})
            if not request.attachment:
                raise HTTPException(400, {"error_code": "ATTACHMENT_REQUIRED", "message": "Foto nota wajib dilampirkan"})
            branch = get_user_branch_scope(auth["user_id"], cursor)["default"]
            cursor.execute("SELECT type, branch_id FROM fin_accounts WHERE id = %s", (request.account_id,))
            a = cursor.fetchone()
            if not a or a["type"] != "cash" or a["branch_id"] not in (branch, None):
                raise HTTPException(403, {"error_code": "ACCOUNT_NOT_ALLOWED",
                                          "message": "Hanya akun kas cabangmu yang bisa dipakai"})
        data = request.model_dump()
        scope = get_user_branch_scope(auth["user_id"], cursor)
        if not manager:
            data.update(branch_id=scope["default"], general=False)  # kas kecil: cabang sendiri
        elif data["general"] and scope["restricted"]:
            raise HTTPException(403, {"error_code": "GENERAL_NOT_ALLOWED",
                                      "message": "Catatan Umum/Pusat hanya untuk admin semua cabang"})
        elif not data["general"] and not data["branch_id"]:
            # Tanpa cabang & tanpa tanda Umum: pakai cabang akun (bila ada)
            cursor.execute("SELECT branch_id FROM fin_accounts WHERE id = %s", (data["account_id"],))
            a = cursor.fetchone()
            if not (a and a["branch_id"]):
                raise HTTPException(400, {"error_code": "BRANCH_REQUIRED",
                                          "message": "Pilih cabang atau Umum / Pusat"})
        if data["branch_id"] and scope["restricted"] and data["branch_id"] not in scope["allowed"]:
            raise HTTPException(403, {"error_code": "BRANCH_NOT_ALLOWED", "message": "Cabang tidak diizinkan"})
        entry_id = finance.create_manual(cursor, data, auth["user_id"])
        return {"success": True, "message": "Catatan disimpan", "data": {"id": entry_id}}
    return _run(run, write=True)


@router.post("/entries/{entry_id}/void")
def void_entry(entry_id: int, request: VoidIn, auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "finance.manage")

    def run(cursor):
        finance.void_entry(cursor, entry_id, request.reason.strip(), auth["user_id"])
        return {"success": True, "message": "Catatan dibatalkan"}
    return _run(run, write=True)


@router.post("/attachments")
async def upload_attachment(file: UploadFile = File(...), auth: dict = Depends(verify_bearer_token)):
    """Foto nota / bukti → path untuk field `attachment` catatan."""
    if not has_permission(auth, "finance.manage"):
        check_permission(auth, "finance.petty_cash")
    try:
        validate_upload_type(file.content_type, file.filename)
    except ImageConvertError as e:
        raise HTTPException(400, {"error_code": e.error_code, "message": e.message})
    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(400, {"error_code": "FILE_TOO_LARGE", "message": "Ukuran file maksimal 5MB"})
    try:
        webp, _, _ = convert_to_webp(content)
    except ImageConvertError as e:
        raise HTTPException(400, {"error_code": e.error_code, "message": e.message})
    folder = os.path.join(os.environ.get("UPLOAD_DIR", "uploads/images"), "finance")
    os.makedirs(folder, exist_ok=True)
    name = f"{uuid.uuid4().hex}{WEBP_EXT}"
    with open(os.path.join(folder, name), "wb") as f:
        f.write(webp)
    return {"success": True, "data": {"path": f"uploads/images/finance/{name}"}}


# ============== Laporan ==============

def _period(date_from, date_to):
    date_to = date_to or date.today()
    return date_from or date_to.replace(day=1), date_to


@router.get("/summary")
def summary(branch_id: Optional[int] = None, auth: dict = Depends(verify_bearer_token)):
    """Saldo akun + ringkasan bulan ini (dipakai kartu atas menu Keuangan)."""
    check_permission(auth, "finance.view")
    start, end = _period(None, None)

    def run(cursor):
        all_accounts = [a for a in finance.account_balances(cursor, branch_id=branch_id)
                        if a["is_active"] or a["balance"]]
        accounts = [a for a in all_accounts if not a["is_payable"]]
        payables = [a for a in all_accounts if a["is_payable"]]
        pl = finance.profit_loss(cursor, start, end, branch_id)
        flow = finance.cash_flow(cursor, start, end, branch_id)
        cash_in = sum(i["amount"] for g in flow["groups"].values() for i in g if i["amount"] > 0)
        cash_out = -sum(i["amount"] for g in flow["groups"].values() for i in g if i["amount"] < 0)
        return {"success": True, "data": {
            "accounts": accounts,
            "total_balance": round(sum(a["balance"] for a in accounts), 2),
            "payables": payables,
            "total_payable": round(sum(a["balance"] for a in payables), 2),
            "month": {"cash_in": round(cash_in, 2), "cash_out": round(cash_out, 2),
                      "net_profit": pl["net_profit"], "income": pl["total_income"]},
        }}
    return _run(run)


@router.get("/reports/profit-loss")
def report_profit_loss(date_from: Optional[date] = None, date_to: Optional[date] = None,
                       branch_id: Optional[int] = None, auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "finance.view")
    start, end = _period(date_from, date_to)
    days = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=days - 1)

    def run(cursor):
        data = finance.profit_loss(cursor, start, end, branch_id)
        prev = finance.profit_loss(cursor, prev_start, prev_end, branch_id)
        if branch_id:
            # Catatan Umum/Pusat tidak masuk laporan cabang mana pun
            g = finance.profit_loss(cursor, start, end, "general")
            data["general"] = {"total_income": g["total_income"],
                               "total_expenses": round(g["total_expenses"] + g["total_cogs"], 2),
                               "net_profit": g["net_profit"]}
        data.update(date_from=str(start), date_to=str(end), previous={
            "date_from": str(prev_start), "date_to": str(prev_end), "total_income": prev["total_income"],
            "total_expenses": prev["total_expenses"] + prev["total_cogs"], "net_profit": prev["net_profit"],
        })
        return {"success": True, "data": data}
    return _run(run)


@router.get("/reports/balance-sheet")
def report_balance_sheet(as_of: Optional[date] = None, branch_id: Optional[int] = None,
                         auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "finance.view")
    return _run(lambda c: {"success": True, "data": finance.balance_sheet(c, as_of or date.today(), branch_id)})


@router.get("/reports/cash-flow")
def report_cash_flow(date_from: Optional[date] = None, date_to: Optional[date] = None,
                     branch_id: Optional[int] = None, account_id: Optional[int] = None,
                     auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "finance.view")
    start, end = _period(date_from, date_to)

    def run(cursor):
        data = finance.cash_flow(cursor, start, end, branch_id, account_id)
        data.update(date_from=str(start), date_to=str(end))
        if branch_id and not account_id:
            data["general"] = {"net_change": finance.cash_flow(cursor, start, end, "general")["net_change"]}
        return {"success": True, "data": data}
    return _run(run)


@router.post("/rebuild")
def rebuild(auth: dict = Depends(verify_bearer_token)):
    """Hitung ulang semua catatan otomatis dari penjualan, refund, poin & stok."""
    check_permission(auth, "finance.manage")
    return _run(lambda c: {"success": True, "message": "Catatan otomatis dihitung ulang",
                           "data": finance.rebuild_all(c)}, write=True)
