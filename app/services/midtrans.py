"""
Midtrans (Snap) untuk pembayaran online — pola sama dengan TRAVEL (app/utils/midtrans.py).

Kunci di tabel settings: midtrans_server_key, midtrans_client_key,
midtrans_is_production ('true' / '1' = production, selain itu sandbox).
Dana Midtrans masuk ke akun Keuangan milik metode bayar 'qris'
(QRIS / VA / CC / Lainnya → akun "Midtrans"). Semua panggilan HTTP di sini;
error Midtrans → MidtransError (kode + pesan Indonesia).
"""
import base64
import hashlib
import hmac
import json
import urllib.error
import urllib.request

SNAP_URL = {False: "https://app.sandbox.midtrans.com/snap/v1", True: "https://app.midtrans.com/snap/v1"}
CORE_URL = {False: "https://api.sandbox.midtrans.com/v2", True: "https://api.midtrans.com/v2"}
TIMEOUT = 30

KEYS = ("midtrans_server_key", "midtrans_client_key", "midtrans_is_production")

# Kode metode bayar (payment_options) untuk transaksi yang lunas lewat Midtrans
PAYMENT_OPTION_CODE = "qris"

# Snap: metode yang ditawarkan (QRIS, virtual account, e-wallet, kartu kredit)
ENABLED_PAYMENTS = ["qris", "gopay", "shopeepay", "bca_va", "bni_va", "bri_va", "permata_va", "cimb_va",
                    "echannel", "other_va", "credit_card"]

METHOD_LABEL = {"bank_transfer": "Virtual account", "echannel": "Virtual account", "permata": "Virtual account",
                "gopay": "GoPay", "shopeepay": "ShopeePay", "qris": "QRIS", "credit_card": "Kartu kredit",
                "cstore": "Gerai retail"}

SIMULATOR = "https://simulator.sandbox.midtrans.com"


class MidtransError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


# ── Pengaturan ──

def read_settings(cursor) -> dict:
    cursor.execute(
        f"SELECT `key`, `value` FROM settings WHERE `key` IN ({','.join(['%s'] * len(KEYS))})", KEYS
    )
    raw = {r["key"]: r["value"] for r in cursor.fetchall()}
    return {
        "server_key": (raw.get("midtrans_server_key") or "").strip(),
        "client_key": (raw.get("midtrans_client_key") or "").strip(),
        "is_production": (raw.get("midtrans_is_production") or "").strip().lower() in ("1", "true"),
    }


def is_ready(cfg: dict) -> bool:
    return bool(cfg["server_key"])


def _mask(v: str) -> str:
    return "" if not v else (v[:4] + "•" * 8 + v[-4:] if len(v) > 10 else "•" * len(v))


def public_settings(cfg: dict) -> dict:
    """Untuk CMS: kunci disamarkan (tidak pernah dikirim utuh)."""
    return {
        "server_key_masked": _mask(cfg["server_key"]),
        "client_key_masked": _mask(cfg["client_key"]),
        "has_server_key": bool(cfg["server_key"]),
        "has_client_key": bool(cfg["client_key"]),
        "is_production": cfg["is_production"],
        "is_ready": is_ready(cfg),
    }


def save_settings(cursor, values: dict) -> None:
    """Simpan hanya isian yang dikirim (None = tidak diubah) supaya kunci lama tidak terhapus."""
    rows = {
        "midtrans_server_key": values.get("server_key"),
        "midtrans_client_key": values.get("client_key"),
        "midtrans_is_production": None if values.get("is_production") is None
        else ("true" if values["is_production"] else "false"),
    }
    for key, value in rows.items():
        if value is None:
            continue
        cursor.execute(
            """
            INSERT INTO settings (`key`, `value`, `type`) VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE `value` = VALUES(`value`)
            """,
            (key, value.strip(), "boolean" if key == "midtrans_is_production" else "string"),
        )


# ── HTTP ──

