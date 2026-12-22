"""
Pengaturan pembayaran online (Midtrans) di CMS: kunci disamarkan, mode
sandbox / production, tes koneksi. Dana Midtrans masuk ke akun tujuan metode
bayar "QRIS / VA / CC / Lainnya" (Settings → Keuangan → Metode Bayar).
"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.db import get_db_connection
from app.middleware import check_permission, verify_bearer_token
from app.services import midtrans as mt

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/payment-gateway", tags=["CMS - Pembayaran Online"])


class MidtransSettingsBody(BaseModel):
    # None = tidak diubah (kunci lama tetap); string kosong = hapus
    server_key: Optional[str] = Field(None, max_length=200)
    client_key: Optional[str] = Field(None, max_length=200)
    is_production: Optional[bool] = None


def _view(cursor) -> dict:
    cfg = mt.read_settings(cursor)
    cursor.execute(
        """
        SELECT po.name, a.name AS account_name FROM payment_options po
        LEFT JOIN fin_accounts a ON a.id = po.default_account_id WHERE po.code = %s
        """,
        (mt.PAYMENT_OPTION_CODE,),
    )
    po = cursor.fetchone() or {}
    return {**mt.public_settings(cfg), "webhook_path": "/api/webhooks/midtrans",
            "payment_option": po.get("name"), "account_name": po.get("account_name")}


@router.get("/midtrans")
def get_midtrans(auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "settings.view")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        return {"success": True, "data": _view(cursor)}
    finally:
        cursor.close()
        conn.close()


@router.put("/midtrans")
def save_midtrans(body: MidtransSettingsBody, auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "settings.update")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        mt.save_settings(cursor, body.model_dump())
        conn.commit()
        return {"success": True, "message": "Pengaturan Midtrans disimpan", "data": _view(cursor)}
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


@router.post("/midtrans/test")
def test_midtrans(auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "settings.update")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cfg = mt.read_settings(cursor)
    finally:
        cursor.close()
        conn.close()
    try:
        mt.test_connection(cfg)
    except mt.MidtransError as e:
        raise HTTPException(400 if e.status < 500 else 502, {"error_code": e.code, "message": e.message})
    mode = "Production" if cfg["is_production"] else "Sandbox"
    return {"success": True, "message": f"Terhubung ke Midtrans ({mode}), server key diterima"}
