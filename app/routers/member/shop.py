"""
Member Shop Router - info pendukung katalog Toko (mis. item terlaris)
"""
import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, status, Depends, Query

from app.db import get_db_connection
from app.middleware import verify_bearer_token, get_branch_id

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/shop", tags=["Member - Shop"])

# item_type transaksi → kunci respons ('rental' = produk sewa → digabung ke product)
_TYPE_MAP = {
    "membership": "membership",
    "class_pass": "class_pass",
    "pt_package": "pt_package",
    "product": "product",
    "rental": "product",
}


@router.get("/popular")
def get_popular_items(
    days: int = Query(90, ge=1, le=365),
    auth: dict = Depends(verify_bearer_token),
    branch_id: Optional[int] = Depends(get_branch_id),
):
    """Item terlaris per item_type (berdasarkan quantity) dari transaksi PAID
    dalam N hari terakhir, difilter per cabang (X-Branch-Id)."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        where = [
            "t.payment_status = 'paid'",
            "COALESCE(t.paid_at, t.created_at) >= DATE_SUB(NOW(), INTERVAL %s DAY)",
            "ti.item_id IS NOT NULL",
            "ti.item_type IN ('membership','class_pass','pt_package','product','rental')",
        ]
        params: list = [days]
        if branch_id:
            where.append("t.branch_id = %s")
            params.append(branch_id)

        cursor.execute(
            f"""
            SELECT ti.item_type, ti.item_id, MAX(ti.item_name) AS item_name,
                   SUM(ti.quantity) AS total_qty
            FROM transaction_items ti
            JOIN transactions t ON t.id = ti.transaction_id
            WHERE {' AND '.join(where)}
            GROUP BY ti.item_type, ti.item_id
            ORDER BY total_qty DESC, ti.item_id ASC
            """,
            params,
        )
        rows = cursor.fetchall()

        result = {k: None for k in ("membership", "class_pass", "pt_package", "product")}
        totals: dict = {}
        for r in rows:
            key = _TYPE_MAP.get(r["item_type"])
            if not key:
                continue
            qty = int(r["total_qty"] or 0)
            # gabungkan product + rental dengan item_id yang sama
            agg_key = (key, r["item_id"])
            totals[agg_key] = totals.get(agg_key, 0) + qty
            current = result[key]
            if current is None or totals[agg_key] > current["quantity"]:
                result[key] = {
                    "item_id": r["item_id"],
                    "item_name": r["item_name"],
                    "quantity": totals[agg_key],
                }

        return {
            "success": True,
            "data": result,
            "days": days,
            "branch_id": branch_id,
        }

    except Exception as e:
        logger.error(f"Error getting popular items: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_POPULAR_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()
