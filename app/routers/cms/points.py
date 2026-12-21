"""
Poin & Referral (CMS) - saldo & riwayat poin member, penyesuaian manual,
ringkasan program. Aturan (nilai dapat poin, batas tukar, masa berlaku,
hadiah referral) ada di Pengaturan → grup "Poin & Referral".
"""
import logging
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.db import get_db_connection
from app.middleware import check_permission, verify_bearer_token
from app.services import points as pts
from app.services.notify import notify

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/points", tags=["CMS - Points & Referral"])


class AdjustPointsRequest(BaseModel):
    delta: int = Field(..., ge=-10_000_000, le=10_000_000)
    reason: str = Field(..., min_length=3, max_length=255)


def _fail(e: Exception, code: str):
    logger.error(f"{code}: {e}", exc_info=True)
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                         detail={"error_code": code, "message": str(e)})


@router.get("/member/{user_id}")
def member_points(user_id: int, limit: int = Query(30, ge=1, le=200), auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "member.view")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT id FROM users WHERE id = %s", (user_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail={"error_code": "MEMBER_NOT_FOUND", "message": "Member tidak ditemukan"})
        code = pts.ensure_referral_code(cursor, user_id)
        conn.commit()
        cursor.execute(
            """
            SELECT r.status, r.created_at, u.name AS referrer_name
            FROM referrals r JOIN users u ON u.id = r.referrer_id WHERE r.referee_id = %s
            """,
            (user_id,),
        )
        referred_by = cursor.fetchone()
        return {
            "success": True,
            "data": {
                **pts.points_summary(cursor, user_id),
                "referral_code": code,
                "referred_by": referred_by,
                "referrals": pts.referral_rows(cursor, user_id),
                "history": pts.ledger_rows(cursor, user_id, limit),
            },
        }
    except HTTPException:
        raise
    except Exception as e:
        raise _fail(e, "GET_POINTS_FAILED")
    finally:
        cursor.close()
        conn.close()


@router.post("/member/{user_id}/adjust")
def adjust_points(user_id: int, request: AdjustPointsRequest, auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "points.adjust")
    if request.delta == 0:
        raise HTTPException(status_code=400, detail={"error_code": "INVALID_DELTA", "message": "Jumlah poin tidak boleh 0"})
    reason = request.reason.strip()
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        result = pts.adjust(cursor, user_id, request.delta, reason, auth["user_id"])
        amount = f"{abs(request.delta):,}".replace(",", ".")
        notify(
            cursor, user_id, ntype="info",
            title="Poin bertambah" if request.delta > 0 else "Poin dikurangi",
            message=f"{'+' if request.delta > 0 else '-'}{amount} poin: {reason}",
            data={"target": "points"},
        )
        conn.commit()
        return {"success": True, "message": "Poin berhasil disesuaikan", "data": result}
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        raise _fail(e, "ADJUST_POINTS_FAILED")
    finally:
        cursor.close()
        conn.close()


@router.get("/summary")
def points_report(
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    auth: dict = Depends(verify_bearer_token),
):
    """Ringkasan program: poin beredar (kewajiban Rp), mutasi per jenis di
    periode, & konversi referral."""
    check_permission(auth, "report.view")
    date_to = date_to or date.today()
    date_from = date_from or date_to.replace(day=1)
    start, end = datetime.combine(date_from, datetime.min.time()), datetime.combine(date_to + timedelta(days=1), datetime.min.time())
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT COALESCE(SUM(points_balance), 0) AS n, SUM(points_balance > 0) AS members FROM users")
        outstanding = cursor.fetchone()
        cursor.execute(
            """
            SELECT type, COALESCE(SUM(delta), 0) AS total, COUNT(*) AS n FROM point_ledger
            WHERE created_at >= %s AND created_at < %s GROUP BY type
            """,
            (start, end),
        )
        by_type = {r["type"]: {"total": int(r["total"]), "count": r["n"]} for r in cursor.fetchall()}
        cursor.execute(
            """
            SELECT status, COUNT(*) AS n FROM referrals
            WHERE created_at >= %s AND created_at < %s GROUP BY status
            """,
            (start, end),
        )
        referrals = {r["status"]: r["n"] for r in cursor.fetchall()}
        cursor.execute(
            """
            SELECT u.id, u.name, COUNT(*) AS n FROM referrals r JOIN users u ON u.id = r.referrer_id
            WHERE r.status = 'rewarded' AND r.rewarded_at >= %s AND r.rewarded_at < %s
            GROUP BY u.id, u.name ORDER BY n DESC LIMIT 5
            """,
            (start, end),
        )
        top_referrers = cursor.fetchall()
        return {
            "success": True,
            "data": {
                "date_from": date_from.isoformat(),
                "date_to": date_to.isoformat(),
                "outstanding_points": int(outstanding["n"] or 0),
                "members_with_points": int(outstanding["members"] or 0),
                "by_type": by_type,
                "referrals": referrals,
                "top_referrers": top_referrers,
            },
        }
    except Exception as e:
        raise _fail(e, "POINTS_REPORT_FAILED")
    finally:
        cursor.close()
        conn.close()
