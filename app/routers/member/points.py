"""
Member Points Router - saldo & riwayat poin, kode referral, pakai kode referral.
"""
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.db import get_db_connection
from app.middleware import verify_bearer_token
from app.services import points as pts

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/points", tags=["Member - Points"])


class ApplyReferralRequest(BaseModel):
    code: str = Field(..., min_length=3, max_length=16)


def _fail(e: Exception, code: str):
    logger.error(f"{code}: {e}", exc_info=True)
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                         detail={"error_code": code, "message": str(e)})


@router.get("")
def my_points(auth: dict = Depends(verify_bearer_token)):
    """Saldo + aturan program + kode referral (dibuat otomatis saat pertama dibuka)."""
    user_id = auth["user_id"]
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        s = pts.load_points_settings(cursor)
        code = pts.ensure_referral_code(cursor, user_id)
        conn.commit()
        cursor.execute(
            """
            SELECT COUNT(*) AS total, SUM(status = 'rewarded') AS rewarded,
                   SUM(status IN ('pending', 'qualified')) AS waiting,
                   COALESCE(SUM(referrer_points), 0) AS points
            FROM referrals WHERE referrer_id = %s
            """,
            (user_id,),
        )
        stats = cursor.fetchone()
        cursor.execute(
            """
            SELECT r.status, r.release_at, u.name AS referrer_name
            FROM referrals r JOIN users u ON u.id = r.referrer_id WHERE r.referee_id = %s
            """,
            (user_id,),
        )
        referred_by = cursor.fetchone()
        return {
            "success": True,
            "data": {
                **pts.points_summary(cursor, user_id),
                "enabled": s["points_enabled"],
                "rules": {
                    "earn_percent": s["points_earn_percent"],
                    "redeem_min": s["points_redeem_min"],
                    "redeem_max_percent": s["points_redeem_max_percent"],
                    "expiry_months": s["points_expiry_months"],
                },
                "referral": {
                    "enabled": s["referral_enabled"],
                    "code": code,
                    "referrer_points": s["referral_referrer_points"],
                    "referee_points": s["referral_referee_points"],
                    "min_purchase": s["referral_min_purchase"],
                    "hold_days": s["referral_hold_days"],
                    "total": int(stats["total"] or 0),
                    "rewarded": int(stats["rewarded"] or 0),
                    "waiting": int(stats["waiting"] or 0),
                    "points_earned": int(stats["points"] or 0),
                    "referred_by": referred_by,
                    "can_apply": pts.referral_eligibility(cursor, user_id) is None,
                },
            },
        }
    except HTTPException:
        raise
    except Exception as e:
        raise _fail(e, "GET_POINTS_FAILED")
    finally:
        cursor.close()
        conn.close()


@router.get("/history")
def my_points_history(
    page: int = Query(1, ge=1),
    limit: int = Query(30, ge=1, le=100),
    auth: dict = Depends(verify_bearer_token),
):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        rows = pts.ledger_rows(cursor, auth["user_id"], limit, (page - 1) * limit)
        return {"success": True, "data": rows, "pagination": {"page": page, "limit": limit, "has_more": len(rows) == limit}}
    except Exception as e:
        raise _fail(e, "GET_POINTS_HISTORY_FAILED")
    finally:
        cursor.close()
        conn.close()


@router.get("/referrals")
def my_referrals(auth: dict = Depends(verify_bearer_token)):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        return {"success": True, "data": pts.referral_rows(cursor, auth["user_id"])}
    except Exception as e:
        raise _fail(e, "GET_REFERRALS_FAILED")
    finally:
        cursor.close()
        conn.close()


@router.post("/referral")
def apply_referral(request: ApplyReferralRequest, auth: dict = Depends(verify_bearer_token)):
    """Member baru (belum pernah bertransaksi) memasukkan kode referral teman."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        pts.lock_user(cursor, auth["user_id"])
        result = pts.apply_referral_code(cursor, auth["user_id"], request.code)
        conn.commit()
        return {
            "success": True,
            "message": f"Kode dari {result['referrer_name']} berhasil dipakai. Bonus poin masuk setelah pembelian pertamamu.",
            "data": result,
        }
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        raise _fail(e, "APPLY_REFERRAL_FAILED")
    finally:
        cursor.close()
        conn.close()
