"""
Audit log — jejak semua perubahan data & kejadian akun di seluruh aplikasi.

Dicatat otomatis oleh AuditMiddleware (lihat bawah), tanpa kode per endpoint:
- source='request': setiap request POST/PUT/PATCH/DELETE (CMS, trainer,
  member, gambar). Untuk resource yang punya ID (produk, transaksi, user, ...)
  baris DB diambil SEBELUM dan SESUDAH request → old_data/new_data berisi
  HANYA field yang berubah (JSON). Create: new_data = baris baru; delete:
  old_data = baris sebelum dihapus.
- source='auth': login berhasil/gagal, logout, ganti/reset password & PIN.

Data sensitif (password, PIN, token, secret, embedding wajah, kredensial di
URL kamera) disensor menjadi "***". Log hanya ditambah — tidak ada endpoint
untuk mengubah/menghapus; dibersihkan job retensi (AUDIT_RETENTION_DAYS).
"""
import json
import logging
import os
import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, Callable, Dict, Optional, Tuple

import jwt
from starlette.concurrency import run_in_threadpool

from app.db import get_db_connection

logger = logging.getLogger(__name__)

AUDIT_RETENTION_DAYS = int(os.getenv("AUDIT_RETENTION_DAYS", 365))
_SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key-change-in-production")
_ALGORITHM = os.getenv("ALGORITHM", "HS256")

MASK = "***"
# Per kata nama field (mis. "pin", "pin_hash", "access_token") — bukan "opening_time"
_SENSITIVE_RE = re.compile(r"(^|_)(password|passwd|pin|token|secret|otp|embedding|credential|hash)(_|$)", re.I)
# Kolom yang tidak perlu masuk diff (berubah sendiri / tidak bermakna)
_IGNORED_FIELDS = {"updated_at", "token_version", "last_login_at", "last_login", "pin_version"}
_URL_CRED_RE = re.compile(r"(\w+://)([^:/@\s]+):([^@/\s]+)@")
_MAX_TEXT = 2000


# ───────────────────────── sanitize & diff ─────────────────────────

