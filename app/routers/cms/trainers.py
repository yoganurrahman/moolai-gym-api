"""
Trainers Router - List Trainers
"""
import logging
from datetime import datetime
from typing import Optional, List

from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel, Field

from app.db import get_db_connection
from app.middleware import verify_bearer_token, check_permission, get_branch_id
from app.services.pt_service import (
    cancel_pt_booking as svc_cancel_pt_booking,
    move_bookings_to_trainer,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/trainers", tags=["CMS - Trainers"])


# ============== Request Models ==============

class TrainerCreate(BaseModel):
    user_id: int
    specialization: Optional[str] = None
    bio: Optional[str] = None
    experience_years: int = Field(0, ge=0)
    rate_per_session: Optional[float] = Field(None, gt=0)
    commission_percentage: float = Field(0, ge=0, le=100)
    certifications: Optional[List[str]] = None
    # Branches to assign at creation (first = primary). When omitted, the
    # current X-Branch-Id is used so the new trainer is visible right away.
    branch_ids: Optional[List[int]] = None


class TrainerUpdate(BaseModel):
    specialization: Optional[str] = None
    bio: Optional[str] = None
    experience_years: Optional[int] = Field(None, ge=0)
    rate_per_session: Optional[float] = Field(None, gt=0)
    commission_percentage: Optional[float] = Field(None, ge=0, le=100)
    certifications: Optional[List[str]] = None
    is_active: Optional[bool] = None


# ============== Public Endpoints ==============

@router.get("")
def get_trainers(
    specialization: Optional[str] = Query(None),
    is_active: bool = Query(True),
    auth: dict = Depends(verify_bearer_token),
    branch_id: Optional[int] = Depends(get_branch_id),
):
    """Get all trainers. Requires: trainer.view (staff punya, dipakai POS)"""
    check_permission(auth, "trainer.view")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        where_clauses = []
        params = []
        join_sql = ""

        if is_active:
            where_clauses.append("t.is_active = 1")

        if specialization:
            where_clauses.append("t.specialization LIKE %s")
            params.append(f"%{specialization}%")

        if branch_id:
            join_sql = "JOIN trainer_branches tb ON t.id = tb.trainer_id"
            where_clauses.append("tb.branch_id = %s")
            params.append(branch_id)

        where_sql = " WHERE " + " AND ".join(where_clauses) if where_clauses else ""

        cursor.execute(
            f"""
            SELECT t.*, u.name, u.email, u.phone, u.avatar
            FROM trainers t
            JOIN users u ON t.user_id = u.id
            {join_sql}
            {where_sql}
            ORDER BY u.name ASC
            """,
            params,
        )
        trainers = cursor.fetchall()

        # Format response
        for trainer in trainers:
            trainer["rate_per_session"] = float(trainer["rate_per_session"]) if trainer.get("rate_per_session") else None
            trainer["commission_percentage"] = float(trainer["commission_percentage"]) if trainer.get("commission_percentage") else 0
            if trainer.get("certifications"):
                import json
                trainer["certifications"] = json.loads(trainer["certifications"]) if isinstance(trainer["certifications"], str) else trainer["certifications"]

        return {
            "success": True,
            "data": trainers,
        }

    except Exception as e:
        logger.error(f"Error getting trainers: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_TRAINERS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/{trainer_id}")
def get_trainer(trainer_id: int, auth: dict = Depends(verify_bearer_token)):
    """Get trainer detail. Requires: trainer.view"""
    check_permission(auth, "trainer.view")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT t.*, u.name, u.email, u.phone, u.avatar
            FROM trainers t
            JOIN users u ON t.user_id = u.id
            WHERE t.id = %s
            """,
            (trainer_id,),
        )
        trainer = cursor.fetchone()

        if not trainer:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "TRAINER_NOT_FOUND", "message": "Trainer tidak ditemukan"},
            )

        # Get assigned branches
        cursor.execute(
            """
            SELECT b.id, b.name, b.code, b.address, tb.is_primary, tb.created_at AS assigned_at
            FROM trainer_branches tb
            JOIN branches b ON tb.branch_id = b.id
            WHERE tb.trainer_id = %s
            ORDER BY b.name ASC
            """,
            (trainer_id,),
        )
        trainer["branches"] = cursor.fetchall()

        # Get PT packages
        cursor.execute(
            """
            SELECT * FROM pt_packages
            WHERE (trainer_id = %s OR trainer_id IS NULL) AND is_active = 1
            ORDER BY session_count ASC
            """,
            (trainer_id,),
        )
        trainer["pt_packages"] = cursor.fetchall()

        for pkg in trainer["pt_packages"]:
            pkg["price"] = float(pkg["price"]) if pkg.get("price") else 0

        # Get class schedules
        cursor.execute(
            """
            SELECT cs.*, ct.name as class_name, ct.color
            FROM class_schedules cs
            JOIN class_types ct ON cs.class_type_id = ct.id
            WHERE cs.trainer_id = %s AND cs.is_active = 1
            ORDER BY cs.day_of_week, cs.start_time
            """,
            (trainer_id,),
        )
        trainer["class_schedules"] = cursor.fetchall()

        trainer["rate_per_session"] = float(trainer["rate_per_session"]) if trainer.get("rate_per_session") else None
        trainer["commission_percentage"] = float(trainer["commission_percentage"]) if trainer.get("commission_percentage") else 0

        return {
            "success": True,
            "data": trainer,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting trainer: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_TRAINER_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


# ============== Deactivation helper ==============

def _prepare_trainer_deactivation(cursor, trainer_id: int, future_bookings: Optional[str],
                                  reassign_to: Optional[int]) -> dict:
    """Handle a trainer's future PT bookings before deactivation.

    Without an option, deactivation is blocked (409) when the trainer still has
    future `booked` sessions. Options:
      - reassign_to=<trainer_id>: move active PT packages + future bookings to
        another active trainer (409 with conflicts if that trainer is busy)
      - future_bookings=cancel: cancel + refund all future bookings
    """
    cursor.execute(
        """
        SELECT id, user_id, member_pt_session_id, branch_id, booking_date, start_time, end_time
        FROM pt_bookings
        WHERE trainer_id = %s AND status = 'booked'
          AND TIMESTAMP(booking_date, start_time) > NOW()
        ORDER BY booking_date, start_time
        FOR UPDATE
        """,
        (trainer_id,),
    )
    future = cursor.fetchall()
    cursor.execute(
        """
        SELECT COUNT(*) AS cnt FROM member_pt_sessions
        WHERE trainer_id = %s AND status = 'active' AND expire_date >= CURDATE()
        """,
        (trainer_id,),
    )
    active_packages = cursor.fetchone()["cnt"]

    summary = {"future_bookings": len(future), "active_packages": active_packages,
               "moved_bookings": 0, "cancelled_bookings": 0, "reassigned_packages": 0}

    if reassign_to:
        if reassign_to == trainer_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"error_code": "INVALID_REASSIGN", "message": "Trainer pengganti harus berbeda"},
            )
        cursor.execute("SELECT id FROM trainers WHERE id = %s AND is_active = 1 FOR UPDATE", (reassign_to,))
        if not cursor.fetchone():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "TRAINER_NOT_FOUND", "message": "Trainer pengganti tidak ditemukan atau tidak aktif"},
            )
        conflicts = move_bookings_to_trainer(cursor, future, reassign_to)
        if conflicts:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "error_code": "REASSIGN_CONFLICT",
                    "message": "Sebagian jadwal tidak bisa dipindahkan ke trainer pengganti",
                    "conflicts": conflicts,
                },
            )
        summary["moved_bookings"] = len(future)
        cursor.execute(
            """
            UPDATE member_pt_sessions SET trainer_id = %s, updated_at = %s
            WHERE trainer_id = %s AND status = 'active' AND expire_date >= CURDATE()
            """,
            (reassign_to, datetime.now(), trainer_id),
        )
        summary["reassigned_packages"] = cursor.rowcount
    elif future_bookings == "cancel":
        for b in future:
            if svc_cancel_pt_booking(cursor, b["id"], reason="Trainer dinonaktifkan", refund=True):
                summary["cancelled_bookings"] += 1
    elif future:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error_code": "TRAINER_HAS_FUTURE_BOOKINGS",
                "message": (
                    f"Trainer masih memiliki {len(future)} jadwal PT mendatang. "
                    "Pindahkan ke trainer lain atau batalkan (sesi member dikembalikan)."
                ),
                "future_bookings": len(future),
                "active_packages": active_packages,
            },
        )
    return summary


def _deactivation_message(base: str, summary: dict) -> str:
    parts = [base]
    if summary.get("moved_bookings"):
        parts.append(f"{summary['moved_bookings']} jadwal dipindahkan")
    if summary.get("reassigned_packages"):
        parts.append(f"{summary['reassigned_packages']} paket PT dialihkan")
    if summary.get("cancelled_bookings"):
        parts.append(f"{summary['cancelled_bookings']} jadwal dibatalkan & sesi dikembalikan")
    return ", ".join(parts)


# ============== CMS Endpoints ==============

@router.post("", status_code=status.HTTP_201_CREATED)
def create_trainer(
    request: TrainerCreate,
    auth: dict = Depends(verify_bearer_token),
    branch_id: Optional[int] = Depends(get_branch_id),
):
    """Create a new trainer (CMS)"""
    check_permission(auth, "trainer.create")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Check if user exists
        cursor.execute("SELECT id, role_id FROM users WHERE id = %s", (request.user_id,))
        user = cursor.fetchone()
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "USER_NOT_FOUND", "message": "User tidak ditemukan"},
            )

        # Check if already a trainer
        cursor.execute("SELECT id FROM trainers WHERE user_id = %s", (request.user_id,))
        if cursor.fetchone():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"error_code": "ALREADY_TRAINER", "message": "User sudah terdaftar sebagai trainer"},
            )

        # Create trainer
        import json
        certifications_json = json.dumps(request.certifications) if request.certifications else None

        cursor.execute(
            """
            INSERT INTO trainers
            (user_id, specialization, bio, experience_years, rate_per_session, commission_percentage, certifications, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                request.user_id,
                request.specialization,
                request.bio,
                request.experience_years,
                request.rate_per_session,
                request.commission_percentage,
                certifications_json,
                datetime.now(),
            ),
        )
        trainer_id = cursor.lastrowid

        # Update user role to trainer
        cursor.execute(
            "SELECT id FROM roles WHERE name = 'trainer'",
        )
        trainer_role = cursor.fetchone()
        if trainer_role:
            cursor.execute(
                "UPDATE users SET role_id = %s WHERE id = %s",
                (trainer_role["id"], request.user_id),
            )

        # Assign branches so the trainer is visible in branch-filtered lists
        branch_ids = [b for b in (request.branch_ids or []) if b]
        if not branch_ids and branch_id:
            branch_ids = [branch_id]
        assigned = []
        for i, bid in enumerate(dict.fromkeys(branch_ids)):
            cursor.execute("SELECT id, name FROM branches WHERE id = %s AND is_active = 1", (bid,))
            br = cursor.fetchone()
            if not br:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"error_code": "INVALID_BRANCH", "message": f"Cabang {bid} tidak ditemukan atau tidak aktif"},
                )
            cursor.execute(
                "INSERT INTO trainer_branches (trainer_id, branch_id, is_primary) VALUES (%s, %s, %s)",
                (trainer_id, bid, 1 if i == 0 else 0),
            )
            assigned.append({"id": br["id"], "name": br["name"]})

        conn.commit()

        response = {
            "success": True,
            "message": "Trainer berhasil ditambahkan",
            "data": {"id": trainer_id, "branches": assigned},
        }
        if not assigned:
            response["warning"] = (
                "Trainer belum ditugaskan ke cabang mana pun sehingga belum tampil di daftar "
                "trainer cabang. Atur di Pengaturan > Cabang > Trainer."
            )
        return response

    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error creating trainer: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "CREATE_TRAINER_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.put("/{trainer_id}")