def _request(cfg: dict, method: str, url: str, body: dict = None, timeout: int = TIMEOUT) -> dict:
    if not cfg["server_key"]:
        raise MidtransError(400, "MIDTRANS_NOT_CONFIGURED", "Pembayaran online belum diaktifkan")
    auth = base64.b64encode(f"{cfg['server_key']}:".encode()).decode()
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode() if body is not None else None,
        method=method,
        headers={"Authorization": f"Basic {auth}", "Accept": "application/json",
                 "Content-Type": "application/json", "User-Agent": "moolai-gym/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read().decode() or "{}")
        except ValueError:
            detail = {}
        if e.code == 401:
            raise MidtransError(401, "MIDTRANS_UNAUTHORIZED", "Server key Midtrans tidak valid") from e
        if e.code == 404:
            raise MidtransError(404, "MIDTRANS_NOT_FOUND", detail.get("status_message") or "Transaksi tidak ditemukan") from e
        msgs = detail.get("error_messages") or [detail.get("status_message") or f"HTTP {e.code}"]
        raise MidtransError(502, "MIDTRANS_API_ERROR", f"Midtrans: {'; '.join(map(str, msgs))}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise MidtransError(502, "MIDTRANS_NETWORK_ERROR", "Tidak dapat terhubung ke Midtrans, coba lagi") from e
    # Core API kadang menjawab HTTP 200 dengan status_code galat di isinya
    code = str(data.get("status_code") or "")
    if code == "401":
        raise MidtransError(401, "MIDTRANS_UNAUTHORIZED", "Server key Midtrans tidak valid")
    if code == "404":
        raise MidtransError(404, "MIDTRANS_NOT_FOUND", data.get("status_message") or "Transaksi tidak ditemukan")
    return data


def create_snap(cfg: dict, *, order_id: str, amount: int, item_name: str, customer: dict,
                expiry_minutes: int = None, custom: tuple = ()) -> dict:
    """POST /snap/v1/transactions → {token, redirect_url}. amount rupiah bulat."""
    body = {
        "transaction_details": {"order_id": order_id, "gross_amount": amount},
        "item_details": [{"id": order_id[:50], "price": amount, "quantity": 1, "name": item_name[:50]}],
        "customer_details": customer,
        "enabled_payments": ENABLED_PAYMENTS,
    }
    if expiry_minutes:
        body["expiry"] = {"unit": "minute", "duration": max(int(expiry_minutes), 1)}
    for i, value in enumerate(custom[:3], start=1):
        body[f"custom_field{i}"] = str(value)[:255]
    r = _request(cfg, "POST", f"{SNAP_URL[cfg['is_production']]}/transactions", body)
    if not r.get("token"):
        raise MidtransError(502, "MIDTRANS_API_ERROR", "Midtrans tidak mengembalikan token pembayaran")
    return {"token": r["token"], "redirect_url": r.get("redirect_url")}


def get_status(cfg: dict, order_id: str) -> dict:
    """GET /v2/{order_id}/status. 404 (belum memilih metode di Snap) → {}."""
    try:
        return _request(cfg, "GET", f"{CORE_URL[cfg['is_production']]}/{order_id}/status")
    except MidtransError as e:
        if e.code == "MIDTRANS_NOT_FOUND":
            return {}
        raise


def simulator_url(status: dict) -> str:
    """Halaman Midtrans Sandbox Simulator untuk metode yang dipilih di Snap (uji coba saja)."""
    status = status or {}
    va = status.get("va_numbers") or []
    if va and va[0].get("bank"):
        return f"{SIMULATOR}/{str(va[0]['bank']).lower()}/va/index"
    if status.get("permata_va_number"):
        return f"{SIMULATOR}/permata/va/index"
    if status.get("bill_key") or status.get("payment_type") == "echannel":
        return f"{SIMULATOR}/mandiri/bill/index"
    if status.get("payment_type") in ("gopay", "shopeepay", "qris"):
        return f"{SIMULATOR}/qris/index"
    return SIMULATOR


def expire(cfg: dict, order_id: str) -> None:
    """Hentikan sesi lama (diganti / transaksi batal). Gagal diabaikan: sesi tetap kedaluwarsa sendiri."""
    try:
        _request(cfg, "POST", f"{CORE_URL[cfg['is_production']]}/{order_id}/expire", timeout=8)
    except MidtransError:
        pass


def test_connection(cfg: dict) -> None:
    """Cek server key: status transaksi khayalan. 401 = kunci salah; 404 / lainnya = kunci diterima."""
    try:
        _request(cfg, "GET", f"{CORE_URL[cfg['is_production']]}/__test_connection__/status")
    except MidtransError as e:
        if e.code not in ("MIDTRANS_NOT_FOUND", "MIDTRANS_API_ERROR"):
            raise


def outcome(status: dict) -> str:
    """transaction_status (+ fraud_status) → paid | failed | pending."""
    s, fraud = status.get("transaction_status"), status.get("fraud_status")
    if s == "settlement" or (s == "capture" and fraud in (None, "accept")):
        return "paid"
    if s in ("deny", "cancel", "expire", "failure"):
        return "failed"
    return "pending"


def verify_signature(cfg: dict, n: dict) -> bool:
    """signature_key = sha512(order_id + status_code + gross_amount + server_key), waktu-konstan."""
    sig = n.get("signature_key") or ""
    if not sig or not cfg["server_key"]:
        return False
    raw = f"{n.get('order_id', '')}{n.get('status_code', '')}{n.get('gross_amount', '')}{cfg['server_key']}"
    return hmac.compare_digest(sig, hashlib.sha512(raw.encode()).hexdigest())
