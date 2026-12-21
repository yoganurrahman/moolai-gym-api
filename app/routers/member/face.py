"""
Member Face Router - member mendaftarkan / menghapus wajahnya sendiri untuk
check-in wajah (kiosk & CCTV). Wajib persetujuan (consent="true").
"""
import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from app.db import get_db_connection
from app.middleware import verify_bearer_token
from app.services import face_checkin_service as fcs

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/face", tags=["Member - Face"])


@router.get("")
def get_my_face(auth: dict = Depends(verify_bearer_token)):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        return {"success": True, "data": fcs.face_status(cursor, auth["user_id"])}
    finally:
        cursor.close()
        conn.close()


@router.post("")
def enroll_my_face(
    files: List[UploadFile] = File(...),
    consent: Optional[str] = Form(None),
    auth: dict = Depends(verify_bearer_token),
):
    """Ganti sampel wajah dengan 1–5 foto baru."""
    images = [f.file.read() for f in files]
    conn = get_db_connection()
    try:
        data = fcs.enroll_faces(conn, auth["user_id"], images, consent, auth["user_id"])
        return {"success": True, "message": "Wajah berhasil didaftarkan", "data": data}
    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error enrolling face: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "ENROLL_FACE_FAILED", "message": str(e)},
        )
    finally:
        conn.close()


@router.delete("")
def delete_my_face(auth: dict = Depends(verify_bearer_token)):
    conn = get_db_connection()
    try:
        data = fcs.delete_faces(conn, auth["user_id"])
        return {"success": True, "message": "Data wajah berhasil dihapus", "data": data}
    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error deleting face: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "DELETE_FACE_FAILED", "message": str(e)},
        )
    finally:
        conn.close()