def update_trainer(
    trainer_id: int,
    request: TrainerUpdate,
    future_bookings: Optional[str] = Query(None, pattern=r"^cancel$"),
    reassign_to: Optional[int] = Query(None),
    auth: dict = Depends(verify_bearer_token),
):
    """Update a trainer (CMS)"""
    check_permission(auth, "trainer.update")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Check if trainer exists
        # Urutan lock sama dengan booking PT (paket → trainer): kunci paket aktif
        # trainer ini dulu supaya tidak deadlock dengan member yang sedang booking
        cursor.execute(
            "SELECT id FROM member_pt_sessions WHERE trainer_id = %s AND status = 'active' ORDER BY id FOR UPDATE",
            (trainer_id,),
        )
        cursor.fetchall()
        cursor.execute("SELECT id, is_active FROM trainers WHERE id = %s FOR UPDATE", (trainer_id,))
        current = cursor.fetchone()
        if not current:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "TRAINER_NOT_FOUND", "message": "Trainer tidak ditemukan"},
            )

        summary = None
        if request.is_active is False and current["is_active"]:
            summary = _prepare_trainer_deactivation(cursor, trainer_id, future_bookings, reassign_to)

        # Build update query
        update_fields = []
        params = []

        for field in ["specialization", "bio", "experience_years", "rate_per_session", "commission_percentage"]:
            value = getattr(request, field)
            if value is not None:
                update_fields.append(f"{field} = %s")
                params.append(value)

        if request.certifications is not None:
            import json
            update_fields.append("certifications = %s")
            params.append(json.dumps(request.certifications) if request.certifications else None)

        if request.is_active is not None:
            update_fields.append("is_active = %s")
            params.append(1 if request.is_active else 0)

        if not update_fields:
            return {"success": True, "message": "Tidak ada perubahan"}

        update_fields.append("updated_at = %s")
        params.append(datetime.now())
        params.append(trainer_id)

        cursor.execute(
            f"UPDATE trainers SET {', '.join(update_fields)} WHERE id = %s",
            params,
        )
        conn.commit()

        return {
            "success": True,
            "message": _deactivation_message("Trainer berhasil diupdate", summary) if summary else "Trainer berhasil diupdate",
            **({"data": summary} if summary else {}),
        }

    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error updating trainer: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "UPDATE_TRAINER_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.delete("/{trainer_id}")
