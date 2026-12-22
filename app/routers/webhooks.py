"""
Pemberitahuan dari payment gateway (tanpa login; keaslian dicek lewat tanda tangan).

POST /api/webhooks/midtrans — atur sebagai "Payment Notification URL" di dashboard
Midtrans: https://<host API>/api/webhooks/midtrans. Selalu menjawab 200 supaya
Midtrans tidak mengirim ulang tanpa henti; kegagalan dicatat di log (status tetap
bisa dicek ulang dari aplikasi).
"""
import logging

from fastapi import APIRouter, HTTPException, Request

from app.db import get_db_connection
from app.services import transaction_gateway as tg

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/webhooks", tags=["Webhook"])


@router.post("/midtrans")
async def midtrans_notification(request: Request):
    try:
        n = await request.json()
    except ValueError:
        return {"status": "ok"}
    if not isinstance(n, dict) or not n.get("order_id"):
        return {"status": "ok"}
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    stale = []
    try:
        result, stale = tg.handle_notification(cursor, n)
        conn.commit()
        if result in ("invalid_signature", "unknown_order"):
            logger.warning("Midtrans webhook %s: %s (%s)", result, n.get("order_id"), n.get("transaction_status"))
        else:
            logger.info("Midtrans webhook %s: %s → %s", n.get("order_id"), n.get("transaction_status"), result)
    except HTTPException as e:
        conn.rollback()
        logger.error("Midtrans webhook %s gagal: %s", n.get("order_id"), e.detail)
    except Exception:
        conn.rollback()
        logger.exception("Midtrans webhook %s gagal", n.get("order_id"))
    finally:
        cursor.close()
        conn.close()
    tg.expire_after_commit(stale)
    return {"status": "ok"}
