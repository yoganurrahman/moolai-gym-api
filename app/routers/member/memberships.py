"""
Member Memberships Router - Member's membership endpoints
"""
import logging
import uuid
from datetime import datetime, date, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel, Field

from app.db import get_db_connection
from app.middleware import verify_bearer_token, require_branch_id
from app.tasks.membership_ops import AUTO_RENEW_MIN_DAYS, set_auto_renew

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/memberships", tags=["Member - Memberships"])


# ============== Request/Response Models ==============

class PurchaseMembershipRequest(BaseModel):
    package_id: int
    payment_method: str = Field(..., pattern=r"^[a-z0-9_]{2,30}$")  # kode payment_options
    auto_renew: bool = False
    notes: Optional[str] = None


class AutoRenewRequest(BaseModel):
    enabled: bool


class RenewMembershipRequest(BaseModel):
    membership_id: int
    payment_method: str = Field(..., pattern=r"^[a-z0-9_]{2,30}$")  # kode payment_options


class ChangeMembershipRequest(BaseModel):
    membership_id: int
    new_package_id: int
    payment_method: str = Field(..., pattern=r"^[a-z0-9_]{2,30}$")  # kode payment_options
    auto_renew: bool = False


# ============== Helper Functions ==============

def generate_membership_code():
    """Generate unique membership code"""
    return f"MBR-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


# ============== Endpoints ==============

@router.get("/my")
def get_my_membership(auth: dict = Depends(verify_bearer_token)):
    """Get current active membership for logged-in member"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT mm.*, mp.name as package_name, mp.package_type,
                   mp.include_classes, mp.facilities, mp.duration_days
            FROM member_memberships mm
            JOIN membership_packages mp ON mm.package_id = mp.id
            WHERE mm.user_id = %s AND mm.status = 'active'
            ORDER BY (mm.start_date <= CURDATE()) DESC, mm.start_date ASC, mm.created_at DESC
            LIMIT 1
            """,
            (auth["user_id"],),
        )
        membership = cursor.fetchone()

        if not membership:
            return {
                "success": True,
                "data": None,
                "message": "Anda belum memiliki membership aktif",
            }

        # Format response
        if membership.get("facilities"):
            import json
            membership["facilities"] = json.loads(membership["facilities"]) if isinstance(membership["facilities"], str) else membership["facilities"]

        # Calculate remaining days
        if membership.get("end_date"):
            remaining_days = (membership["end_date"] - date.today()).days
            membership["remaining_days"] = max(0, remaining_days)
        else:
            membership["remaining_days"] = None

        membership["auto_renew"] = bool(membership.get("auto_renew"))
        membership["auto_renew_available"] = bool(
            membership.get("end_date") and (membership.get("duration_days") or 0) >= AUTO_RENEW_MIN_DAYS
        )

        return {
            "success": True,
            "data": membership,
        }

    except Exception as e:
        logger.error(f"Error getting membership: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_MEMBERSHIP_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.put("/{membership_id}/auto-renew")
def update_my_auto_renew(membership_id: int, request: AutoRenewRequest, auth: dict = Depends(verify_bearer_token)):
    """Member menyalakan / mematikan perpanjangan otomatis membership miliknya."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        data = set_auto_renew(cursor, membership_id, request.enabled, user_id=auth["user_id"])
        conn.commit()
        return {
            "success": True,
            "message": "Auto renew dinyalakan" if request.enabled else "Auto renew dimatikan",
            "data": data,
        }
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error updating auto renew: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "AUTO_RENEW_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/history")
def get_membership_history(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    auth: dict = Depends(verify_bearer_token),
):
    """Get membership history for logged-in member"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Count total
        cursor.execute(
            "SELECT COUNT(*) as total FROM member_memberships WHERE user_id = %s",
            (auth["user_id"],),
        )
        total = cursor.fetchone()["total"]

        # Get data
        offset = (page - 1) * limit
        cursor.execute(
            """
            SELECT mm.*, mp.name as package_name, mp.package_type, mp.price,
                   b.name as branch_name, b.code as branch_code
            FROM member_memberships mm
            JOIN membership_packages mp ON mm.package_id = mp.id
            LEFT JOIN transactions t ON mm.transaction_id = t.id
            LEFT JOIN branches b ON t.branch_id = b.id
            WHERE mm.user_id = %s
            ORDER BY mm.created_at DESC
            LIMIT %s OFFSET %s
            """,
            (auth["user_id"], limit, offset),
        )
        memberships = cursor.fetchall()

        for m in memberships:
            m["price"] = float(m["price"]) if m.get("price") else 0

        return {
            "success": True,
            "data": memberships,
            "pagination": {
                "page": page,
                "limit": limit,
                "total": total,
                "total_pages": (total + limit - 1) // limit,
            },
        }

    except Exception as e:
        logger.error(f"Error getting membership history: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_HISTORY_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/packages")
def get_available_packages(auth: dict = Depends(verify_bearer_token)):
    """Get available membership packages for purchase"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT id, name, description, package_type, duration_days, visit_quota,
                   price, include_classes, class_quota, facilities
            FROM membership_packages
            WHERE is_active = 1
            ORDER BY sort_order ASC, price ASC
            """
        )
        packages = cursor.fetchall()

        for pkg in packages:
            if pkg.get("facilities"):
                import json
                pkg["facilities"] = json.loads(pkg["facilities"]) if isinstance(pkg["facilities"], str) else pkg["facilities"]
            pkg["price"] = float(pkg["price"]) if pkg.get("price") else 0
            pkg["include_classes"] = bool(pkg.get("include_classes"))

        return {
            "success": True,
            "data": packages,
        }

    except Exception as e:
        logger.error(f"Error getting packages: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_PACKAGES_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


# ============== Deprecated direct-activation endpoints ==============
# /purchase, /renew dan /change dulu langsung membuat transaksi `paid` +
# membership `active` tanpa pembayaran apa pun. Semua pembelian membership
# sekarang WAJIB lewat checkout pending (POST /api/member/transactions/checkout)
# yang diaktifkan saat admin menyetujui pembayaran.

def _gone():
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail={
            "error_code": "ENDPOINT_DEPRECATED",
            "message": "Pembelian membership harus melalui checkout Shop (POST /api/member/transactions/checkout)",
            "redirect": "/api/member/transactions/checkout",
        },
    )


@router.post("/purchase", deprecated=True)
def purchase_membership(auth: dict = Depends(verify_bearer_token)):
    """Deprecated: gunakan /api/member/transactions/checkout"""
    _gone()


@router.post("/renew", deprecated=True)
def renew_membership(auth: dict = Depends(verify_bearer_token)):
    """Deprecated: gunakan /api/member/transactions/checkout"""
    _gone()


@router.post("/change", deprecated=True)
def change_membership(auth: dict = Depends(verify_bearer_token)):
    """Deprecated: gunakan /api/member/transactions/checkout"""
    _gone()