def _plain(value: Any) -> Any:
    """Nilai DB → nilai JSON biasa (Decimal → angka, tanggal → teks)."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, timedelta):
        total = int(value.total_seconds())
        return f"{total // 3600:02d}:{(total % 3600) // 60:02d}:{total % 60:02d}"
    if isinstance(value, (bytes, bytearray)):
        return f"<{len(value)} bytes>"
    if isinstance(value, str):
        value = _URL_CRED_RE.sub(r"\1\2:" + MASK + "@", value)
        return value if len(value) <= _MAX_TEXT else value[:_MAX_TEXT] + "…"
    return value


def sanitize(data: Any) -> Any:
    """Salin data dengan field sensitif disensor (rekursif)."""
    if isinstance(data, dict):
        out = {}
        for k, v in data.items():
            if _SENSITIVE_RE.search(str(k)) and not str(k).endswith("_at"):
                out[k] = MASK if v not in (None, "") else v
            else:
                out[k] = sanitize(v)
        return out
    if isinstance(data, (list, tuple)):
        return [sanitize(v) for v in data]
    return _plain(data)


def diff(old: Optional[dict], new: Optional[dict]) -> Tuple[Optional[dict], Optional[dict]]:
    """Hanya field yang berubah: ({field: lama}, {field: baru})."""
    old = sanitize(old) if old else None
    new = sanitize(new) if new else None
    if old is None or new is None:
        return old, new
    changed_old, changed_new = {}, {}
    for key in sorted(set(old) | set(new)):
        if key in _IGNORED_FIELDS:
            continue
        a, b = old.get(key), new.get(key)
        if a != b:
            changed_old[key] = a
            changed_new[key] = b
    return changed_old, changed_new


# ───────────────────────── resource registry ─────────────────────────

def _row(cursor, table: str, where: str, params) -> Optional[dict]:
    cursor.execute(f"SELECT * FROM {table} WHERE {where} LIMIT 1", params)
    return cursor.fetchone()


def _snap_settings(cursor, _ids, _user_id):
    cursor.execute("SELECT `key`, `value` FROM settings ORDER BY id")
    return {r["key"]: r["value"] for r in cursor.fetchall()}


def _snap_role(cursor, ids, _user_id):
    role = _row(cursor, "roles", "id = %s", (ids[0],))
    if role is None:
        return None
    cursor.execute(
        """
        SELECT p.name FROM role_permissions rp JOIN permissions p ON p.id = rp.permission_id
        WHERE rp.role_id = %s ORDER BY p.name
        """,
        (ids[0],),
    )
    role["permissions"] = [r["name"] for r in cursor.fetchall()]
    return role


def _snap_self_user(cursor, _ids, user_id):
    return _row(cursor, "users", "id = %s", (user_id,)) if user_id else None


def _snap_branch_stock(cursor, ids, _user_id):
    return _row(cursor, "branch_product_stock", "branch_id = %s AND product_id = %s", (ids[0], ids[1]))


def _table_snap(table: str, key: str = "id") -> Callable:
    def snap(cursor, ids, _user_id):
        return _row(cursor, table, f"{key} = %s", (ids[0],))
    snap.table = table  # type: ignore[attr-defined]
    return snap


def _snap_points(cursor, ids, _user_id):
    row = _row(cursor, "users", "id = %s", (ids[0],))
    return {k: v for k, v in row.items() if k in ("id", "name", "points_balance")} if row else None


_snap_points.table = "users"  # type: ignore[attr-defined]


# (regex path, nama tabel, label Indonesia, fungsi snapshot, key id di respons untuk create)
# Urutan: yang paling spesifik dulu. Group angka di regex = id di path.
_N = r"(\d+)"
RESOURCES = [
    (rf"^/api/cms/finance/entries/{_N}/void", "fin_entries", "catatan keuangan", _table_snap("fin_entries"), None),
    (r"^/api/cms/finance/entries$", "fin_entries", "catatan keuangan", _table_snap("fin_entries"), "id"),
    (rf"^/api/cms/finance/accounts/{_N}", "fin_accounts", "akun kas/bank", _table_snap("fin_accounts"), None),
    (r"^/api/cms/finance/accounts$", "fin_accounts", "akun kas/bank", _table_snap("fin_accounts"), "id"),
    (rf"^/api/cms/finance/categories/{_N}", "fin_categories", "kategori keuangan", _table_snap("fin_categories"), None),
    (r"^/api/cms/finance/categories$", "fin_categories", "kategori keuangan", _table_snap("fin_categories"), "id"),
    (rf"^/api/cms/finance/payment-options/{_N}", "payment_options", "metode bayar",
     _table_snap("payment_options"), None),
    (r"^/api/cms/finance/payment-options$", "payment_options", "metode bayar", _table_snap("payment_options"), "id"),
    (rf"^/api/cms/points/member/{_N}/adjust", "users", "poin member", _snap_points, None),
    (rf"^/api/cms/quota/pt/{_N}/adjust", "member_pt_sessions", "kuota PT", _table_snap("member_pt_sessions"), None),
    (rf"^/api/cms/quota/class_pass/{_N}/adjust", "member_class_passes", "kuota class pass",
     _table_snap("member_class_passes"), None),
    (rf"^/api/cms/quota/membership/{_N}/adjust", "member_memberships", "kuota kelas membership",
     _table_snap("member_memberships"), None),
    (rf"^/api/cms/branches/closures/{_N}", "branch_closures", "tanggal tutup cabang",
     _table_snap("branch_closures"), None),
    (r"^/api/cms/branches/closures$", "branch_closures", "tanggal tutup cabang",
     _table_snap("branch_closures"), "id"),
    (rf"^/api/cms/branches/{_N}/stock/{_N}", "branch_product_stock", "stok cabang", _snap_branch_stock, None),
    (rf"^/api/cms/branches/{_N}/trainers", "branches", "cabang", _table_snap("branches"), None),
    (rf"^/api/cms/branches/{_N}", "branches", "cabang", _table_snap("branches"), None),
    (r"^/api/cms/branches$", "branches", "cabang", _table_snap("branches"), "id"),
    (rf"^/api/cms/cameras/{_N}", "branch_cameras", "kamera CCTV", _table_snap("branch_cameras"), None),
    (r"^/api/cms/cameras$", "branch_cameras", "kamera CCTV", _table_snap("branch_cameras"), "id"),
    (rf"^/api/cms/checkin-settings/{_N}", "branch_checkin_settings", "metode check-in",
     _table_snap("branch_checkin_settings", "branch_id"), None),
    (rf"^/api/cms/checkins/{_N}", "member_checkins", "check-in", _table_snap("member_checkins"), None),
    (rf"^/api/cms/classes/bookings/{_N}", "class_bookings", "booking kelas", _table_snap("class_bookings"), None),
    (r"^/api/cms/classes/bookings$", "class_bookings", "booking kelas", _table_snap("class_bookings"), "booking_id"),
    (rf"^/api/cms/classes/packages/{_N}", "class_packages", "paket kelas", _table_snap("class_packages"), None),
    (r"^/api/cms/classes/packages$", "class_packages", "paket kelas", _table_snap("class_packages"), "id"),
    (rf"^/api/cms/classes/schedules/{_N}", "class_schedules", "jadwal kelas", _table_snap("class_schedules"), None),
    (r"^/api/cms/classes/schedules$", "class_schedules", "jadwal kelas", _table_snap("class_schedules"), "id"),
    (rf"^/api/cms/classes/types/{_N}", "class_types", "jenis kelas", _table_snap("class_types"), None),
    (r"^/api/cms/classes/types$", "class_types", "jenis kelas", _table_snap("class_types"), "id"),
    (rf"^/api/cms/memberships/{_N}", "member_memberships", "membership member", _table_snap("member_memberships"), None),
    (r"^/api/cms/memberships$", "member_memberships", "membership member", _table_snap("member_memberships"), "id"),
    (rf"^/api/cms/packages/{_N}", "membership_packages", "paket membership", _table_snap("membership_packages"), None),
    (r"^/api/cms/packages$", "membership_packages", "paket membership", _table_snap("membership_packages"), "id"),
    (rf"^/api/cms/permissions/{_N}", "permissions", "permission", _table_snap("permissions"), None),
    (r"^/api/cms/permissions$", "permissions", "permission", _table_snap("permissions"), "id"),
    (rf"^/api/cms/products/categories/{_N}", "product_categories", "kategori produk",
     _table_snap("product_categories"), None),
    (r"^/api/cms/products/categories$", "product_categories", "kategori produk", _table_snap("product_categories"), "id"),
    (rf"^/api/cms/products/{_N}", "products", "produk", _table_snap("products"), None),
    (r"^/api/cms/products$", "products", "produk", _table_snap("products"), "id"),
    (rf"^/api/cms/promos/vouchers/{_N}", "vouchers", "voucher", _table_snap("vouchers"), None),
    (r"^/api/cms/promos/vouchers$", "vouchers", "voucher", _table_snap("vouchers"), "id"),
    (rf"^/api/cms/promos/{_N}", "promos", "promo", _table_snap("promos"), None),
    (r"^/api/cms/promos$", "promos", "promo", _table_snap("promos"), "id"),
    (rf"^/api/cms/pt/book/{_N}", "pt_bookings", "booking PT", _table_snap("pt_bookings"), None),
    (rf"^/api/cms/pt/bookings/{_N}", "pt_bookings", "booking PT", _table_snap("pt_bookings"), None),
    (r"^/api/cms/pt/book-for-member$", "pt_bookings", "booking PT", _table_snap("pt_bookings"), "booking_id"),
    (rf"^/api/cms/pt/member-sessions/{_N}", "member_pt_sessions", "paket PT member",
     _table_snap("member_pt_sessions"), None),
    (rf"^/api/cms/pt/packages/{_N}", "pt_packages", "paket PT", _table_snap("pt_packages"), None),
    (r"^/api/cms/pt/packages$", "pt_packages", "paket PT", _table_snap("pt_packages"), "id"),
    (rf"^/api/cms/roles/{_N}", "roles", "role", _snap_role, None),
    (r"^/api/cms/roles$", "roles", "role", _snap_role, "id"),
    (r"^/api/cms/settings$", "settings", "pengaturan aplikasi", _snap_settings, None),
    (rf"^/api/cms/subscriptions/{_N}", "subscriptions", "langganan", _table_snap("subscriptions"), None),
    (rf"^/api/cms/trainers/{_N}", "trainers", "trainer", _table_snap("trainers"), None),
    (r"^/api/cms/trainers$", "trainers", "trainer", _table_snap("trainers"), "id"),
    (rf"^/api/cms/transactions/{_N}", "transactions", "transaksi", _table_snap("transactions"), None),
    (r"^/api/cms/transactions/checkout$", "transactions", "transaksi", _table_snap("transactions"), "transaction_id"),
    (rf"^/api/cms/users/{_N}", "users", "user", _table_snap("users"), None),
    (r"^/api/cms/users$", "users", "user", _table_snap("users"), "id"),
    # Member & trainer app
    (rf"^/api/member/classes/book/{_N}", "class_bookings", "booking kelas", _table_snap("class_bookings"), None),
    (r"^/api/member/classes/book$", "class_bookings", "booking kelas", _table_snap("class_bookings"), "booking_id"),
    (rf"^/api/member/classes/waitlist/{_N}", "class_waitlist", "waitlist kelas", _table_snap("class_waitlist"), None),
    (rf"^/api/member/pt/book/{_N}", "pt_bookings", "booking PT", _table_snap("pt_bookings"), None),
    (r"^/api/member/pt/book$", "pt_bookings", "booking PT", _table_snap("pt_bookings"), "booking_id"),
    (rf"^/api/member/transactions/{_N}", "transactions", "transaksi", _table_snap("transactions"), None),
    (r"^/api/member/transactions/checkout$", "transactions", "transaksi", _table_snap("transactions"), "transaction_id"),
    (r"^/api/member/profile", "users", "profil", _snap_self_user, None),
    (rf"^/api/trainer/dashboard/class-bookings/{_N}", "class_bookings", "booking kelas",
     _table_snap("class_bookings"), None),
    (rf"^/api/trainer/pt/bookings/{_N}", "pt_bookings", "booking PT", _table_snap("pt_bookings"), None),
    (r"^/api/trainer/profile$", "users", "profil trainer", _snap_self_user, None),
    (rf"^/images/{_N}", "images", "gambar", _table_snap("images"), None),
    (r"^/images$", "images", "gambar", _table_snap("images"), "id"),
    (r"^/auth/me/default-branch$", "users", "cabang default", _snap_self_user, None),
]
_COMPILED = [(re.compile(p), t, label, snap, key) for p, t, label, snap, key in RESOURCES]

# Request yang tidak dicatat (hitungan/validasi, berulang tiap detik, atau
# sudah tercatat sebagai kejadian auth)
_EXCLUDED = [
    re.compile(p) for p in (
        r"/quote$", r"/validate$", r"/validate-voucher$",
        r"^/api/notifications/",
        r"^/api/cms/checkins/face$",          # frame CCTV/kiosk tiap detik (check-in tercatat di member_checkins)
        r"^/api/member/checkins/generate-qr$",
        r"^/auth/register/request-otp$", r"^/auth/forgot-password/request-otp$",
    )
]

# Kejadian akun (source='auth')
_AUTH_EVENTS = {
    "/auth/login": "login",
    "/auth/logout": "logout",
    "/auth/change-password": "change_password",
    "/auth/change-pin": "change_pin",
    "/auth/set-pin": "set_pin",
    "/auth/verify-pin": "verify_pin",
    "/auth/forgot-password/verify": "reset_password",
    "/auth/register/verify": "register",
}

_ACTION_LABELS = {
    "create": "Tambah", "update": "Ubah", "delete": "Hapus",
    "approve-payment": "Setujui pembayaran", "reject-payment": "Tolak pembayaran",
    "refund": "Refund", "cancel": "Batalkan", "freeze": "Freeze", "unfreeze": "Aktifkan lagi",
    "attend": "Tandai hadir", "complete": "Tandai selesai", "no-show": "Tandai tidak hadir",
    "revert-status": "Koreksi status", "checkout": "Checkout", "reset-password": "Reset password",
    "reset-pin": "Reset PIN", "adjust-stock": "Sesuaikan stok", "cancel-session": "Batalkan sesi",
    "reopen-session": "Buka kembali sesi", "reassign-trainer": "Ganti trainer", "scan-qr": "Check-in QR",
    "scan": "Check-in", "submit-payment": "Kirim pembayaran", "book": "Booking", "purchase": "Beli",
    "admin-cancel": "Batalkan", "admin-pause": "Jeda", "admin-resume": "Lanjutkan",
    "pause": "Jeda", "resume": "Lanjutkan", "replace": "Ganti file", "reorder": "Ubah urutan",
    "face": "Data wajah", "stock": "Ubah stok", "trainers": "Atur trainer",
    "login": "Login", "login_failed": "Login gagal", "logout": "Logout",
    "change_password": "Ganti password", "change_pin": "Ganti PIN", "set_pin": "Atur PIN",
    "verify_pin": "Verifikasi PIN gagal", "reset_password": "Reset password (lupa password)",
    "register": "Daftar akun",
}


def _resolve(path: str):
    """(table, label, snapshot, ids, create_key) untuk path, atau None."""
    for regex, table, label, snap, key in _COMPILED:
        m = regex.match(path)
        if m:
            return table, label, snap, [int(g) for g in m.groups()], key
    return None


def _action_for(method: str, path: str, create_key: Optional[str]) -> str:
    segments = [s for s in path.strip("/").split("/") if s]
    last = segments[-1] if segments else ""
    if method == "DELETE":
        return "delete"
    if method in ("PUT", "PATCH"):
        return "update" if (last.isdigit() or last in ("settings", "profile", "default-branch")) \
            else last
    # POST
    if create_key:
        return "create"
    if last and not last.isdigit():
        return last
    return "create"


def _display_name(row: Optional[dict]) -> Optional[str]:
    if not row:
        return None
    for key in ("transaction_code", "name", "code", "item_name", "email", "title", "file_name"):
        if row.get(key):
            return str(row[key])
    return None


def _fmt(v: Any) -> str:
    if v is None or v == "":
        return "-"
    if isinstance(v, bool):
        return "ya" if v else "tidak"
    s = str(v)
    return s if len(s) <= 40 else s[:40] + "…"


def build_summary(action: str, label: Optional[str], name: Optional[str], record_id,
                  old: Optional[dict], new: Optional[dict]) -> str:
    verb = _ACTION_LABELS.get(action, action.replace("-", " ").capitalize())
    target = " ".join(x for x in (label or "", name or (f"#{record_id}" if record_id else "")) if x)
    text = f"{verb} {target}".strip()
    if old and new:
        parts = [f"{k}: {_fmt(old.get(k))} → {_fmt(new.get(k))}" for k in list(new)[:3]]
        if len(new) > 3:
            parts.append(f"+{len(new) - 3} lainnya")
        if parts:
            text += " — " + ", ".join(parts)
    return text[:500]


# ───────────────────────── write ─────────────────────────

def write_audit(**f) -> None:
    """Simpan satu baris audit (koneksi sendiri; error hanya di-log)."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            if f.get("user_id") and not f.get("user_name"):
                cursor.execute("SELECT name FROM users WHERE id = %s", (f["user_id"],))
                row = cursor.fetchone()
                f["user_name"] = row["name"] if row else None
            js = lambda v: json.dumps(v, default=str, ensure_ascii=False) if v not in (None, {}) else None  # noqa: E731
            cursor.execute(
                """
                INSERT INTO audit_logs
                    (source, branch_id, table_name, record_id, action, method, path, status, status_code,
                     summary, user_id, user_name, role_name, old_data, new_data, request_data,
                     ip_address, user_agent, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    f.get("source", "request"), f.get("branch_id"), f.get("table_name"), f.get("record_id"),
                    f.get("action"), f.get("method"), (f.get("path") or "")[:255] or None, f.get("status"),
                    f.get("status_code"), f.get("summary"), f.get("user_id"), f.get("user_name"),
                    f.get("role_name"), js(f.get("old_data")), js(f.get("new_data")), js(f.get("request_data")),
                    (f.get("ip_address") or "")[:45] or None, (f.get("user_agent") or "")[:255] or None,
                    datetime.now(),
                ),
            )
            conn.commit()
        finally:
            cursor.close()
            conn.close()
    except Exception as e:  # pragma: no cover - audit tidak boleh mengganggu
        logger.warning(f"Audit log gagal: {e}")


def _snapshot(snap, ids, user_id) -> Optional[dict]:
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            return snap(cursor, ids, user_id)
        finally:
            cursor.close()
            conn.close()
    except Exception as e:  # pragma: no cover
        logger.warning(f"Audit snapshot gagal: {e}")
        return None


# ───────────────────────── middleware ─────────────────────────

def _token_payload(headers: Dict[str, str]) -> dict:
    auth = headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        return {}
    try:
        return jwt.decode(auth[7:], _SECRET_KEY, algorithms=[_ALGORITHM], options={"verify_exp": False})
    except Exception:
        return {}


def _find_key(data: Any, key: str):
    """Cari `key` di respons JSON ({data: {...}} atau datar)."""
    if isinstance(data, dict):
        if key in data and isinstance(data[key], int):
            return data[key]
        inner = data.get("data")
        if isinstance(inner, dict) and isinstance(inner.get(key), int):
            return inner[key]
    return None


class AuditMiddleware:
    """ASGI middleware: catat setiap request yang mengubah data + kejadian auth."""

    METHODS = {"POST", "PUT", "PATCH", "DELETE"}
    MAX_BODY = 64 * 1024

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in self.METHODS:
            return await self.app(scope, receive, send)
        path = scope["path"]
        if any(r.search(path) for r in _EXCLUDED):
            return await self.app(scope, receive, send)

        headers = {k.decode().lower(): v.decode(errors="ignore") for k, v in scope.get("headers", [])}
        method = scope["method"]
        payload = _token_payload(headers)
        user_id = payload.get("user_id")
        auth_event = _AUTH_EVENTS.get(path)
        resource = None if auth_event else _resolve(path)

        before = None
        if resource and method != "POST" or (resource and resource[4] is None):
            table, label, snap, ids, key = resource
            if ids or snap in (_snap_settings, _snap_self_user):
                before = await run_in_threadpool(_snapshot, snap, ids, user_id)

        body = bytearray()
        too_big = False

        async def receive_wrapper():
            nonlocal too_big
            message = await receive()
            if message["type"] == "http.request":
                chunk = message.get("body", b"")
                if len(body) + len(chunk) <= self.MAX_BODY:
                    body.extend(chunk)
                else:
                    too_big = True
            return message

        status_code = 500
        resp = bytearray()
        resp_is_json = False

        async def send_wrapper(message):
            nonlocal status_code, resp_is_json
            if message["type"] == "http.response.start":
                status_code = message["status"]
                for k, v in message.get("headers", []):
                    if k.decode().lower() == "content-type" and b"json" in v:
                        resp_is_json = True
            elif message["type"] == "http.response.body" and resp_is_json:
                if len(resp) < 256 * 1024:
                    resp.extend(message.get("body", b""))
            await send(message)

        try:
            await self.app(scope, receive_wrapper, send_wrapper)
        finally:
            try:
                await self._log(scope, headers, method, path, payload, user_id, auth_event, resource,
                                before, bytes(body), too_big, status_code, bytes(resp) if resp_is_json else b"")
            except Exception as e:  # pragma: no cover
                logger.warning(f"Audit middleware gagal: {e}")

    async def _log(self, scope, headers, method, path, payload, user_id, auth_event, resource, before,
                   body, too_big, status_code, resp):
        ok = status_code < 400
        content_type = headers.get("content-type", "")
        if "json" in content_type and body:
            try:
                request_data = sanitize(json.loads(body))
            except ValueError:
                request_data = None
        elif "multipart" in content_type or "form" in content_type:
            request_data = {"_form": True}
        else:
            request_data = None
        if too_big:
            request_data = {"_truncated": True}
        try:
            response = json.loads(resp) if resp else None
        except ValueError:
            response = None

        client = scope.get("client") or ("", 0)
        ip = (headers.get("x-forwarded-for", "").split(",")[0].strip() or client[0])
        branch_hdr = headers.get("x-branch-id")
        base = {
            "method": method, "path": path, "status": "success" if ok else "failed",
            "status_code": status_code, "ip_address": ip, "user_agent": headers.get("user-agent"),
            "branch_id": int(branch_hdr) if branch_hdr and branch_hdr.isdigit() else None,
            "user_id": user_id, "role_name": payload.get("role_name"),
        }

        if auth_event:
            event = auth_event
            if event == "verify_pin" and ok:
                return  # hanya kegagalan PIN yang relevan
            if event == "login":
                event = "login" if ok else "login_failed"
                user = (response or {}).get("user") if isinstance(response, dict) else None
                if isinstance(user, dict):
                    base["user_id"] = user.get("id")
                    base["role_name"] = user.get("role") or user.get("role_name")
            email = (request_data or {}).get("email") if isinstance(request_data, dict) else None
            reason = None
            if not ok and isinstance(response, dict):
                d = response.get("detail")
                reason = d.get("message") if isinstance(d, dict) else d
            summary = _ACTION_LABELS.get(event, event)
            if email:
                summary += f" ({email})"
            if reason:
                summary += f" — {reason}"
            await run_in_threadpool(
                write_audit, source="auth", action=event, table_name="users",
                record_id=base["user_id"], summary=summary[:500],
                request_data={"email": email} if email else None, **base,
            )
            return

        table = label = None
        record_id = None
        old_data = new_data = None
        action = _action_for(method, path, resource[4] if resource else None)
        name = None
        if resource:
            table, label, snap, ids, create_key = resource
            record_id = ids[0] if ids else None
            if ok:
                if create_key and method == "POST":
                    record_id = _find_key(response, create_key)
                    after = await run_in_threadpool(_snapshot, snap, [record_id], user_id) if record_id else None
                    old_data, new_data = None, sanitize(after) if after else None
                    name = _display_name(after)
                else:
                    after = None if method == "DELETE" else await run_in_threadpool(_snapshot, snap, ids, user_id)
                    if method == "DELETE" or (before and after is None):
                        old_data, new_data = sanitize(before) if before else None, None
                    else:
                        old_data, new_data = diff(before, after)
                    name = _display_name(before or after)
            else:
                name = _display_name(before)
            if record_id is None and snap is _snap_self_user:
                record_id = user_id

        summary = build_summary(action, label, name, record_id, old_data, new_data)
        if not ok and isinstance(response, dict):
            d = response.get("detail")
            msg = d.get("message") if isinstance(d, dict) else d
            if msg:
                summary = f"{summary} — GAGAL: {msg}"[:500]
        await run_in_threadpool(
            write_audit, source="request", action=action, table_name=table, record_id=record_id,
            summary=summary, old_data=old_data, new_data=new_data, request_data=request_data, **base,
        )


def purge_old_audit_logs(cursor) -> int:
    """Hapus log lebih lama dari AUDIT_RETENTION_DAYS (job harian)."""
    cursor.execute(
        "DELETE FROM audit_logs WHERE created_at < %s",
        (datetime.now() - timedelta(days=AUDIT_RETENTION_DAYS),),
    )
    return cursor.rowcount