def delete_trainer(
    trainer_id: int,
    future_bookings: Optional[str] = Query(None, pattern=r"^cancel$"),
    reassign_to: Optional[int] = Query(None),
    auth: dict = Depends(verify_bearer_token),
):
    """Deactivate a trainer (CMS).

    Blocked (409 TRAINER_HAS_FUTURE_BOOKINGS) while the trainer has future
    booked PT sessions unless ?reassign_to=<trainer_id> or
    ?future_bookings=cancel is given.
    """
    check_permission(auth, "trainer.delete")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Urutan lock sama dengan booking PT (paket → trainer): kunci paket aktif
        # trainer ini dulu supaya tidak deadlock dengan member yang sedang booking
        cursor.execute(
            "SELECT id FROM member_pt_sessions WHERE trainer_id = %s AND status = 'active' ORDER BY id FOR UPDATE",
            (trainer_id,),
        )
        cursor.fetchall()
        cursor.execute("SELECT id FROM trainers WHERE id = %s FOR UPDATE", (trainer_id,))
        if not cursor.fetchone():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "TRAINER_NOT_FOUND", "message": "Trainer tidak ditemukan"},
            )

        summary = _prepare_trainer_deactivation(cursor, trainer_id, future_bookings, reassign_to)

        cursor.execute(
            "UPDATE trainers SET is_active = 0, updated_at = %s WHERE id = %s",
            (datetime.now(), trainer_id),
        )
        conn.commit()

        return {
            "success": True,
            "message": _deactivation_message("Trainer berhasil dinonaktifkan", summary),
            "data": summary,
        }

    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error deleting trainer: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "DELETE_TRAINER_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()
