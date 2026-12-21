"""
CMS Check-ins Router - Admin management of check-ins
"""
import logging
from datetime import datetime, date, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel

from app.db import get_db_connection
from app.middleware import verify_bearer_token, check_permission, get_branch_id, require_branch_id
from app.services import checkin_service
from app.utils.branch_scope import ensure_branch_access

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/checkins", tags=["CMS - Check-ins"])


# ============== Request Models ==============

class ScanQRRequest(BaseModel):
    token: str


# ============== Endpoints ==============

@router.get("")
def get_all_checkins(
    user_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    currently_in: Optional[bool] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=100),
    auth: dict = Depends(verify_bearer_token),
    branch_id: Optional[int] = Depends(get_branch_id),
):
    """Get all check-ins with filters"""
    check_permission(auth, "checkin.view")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        where_clauses = []
        params = []

        if branch_id:
            where_clauses.append("mc.branch_id = %s")
            params.append(branch_id)

        if user_id:
            where_clauses.append("mc.user_id = %s")
            params.append(user_id)

        if search:
            where_clauses.append("(u.name LIKE %s OR u.email LIKE %s OR mm.membership_code LIKE %s)")
            search_term = f"%{search}%"
            params.extend([search_term, search_term, search_term])

        if date_from:
            where_clauses.append("DATE(mc.checkin_time) >= %s")
            params.append(date_from)

        if date_to:
            where_clauses.append("DATE(mc.checkin_time) <= %s")
            params.append(date_to)

        # "Sedang di gym" = check-in gym yang belum checkout (kelas/PT tidak dihitung)
        if currently_in is True:
            where_clauses.append("mc.checkin_type = 'gym' AND mc.checkout_time IS NULL")
        elif currently_in is False:
            where_clauses.append("NOT (mc.checkin_type = 'gym' AND mc.checkout_time IS NULL)")

        where_sql = " WHERE " + " AND ".join(where_clauses) if where_clauses else ""

        # Count total
        cursor.execute(
            f"""
            SELECT COUNT(*) as total
            FROM member_checkins mc
            JOIN users u ON mc.user_id = u.id
            LEFT JOIN member_memberships mm ON mc.membership_id = mm.id
            LEFT JOIN member_class_passes mcp ON mc.class_pass_id = mcp.id
            LEFT JOIN class_packages cpt ON mcp.class_package_id = cpt.id
            LEFT JOIN branches b ON mc.branch_id = b.id
            {where_sql}
            """,
            params
        )
        total = cursor.fetchone()["total"]

        # Get data
        offset = (page - 1) * limit
        cursor.execute(
            f"""
            SELECT mc.*, u.name as member_name, u.email as member_email, u.phone as member_phone,
                   mm.membership_code, mp.name as package_name,
                   staff.name as checked_in_by_name,
                   cpt.name as class_pass_name,
                   b.name as branch_name, b.code as branch_code
            FROM member_checkins mc
            JOIN users u ON mc.user_id = u.id
            LEFT JOIN member_memberships mm ON mc.membership_id = mm.id
            LEFT JOIN membership_packages mp ON mm.package_id = mp.id
            LEFT JOIN users staff ON mc.checked_in_by = staff.id
            LEFT JOIN member_class_passes mcp ON mc.class_pass_id = mcp.id
            LEFT JOIN class_packages cpt ON mcp.class_package_id = cpt.id
            LEFT JOIN branches b ON mc.branch_id = b.id
            {where_sql}
            ORDER BY mc.checkin_time DESC
            LIMIT %s OFFSET %s
            """,
            params + [limit, offset],
        )
        checkins = cursor.fetchall()

        # Calculate duration for each
        for c in checkins:
            if c["checkout_time"]:
                c["duration_minutes"] = int(
                    (c["checkout_time"] - c["checkin_time"]).total_seconds() / 60
                )
            else:
                c["duration_minutes"] = int(
                    (datetime.now() - c["checkin_time"]).total_seconds() / 60
                )
                c["is_currently_in"] = c["checkin_type"] == "gym"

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

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting check-ins: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_CHECKINS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/today")
def get_today_checkins(
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=100),
    auth: dict = Depends(verify_bearer_token),
    branch_id: Optional[int] = Depends(get_branch_id),
):
    """Get today's check-ins with summary"""
    check_permission(auth, "checkin.view")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        today_start = datetime.combine(date.today(), datetime.min.time())
        today_end = datetime.combine(date.today(), datetime.max.time())

        branch_filter = ""
        branch_params = ()
        if branch_id:
            branch_filter = " AND mc.branch_id = %s"
            branch_params = (branch_id,)

        # Count total
        cursor.execute(
            f"""
            SELECT COUNT(*) as total FROM member_checkins mc
            WHERE mc.checkin_time BETWEEN %s AND %s{branch_filter}
            """,
            (today_start, today_end) + branch_params,
        )
        total = cursor.fetchone()["total"]

        # Get data
        offset = (page - 1) * limit
        cursor.execute(
            f"""
            SELECT mc.*, u.name as member_name, u.email as member_email, u.phone as member_phone,
                   mm.membership_code, mp.name as package_name,
                   cpt.name as class_pass_name,
                   b.name as branch_name, b.code as branch_code
            FROM member_checkins mc
            JOIN users u ON mc.user_id = u.id
            LEFT JOIN member_memberships mm ON mc.membership_id = mm.id
            LEFT JOIN membership_packages mp ON mm.package_id = mp.id
            LEFT JOIN member_class_passes mcp ON mc.class_pass_id = mcp.id
            LEFT JOIN class_packages cpt ON mcp.class_package_id = cpt.id
            LEFT JOIN branches b ON mc.branch_id = b.id
            WHERE mc.checkin_time BETWEEN %s AND %s{branch_filter}
            ORDER BY mc.checkin_time DESC
            LIMIT %s OFFSET %s
            """,
            (today_start, today_end) + branch_params + (limit, offset),
        )
        checkins = cursor.fetchall()

        # Get summary
        cursor.execute(
            f"""
            SELECT
                COUNT(*) as total_checkins,
                COUNT(DISTINCT mc.user_id) as unique_members,
                COUNT(CASE WHEN mc.checkin_type = 'gym' AND mc.checkout_time IS NULL THEN 1 END) as currently_in,
                COUNT(CASE WHEN mc.checkin_type = 'gym' THEN 1 END) as gym_checkins,
                COUNT(CASE WHEN mc.checkin_type = 'class_only' THEN 1 END) as class_only_checkins,
                COUNT(CASE WHEN mc.checkin_type = 'pt' THEN 1 END) as pt_checkins
            FROM member_checkins mc
            WHERE mc.checkin_time BETWEEN %s AND %s{branch_filter}
            """,
            (today_start, today_end) + branch_params,
        )
        summary = cursor.fetchone()

        return {
            "success": True,
            "data": checkins,
            "summary": summary,
            "pagination": {
                "page": page,
                "limit": limit,
                "total": total,
                "total_pages": (total + limit - 1) // limit,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting today's check-ins: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_CHECKINS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/currently-in")
def get_currently_in_members(
    auth: dict = Depends(verify_bearer_token),
    branch_id: Optional[int] = Depends(get_branch_id),
):
    """Get members who are currently in the gym"""
    check_permission(auth, "checkin.view")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        branch_filter = ""
        branch_params = ()
        if branch_id:
            branch_filter = " AND mc.branch_id = %s"
            branch_params = (branch_id,)

        cursor.execute(
            f"""
            SELECT mc.*, u.name as member_name, u.email as member_email, u.phone as member_phone,
                   mm.membership_code, mp.name as package_name,
                   cpt.name as class_pass_name,
                   b.name as branch_name, b.code as branch_code
            FROM member_checkins mc
            JOIN users u ON mc.user_id = u.id
            LEFT JOIN member_memberships mm ON mc.membership_id = mm.id
            LEFT JOIN membership_packages mp ON mm.package_id = mp.id
            LEFT JOIN member_class_passes mcp ON mc.class_pass_id = mcp.id
            LEFT JOIN class_packages cpt ON mcp.class_package_id = cpt.id
            LEFT JOIN branches b ON mc.branch_id = b.id
            WHERE mc.checkin_type = 'gym' AND mc.checkout_time IS NULL{branch_filter}
            ORDER BY mc.checkin_time ASC
            """,
            branch_params,
        )
        members = cursor.fetchall()

        for m in members:
            m["duration_minutes"] = int(
                (datetime.now() - m["checkin_time"]).total_seconds() / 60
            )

        return {
            "success": True,
            "data": members,
            "total": len(members),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting currently in members: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_CURRENTLY_IN_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/{checkin_id}/checkout")
def force_checkout(checkin_id: int, auth: dict = Depends(verify_bearer_token)):
    """Force checkout a member (admin)"""
    check_permission(auth, "checkin.update")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Check checkin exists and not checked out
        cursor.execute(
            """
            SELECT mc.*, u.name as member_name
            FROM member_checkins mc
            JOIN users u ON mc.user_id = u.id
            WHERE mc.id = %s
            """,
            (checkin_id,),
        )
        checkin = cursor.fetchone()

        if not checkin:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "CHECKIN_NOT_FOUND", "message": "Check-in tidak ditemukan"},
            )

        # Staff/role terbatas hanya boleh checkout member di cabangnya sendiri
        ensure_branch_access(cursor, auth, checkin["branch_id"])

        if checkin["checkout_time"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"error_code": "ALREADY_CHECKED_OUT", "message": "Member sudah checkout"},
            )

        # Force checkout (conditional: hanya bila masih terbuka)
        checkout_time = datetime.now()
        cursor.execute(
            "UPDATE member_checkins SET checkout_time = %s, "
            "notes = CONCAT_WS(' | ', notes, %s) WHERE id = %s AND checkout_time IS NULL",
            (checkout_time, f"Force checkout oleh user #{auth['user_id']}", checkin_id),
        )
        if cursor.rowcount != 1:
            conn.rollback()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"error_code": "ALREADY_CHECKED_OUT", "message": "Member sudah checkout"},
            )
        conn.commit()

        duration_minutes = int((checkout_time - checkin["checkin_time"]).total_seconds() / 60)

        return {
            "success": True,
            "message": f"Checkout berhasil untuk {checkin['member_name']}",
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
        logger.error(f"Error during force checkout: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "FORCE_CHECKOUT_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/scan-qr")
def scan_qr_checkin(
    request: ScanQRRequest,
    auth: dict = Depends(verify_bearer_token),
    branch_id: int = Depends(require_branch_id),
):
    """Scan member QR token to perform check-in (staff action)"""
    check_permission(auth, "checkin.create")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Look up token (lock supaya token tidak bisa dipakai dua kali bersamaan)
        cursor.execute(
            """
            SELECT cqt.*, u.name as member_name, u.email as member_email
            FROM checkin_qr_tokens cqt
            JOIN users u ON cqt.user_id = u.id
            WHERE cqt.token = %s
            FOR UPDATE OF cqt
            """,
            (request.token,),
        )
        token_row = cursor.fetchone()

        if not token_row:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"error_code": "QR_TOKEN_INVALID", "message": "QR code tidak valid"},
            )

        if token_row["is_used"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"error_code": "QR_TOKEN_USED", "message": "QR code sudah digunakan"},
            )

        if token_row["expires_at"] < datetime.now():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"error_code": "QR_TOKEN_EXPIRED", "message": "QR code sudah expired, minta member generate ulang"},
            )

        member_user_id = token_row["user_id"]
        checkin_type = token_row["checkin_type"]
        member_name = token_row["member_name"]

        # Serialisasi per member: cegah 2 check-in gym terbuka bersamaan
        checkin_service.lock_user(cursor, member_user_id)

        # Mark token as used (ikut transaksi; rollback bila validasi gagal)
        cursor.execute(
            "UPDATE checkin_qr_tokens SET is_used = 1, used_at = %s WHERE id = %s AND is_used = 0",
            (datetime.now(), token_row["id"]),
        )
        if cursor.rowcount != 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"error_code": "QR_TOKEN_USED", "message": "QR code sudah digunakan"},
            )

        # ── KEHADIRAN KELAS / PT: tidak pernah checkout gym ──
        if checkin_type in ("class_only", "pt"):
            data = checkin_service.process_qr_attendance(
                cursor, token_row, actor_user_id=auth["user_id"], scanner_branch_id=branch_id,
            )
            conn.commit()
            what = f"kelas {data.get('class_name')}" if checkin_type == "class_only" else "PT"
            message = f"Kehadiran {what} untuk {member_name} berhasil dicatat"
            if data.get("gym_checked_in"):
                message += " (member masih check-in di gym)"
            return {"success": True, "message": message, "data": data}

        # ── GYM: ikuti aksi yang dipilih saat QR dibuat (check-in / check-out) ──
        open_gym = checkin_service.get_open_gym_checkin(cursor, member_user_id)
        wants_checkout = bool(token_row.get("is_checkout"))
        if wants_checkout and not open_gym:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"error_code": "ALREADY_CHECKED_OUT",
                        "message": f"{member_name} sudah check-out (mis. otomatis). Minta member buat QR baru."},
            )
        if open_gym and not wants_checkout:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"error_code": "ALREADY_CHECKED_IN",
                        "message": f"{member_name} sudah check-in pukul "
                                   f"{open_gym['checkin_time'].strftime('%H:%M')} (mis. lewat kamera)."},
            )
        if open_gym:
            checkout_time = checkin_service.perform_gym_checkout(cursor, open_gym)
            conn.commit()
            duration_minutes = int((checkout_time - open_gym["checkin_time"]).total_seconds() / 60)
            return {
                "success": True,
                "message": f"Check-out berhasil untuk {member_name}",
                "data": {
                    "action": "checkout",
                    "checkin_id": open_gym["id"],
                    "member_name": member_name,
                    "member_email": token_row["member_email"],
                    "checkin_type": "gym",
                    "checkin_time": open_gym["checkin_time"].isoformat(),
                    "checkout_time": checkout_time.isoformat(),
                    "duration_minutes": duration_minutes,
                },
            }

        # ── Datang untuk kelas/PT: jendela kehadiran terbuka → tandai hadir; jendela
        #    kedatangan (jam mulai - *_cancel_hours) → arrived_at. Check-in gym (bila punya
        #    membership) tidak memotong visit; tanpa membership → cukup dicatat, tidak error.
        attended = checkin_service.attend_open_booking(
            cursor, member_user_id, branch_id, actor_user_id=auth["user_id"], method="qr_code", via="QR gym",
        )
        arrival = None if attended else checkin_service.record_class_arrival(cursor, member_user_id, branch_id)
        booking_ctx = attended or arrival
        if booking_ctx:
            gym = checkin_service.class_arrival_gym_checkin(
                cursor, member_user_id, branch_id, auth["user_id"], method="qr_code", subject="member",
            )
            conn.commit()
            response_data = {
                "action": "attendance" if attended else "class_arrival",
                "checkin_type": "class_only" if booking_ctx["kind"] == "class" else "pt",
                "booking_kind": booking_ctx["kind"],
                "booking_id": booking_ctx["id"],
                "booking_label": booking_ctx["label"],
                "member_name": member_name,
                "member_email": token_row["member_email"],
                "gym_checked_in": gym is not None,
                "visit_deducted": False,
            }
            if attended:
                response_data["attendance_checkin_id"] = attended["checkin_id"]
            else:
                response_data["arrived_at"] = booking_ctx["arrived_at"].isoformat()
            if gym:
                response_data["checkin_id"] = gym["checkin_id"]
                response_data["package_name"] = gym["membership"]["package_name"]
                if gym["visit_remaining"] is not None:
                    response_data["visit_remaining"] = gym["visit_remaining"]
                    response_data["visit_note"] = gym["visit_note"]
            if attended:
                message = f"Kehadiran {booking_ctx['label']} untuk {member_name} berhasil dicatat"
                if gym:
                    message += " + check-in gym (visit tidak dipotong)" if gym["visit_remaining"] is not None \
                        else " + check-in gym"
            else:
                message = checkin_service.arrival_message(member_name, booking_ctx)
                if gym:
                    message += " Check-in gym berhasil" + (
                        " (visit tidak dipotong)." if gym["visit_remaining"] is not None else ".")
            return {"success": True, "message": message, "data": response_data}

        result = checkin_service.perform_gym_checkin(
            cursor, member_user_id, branch_id, auth["user_id"], method="qr_code", subject="member",
        )
        conn.commit()

        membership = result["membership"]
        response_data = {
            "action": "checkin",
            "checkin_type": "gym",
            "checkin_id": result["checkin_id"],
            "member_name": member_name,
            "member_email": token_row["member_email"],
            "package_name": membership["package_name"],
            "visit_deducted": result["visit_deducted"],
        }
        message = f"Check-in berhasil untuk {member_name}"
        if result["visit_remaining"] is not None:
            response_data["visit_remaining"] = result["visit_remaining"]
            response_data["visit_note"] = result["visit_note"]
            if not result["visit_deducted"]:
                message += f" — {result['visit_note']}"

        return {
            "success": True,
            "message": message,
            "data": response_data,
        }

    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error during QR scan check-in: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "SCAN_QR_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()
