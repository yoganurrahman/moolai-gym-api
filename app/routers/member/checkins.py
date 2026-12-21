"""
Member Check-ins Router - Member check-in/out via QR
"""
import logging
import secrets
from datetime import datetime, date, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel

from app.db import get_db_connection
from app.middleware import verify_bearer_token, require_branch_id
from app.services import checkin_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/checkins", tags=["Member - Check-ins"])

QR_TOKEN_TTL_SECONDS = 60  # QR token expires after 1 minute


# ============== Request Models ==============

class GenerateQRRequest(BaseModel):
    checkin_type: str  # 'gym', 'class_only' or 'pt'
    booking_id: Optional[int] = None  # Required if checkin_type in ('class_only', 'pt')


# ============== Endpoints ==============

@router.post("/scan")
def scan_checkin(auth: dict = Depends(verify_bearer_token)):
    """
    DINONAKTIFKAN: self check-in tanpa staff tidak diizinkan.
    Check-in gym harus lewat QR (generate-qr) yang di-scan staff di CMS.
    """
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail={
            "error_code": "SELF_CHECKIN_DISABLED",
            "message": "Check-in mandiri tidak tersedia. Tunjukkan QR check-in ke staff gym.",
        },
    )


@router.post("/generate-qr")
def generate_qr_token(
    request: GenerateQRRequest,
    branch_id: int = Depends(require_branch_id),
    auth: dict = Depends(verify_bearer_token),
):
    """
    Generate a QR token (expires in 1 minute).
    - gym: check-in gym, atau check-out bila member masih check-in gym.
    - class_only / pt: SELALU kehadiran booking (tidak pernah checkout gym).
    """
    if request.checkin_type not in ("gym", "class_only", "pt"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error_code": "INVALID_CHECKIN_TYPE", "message": "checkin_type harus 'gym', 'class_only', atau 'pt'"},
        )

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        user_id = auth["user_id"]
        open_gym = checkin_service.get_open_gym_checkin(cursor, user_id)
        is_checkout = False
        message = None

        if request.checkin_type == "gym":
            if open_gym:
                # QR gym saat masih di dalam → checkout
                is_checkout = True
                message = "Tunjukkan QR ini ke staff untuk check-out"
            else:
                # Validasi awal (divalidasi ulang saat scan)
                checkin_service.check_cooldown(cursor, user_id, "Anda")
                try:
                    checkin_service.find_valid_membership(cursor, user_id, subject="Anda")
                except HTTPException:
                    # Tanpa membership (class pass / PT saja) tetap boleh QR gym bila datang
                    # untuk kelas/PT hari ini di cabang ini (jendela kedatangan / kehadiran)
                    if not any(it["arrival_open"] or it["attendance_open"]
                               for it in checkin_service.find_today_bookings(cursor, user_id, branch_id)):
                        raise
                    message = "Tunjukkan QR ini ke staff — kedatanganmu untuk kelas/PT akan dicatat"
        else:
            if not request.booking_id:
                label = "kelas" if request.checkin_type == "class_only" else "PT"
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"error_code": "BOOKING_REQUIRED", "message": f"booking_id wajib untuk check-in {label}"},
                )
            if request.checkin_type == "class_only":
                checkin_service.validate_class_attendance(cursor, request.booking_id, user_id)
                label = "kelas"
            else:
                checkin_service.validate_pt_attendance(cursor, request.booking_id, user_id)
                label = "PT"
            if open_gym:
                message = f"Kamu masih check-in di gym — check-in {label} tetap tercatat"

        # Invalidate existing unused tokens for this user
        cursor.execute(
            "UPDATE checkin_qr_tokens SET is_used = 1 WHERE user_id = %s AND is_used = 0",
            (user_id,),
        )

        # Generate new token
        token = secrets.token_hex(16)
        expires_at = datetime.now() + timedelta(seconds=QR_TOKEN_TTL_SECONDS)

        cursor.execute(
            """
            INSERT INTO checkin_qr_tokens (user_id, token, checkin_type, booking_id, branch_id, expires_at)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (user_id, token, request.checkin_type,
             request.booking_id if request.checkin_type != "gym" else None, branch_id, expires_at),
        )
        conn.commit()

        return {
            "success": True,
            "message": message,
            "data": {
                "token": token,
                "checkin_type": request.checkin_type,
                "expires_at": expires_at.isoformat(),
                "ttl_seconds": QR_TOKEN_TTL_SECONDS,
                "is_checkout": is_checkout,
                "gym_checked_in": open_gym is not None,
                "message": message,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error generating QR token: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GENERATE_QR_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/checkout")
def checkout(auth: dict = Depends(verify_bearer_token)):
    """Check-out member"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Find active check-in
        cursor.execute(
            """
            SELECT * FROM member_checkins
            WHERE user_id = %s AND checkin_type = 'gym' AND checkout_time IS NULL
            ORDER BY checkin_time DESC
            LIMIT 1
            """,
            (auth["user_id"],),
        )
        checkin = cursor.fetchone()

        if not checkin:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error_code": "NO_ACTIVE_CHECKIN",
                    "message": "Anda belum check-in",
                },
            )

        # Update checkout time
        checkout_time = datetime.now()
        cursor.execute(
            "UPDATE member_checkins SET checkout_time = %s WHERE id = %s AND checkout_time IS NULL",
            (checkout_time, checkin["id"]),
        )
        conn.commit()

        # Calculate duration
        duration_minutes = int((checkout_time - checkin["checkin_time"]).total_seconds() / 60)

        return {
            "success": True,
            "message": "Check-out berhasil",
            "data": {
                "checkin_time": checkin["checkin_time"].isoformat(),
                "checkout_time": checkout_time.isoformat(),
                "duration_minutes": duration_minutes,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error during check-out: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "CHECKOUT_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/status")
def get_checkin_status(auth: dict = Depends(verify_bearer_token)):
    """Get current check-in status"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Find active check-in
        cursor.execute(
            """
            SELECT mc.*, mm.membership_code, mp.name as package_name,
                   br.name as branch_name, br.code as branch_code
            FROM member_checkins mc
            LEFT JOIN member_memberships mm ON mc.membership_id = mm.id
            LEFT JOIN membership_packages mp ON mm.package_id = mp.id
            LEFT JOIN branches br ON mc.branch_id = br.id
            WHERE mc.user_id = %s AND mc.checkin_type = 'gym' AND mc.checkout_time IS NULL
            ORDER BY mc.checkin_time DESC
            LIMIT 1
            """,
            (auth["user_id"],),
        )
        checkin = cursor.fetchone()

        if checkin:
            duration_minutes = int((datetime.now() - checkin["checkin_time"]).total_seconds() / 60)
            return {
                "success": True,
                "data": {
                    "is_checked_in": True,
                    "checkin_id": checkin["id"],
                    "checkin_time": checkin["checkin_time"].isoformat(),
                    "duration_minutes": duration_minutes,
                    "membership_code": checkin["membership_code"],
                    "package_name": checkin["package_name"],
                    "branch_name": checkin.get("branch_name"),
                    "branch_code": checkin.get("branch_code"),
                },
            }
        else:
            return {
                "success": True,
                "data": {
                    "is_checked_in": False,
                },
            }

    except Exception as e:
        logger.error(f"Error getting check-in status: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_STATUS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/history")
def get_my_checkin_history(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    auth: dict = Depends(verify_bearer_token),
):
    """Get check-in history for logged-in member"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Count total
        cursor.execute(
            "SELECT COUNT(*) as total FROM member_checkins WHERE user_id = %s",
            (auth["user_id"],),
        )
        total = cursor.fetchone()["total"]

        # Get data
        offset = (page - 1) * limit
        cursor.execute(
            """
            SELECT mc.*, mm.membership_code, mp.name as package_name,
                   br.name as branch_name, br.code as branch_code
            FROM member_checkins mc
            LEFT JOIN member_memberships mm ON mc.membership_id = mm.id
            LEFT JOIN membership_packages mp ON mm.package_id = mp.id
            LEFT JOIN branches br ON mc.branch_id = br.id
            WHERE mc.user_id = %s
            ORDER BY mc.checkin_time DESC
            LIMIT %s OFFSET %s
            """,
            (auth["user_id"], limit, offset),
        )
        checkins = cursor.fetchall()

        # Calculate duration for each
        for c in checkins:
            if c["checkout_time"]:
                c["duration_minutes"] = int(
                    (c["checkout_time"] - c["checkin_time"]).total_seconds() / 60
                )
            else:
                c["duration_minutes"] = None

        return {
            "success": True,
            "data": checkins,
            "pagination": {
                "page": page,
                "limit": limit,
                "total": total,
                "total_pages": (total + limit - 1) // limit,
            },
        }

    except Exception as e:
        logger.error(f"Error getting check-in history: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_HISTORY_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()
