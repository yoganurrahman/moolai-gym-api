"""
Member Settings Router - Public tax/service charge settings
"""
import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, status, Depends

from app.db import get_db_connection
from app.middleware import verify_bearer_token, get_branch_id
from app.services.face_checkin_service import get_branch_checkin_settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/settings", tags=["Member - Settings"])


@router.get("/tax")
def get_tax_settings(auth: dict = Depends(verify_bearer_token)):
    """Get tax and service charge settings for checkout display"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            "SELECT `key`, `value` FROM settings WHERE `key` IN "
            "('tax_enabled', 'tax_percentage', 'service_charge_enabled', 'service_charge_percentage')"
        )
        rows = cursor.fetchall()
        settings = {row["key"]: row["value"] for row in rows}

        return {
            "success": True,
            "data": {
                "tax_enabled": settings.get("tax_enabled", "false") == "true",
                "tax_percentage": float(settings.get("tax_percentage", "0")),
                "service_charge_enabled": settings.get("service_charge_enabled", "false") == "true",
                "service_charge_percentage": float(settings.get("service_charge_percentage", "0")),
            },
        }

    except Exception as e:
        logger.error(f"Error getting tax settings: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_TAX_SETTINGS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/checkin")
def get_checkin_settings(
    auth: dict = Depends(verify_bearer_token),
    branch_id: Optional[int] = Depends(get_branch_id),
):
    """Get check-in related settings for member app (+ metode check-in aktif di cabang)"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            "SELECT `key`, `value` FROM settings WHERE `key` IN "
            "('checkin_cooldown_minutes', 'class_checkin_before_minutes', 'pt_checkin_before_minutes')"
        )
        rows = cursor.fetchall()
        settings = {row["key"]: row["value"] for row in rows}

        # Cabang aktif: X-Branch-Id, fallback cabang default member
        if not branch_id:
            cursor.execute("SELECT default_branch_id FROM users WHERE id = %s", (auth["user_id"],))
            user = cursor.fetchone()
            branch_id = user["default_branch_id"] if user else None
        methods = get_branch_checkin_settings(cursor, branch_id)

        return {
            "success": True,
            "data": {
                **methods,
                "checkin_cooldown_minutes": int(settings.get("checkin_cooldown_minutes", "60")),
                "class_checkin_before_minutes": int(settings.get("class_checkin_before_minutes", "0")),
                "pt_checkin_before_minutes": int(settings.get("pt_checkin_before_minutes", "0")),
            },
        }

    except Exception as e:
        logger.error(f"Error getting checkin settings: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_CHECKIN_SETTINGS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/payment-options")
def get_payment_options(all: bool = False, auth: dict = Depends(verify_bearer_token)):
    """Metode bayar aktif untuk checkout member (Settings → Keuangan di CMS).
    all=true → semua metode (untuk label riwayat transaksi lama)."""
    from app.routers.cms.finance import payment_options_rows

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        rows = payment_options_rows(cursor, None if all else "member")
        from app.services import midtrans as mt
        return {
            "success": True,
            # Bayar online (Midtrans) aktif → metode "qris" dibayar lewat halaman Midtrans
            "online_payment": {"available": mt.is_ready(mt.read_settings(cursor)), "code": mt.PAYMENT_OPTION_CODE},
            "data": [
                {k: r[k] for k in ("code", "name", "icon", "instructions", "is_active", "show_member")}
                for r in rows
            ],
        }
    finally:
        cursor.close()
        conn.close()
