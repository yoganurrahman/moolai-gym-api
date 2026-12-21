"""
CMS Face Check-in Router - setting metode check-in per cabang, kamera CCTV,
scan wajah (kiosk / CCTV) dan pendaftaran wajah member oleh staff.

Akses:
- Baca setting check-in (untuk layar scan): checkin.view
- Ubah setting & kelola kamera            : superadmin saja
- Scan wajah & daftar wajah member        : checkin.create
Caller terbatas cabang hanya bisa mengakses cabangnya sendiri.
"""
import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field

from app.db import get_db_connection
from app.middleware import (
    _resolve_branch,
    check_permission,
    get_branch_scope,
    require_branch_id,
    require_superadmin,
    verify_bearer_token,
)
from app.services import face_checkin_service as fcs
from app.utils.access import is_superadmin
from app.utils.branch_scope import get_allowed_branches

logger = logging.getLogger(__name__)

router = APIRouter(tags=["CMS - Face Check-in"])

CAMERA_ZONES = ("entrance", "exit", "studio")


# ============== Request Models ==============

class CheckinSettingsUpdate(BaseModel):
    qr_enabled: Optional[bool] = None
    face_kiosk_enabled: Optional[bool] = None
    cctv_enabled: Optional[bool] = None


class CameraCreate(BaseModel):
    branch_id: int
    name: str = Field(..., min_length=1, max_length=100)
    ip_address: str = Field(..., min_length=1, max_length=100)
    port: int = Field(554, ge=1, le=65535)
    username: Optional[str] = Field(None, max_length=100)
    password: Optional[str] = Field(None, max_length=255)
    stream_path: str = Field("stream2", min_length=1, max_length=50)
    zone: str = "entrance"
    room: Optional[str] = Field(None, max_length=50)
    is_active: bool = True


class CameraUpdate(BaseModel):
    branch_id: Optional[int] = None
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    ip_address: Optional[str] = Field(None, min_length=1, max_length=100)
    port: Optional[int] = Field(None, ge=1, le=65535)
    username: Optional[str] = Field(None, max_length=100)
    password: Optional[str] = Field(None, max_length=255)
    stream_path: Optional[str] = Field(None, min_length=1, max_length=50)
    zone: Optional[str] = None
    room: Optional[str] = Field(None, max_length=50)
    is_active: Optional[bool] = None


# ============== Helper ==============

def _error(code: int, error_code: str, message: str) -> HTTPException:
    return HTTPException(status_code=code, detail={"error_code": error_code, "message": message})


def _resolve_query_branch(branch_id: Optional[int], x_branch_id: Optional[int], scope: Optional[dict],
                          required: bool) -> Optional[int]:
    """?branch_id= diutamakan, fallback X-Branch-Id; aturan scope sama dengan dependency cabang."""
    bid = branch_id or x_branch_id
    resolved = _resolve_branch(bid, scope)
    if resolved is None and required:
        raise _error(status.HTTP_400_BAD_REQUEST, "BRANCH_REQUIRED",
                     "branch_id diperlukan. Pilih cabang terlebih dahulu.")
    return resolved


def _validate_branch(cursor, branch_id: int) -> None:
    cursor.execute("SELECT id FROM branches WHERE id = %s", (branch_id,))
    if not cursor.fetchone():
        raise _error(status.HTTP_400_BAD_REQUEST, "INVALID_BRANCH", "Cabang tidak ditemukan")


def _validate_zone(zone: Optional[str]) -> None:
    if zone is not None and zone not in CAMERA_ZONES:
        raise _error(status.HTTP_400_BAD_REQUEST, "INVALID_ZONE",
                     "Zona kamera harus entrance, exit, atau studio")


def _settings_payload(cursor, branch_id: int, superadmin: bool) -> dict:
    data = {"branch_id": branch_id, **fcs.get_branch_checkin_settings(cursor, branch_id)}
    sql = "SELECT * FROM branch_cameras WHERE branch_id = %s"
    if not superadmin:
        sql += " AND is_active = 1"
    cursor.execute(sql + " ORDER BY id", (branch_id,))
    data["cameras"] = [
        {k: v for k, v in fcs.format_camera(c, include_rtsp=True).items()
         if k in ("id", "name", "zone", "room", "is_active", "stream_path", "ip_address", "port", "rtsp_url")}
        for c in cursor.fetchall()
    ]
    return data


def _get_camera(cursor, camera_id: int) -> dict:
    cursor.execute("SELECT * FROM branch_cameras WHERE id = %s", (camera_id,))
    camera = cursor.fetchone()
    if not camera:
        raise _error(status.HTTP_404_NOT_FOUND, "CAMERA_NOT_FOUND", "Kamera tidak ditemukan")
    return camera


def _ensure_member_target(cursor, auth: dict, user_id: int) -> dict:
    """Target harus member; caller terbatas hanya untuk member cabangnya
    (member tanpa cabang default boleh didaftarkan di cabang mana pun)."""
    cursor.execute(
        """
        SELECT u.id, u.name, u.default_branch_id, r.name AS role_name
        FROM users u LEFT JOIN roles r ON r.id = u.role_id
        WHERE u.id = %s
        """,
        (user_id,),
    )
    target = cursor.fetchone()
    if not target:
        raise _error(status.HTTP_404_NOT_FOUND, "USER_NOT_FOUND", "User tidak ditemukan")
    if (target["role_name"] or "member").lower() != "member":
        raise _error(status.HTTP_400_BAD_REQUEST, "NOT_A_MEMBER", "Wajah hanya bisa didaftarkan untuk member")
    allowed = get_allowed_branches(cursor, auth)
    if allowed is not None and target["default_branch_id"] is not None \
            and target["default_branch_id"] not in allowed:
        raise _error(status.HTTP_403_FORBIDDEN, "BRANCH_FORBIDDEN", "Anda tidak memiliki akses ke cabang ini")
    return target


def _internal_error(code: str, e: Exception) -> HTTPException:
    return _error(status.HTTP_500_INTERNAL_SERVER_ERROR, code, str(e))


# ============== Setting check-in cabang ==============

@router.get("/checkin-settings")
def get_checkin_settings(
    branch_id: Optional[int] = Query(None),
    x_branch_id: Optional[int] = Header(None, alias="X-Branch-Id"),
    auth: dict = Depends(verify_bearer_token),
    scope: Optional[dict] = Depends(get_branch_scope),
):
    """Metode check-in aktif + kamera cabang (rtsp_url untuk memutar stream di aplikasi)."""
    check_permission(auth, "checkin.view")
    bid = _resolve_query_branch(branch_id, x_branch_id, scope, required=True)
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        return {"success": True, "data": _settings_payload(cursor, bid, is_superadmin(auth))}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting checkin settings: {e}", exc_info=True)
        raise _internal_error("GET_CHECKIN_SETTINGS_FAILED", e)
    finally:
        cursor.close()
        conn.close()


@router.put("/checkin-settings/{branch_id}")
def update_checkin_settings(
    branch_id: int,
    request: CheckinSettingsUpdate,
    auth: dict = Depends(verify_bearer_token),
    _: None = Depends(require_superadmin),
):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        _validate_branch(cursor, branch_id)
        current = fcs.get_branch_checkin_settings(cursor, branch_id)
        updates = request.model_dump(exclude_none=True)
        current.update(updates)
        cursor.execute(
            """
            INSERT INTO branch_checkin_settings (branch_id, qr_enabled, face_kiosk_enabled, cctv_enabled, updated_at)
            VALUES (%s, %s, %s, %s, NOW())
            ON DUPLICATE KEY UPDATE qr_enabled = VALUES(qr_enabled),
                face_kiosk_enabled = VALUES(face_kiosk_enabled),
                cctv_enabled = VALUES(cctv_enabled), updated_at = NOW()
            """,
            (branch_id, int(current["qr_enabled"]), int(current["face_kiosk_enabled"]),
             int(current["cctv_enabled"])),
        )
        conn.commit()
        return {"success": True, "message": "Pengaturan check-in berhasil disimpan",
                "data": _settings_payload(cursor, branch_id, True)}
    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error updating checkin settings: {e}", exc_info=True)
        raise _internal_error("UPDATE_CHECKIN_SETTINGS_FAILED", e)
    finally:
        cursor.close()
        conn.close()


# ============== Kamera (superadmin) ==============

@router.get("/cameras")
def list_cameras(
    branch_id: Optional[int] = Query(None),
    auth: dict = Depends(verify_bearer_token),
    _: None = Depends(require_superadmin),
):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        sql = """
            SELECT bc.*, b.name AS branch_name FROM branch_cameras bc
            LEFT JOIN branches b ON b.id = bc.branch_id
        """
        params = []
        if branch_id:
            sql += " WHERE bc.branch_id = %s"
            params.append(branch_id)
        cursor.execute(sql + " ORDER BY bc.branch_id, bc.id", params)
        data = []
        for c in cursor.fetchall():
            item = fcs.format_camera(c)
            item["branch_name"] = c.get("branch_name")
            data.append(item)
        return {"success": True, "data": data}
    except Exception as e:
        logger.error(f"Error listing cameras: {e}", exc_info=True)
        raise _internal_error("GET_CAMERAS_FAILED", e)
    finally:
        cursor.close()
        conn.close()


@router.post("/cameras")
def create_camera(
    request: CameraCreate,
    auth: dict = Depends(verify_bearer_token),
    _: None = Depends(require_superadmin),
):
    _validate_zone(request.zone)
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        _validate_branch(cursor, request.branch_id)
        cursor.execute(
            """
            INSERT INTO branch_cameras
            (branch_id, name, ip_address, port, username, password, stream_path, zone, room, is_active)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (request.branch_id, request.name.strip(), request.ip_address.strip(), request.port,
             request.username or None, request.password or None, request.stream_path.strip().lstrip("/"),
             request.zone, (request.room or "").strip() or None, int(request.is_active)),
        )
        camera_id = cursor.lastrowid
        conn.commit()
        return {"success": True, "message": "Kamera berhasil ditambahkan",
                "data": fcs.format_camera(_get_camera(cursor, camera_id))}
    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error creating camera: {e}", exc_info=True)
        raise _internal_error("CREATE_CAMERA_FAILED", e)
    finally:
        cursor.close()
        conn.close()


@router.put("/cameras/{camera_id}")
def update_camera(
    camera_id: int,
    request: CameraUpdate,
    auth: dict = Depends(verify_bearer_token),
    _: None = Depends(require_superadmin),
):
    """password kosong / tidak dikirim = password lama dipertahankan."""
    _validate_zone(request.zone)
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        _get_camera(cursor, camera_id)
        fields = request.model_dump(exclude_unset=True)
        if not fields.get("password"):
            fields.pop("password", None)
        if "branch_id" in fields:
            if fields["branch_id"] is None:
                fields.pop("branch_id")
            else:
                _validate_branch(cursor, fields["branch_id"])
        for key in ("name", "ip_address", "stream_path", "zone", "port", "is_active"):
            if key in fields and fields[key] is None:
                fields.pop(key)
        if "stream_path" in fields:
            fields["stream_path"] = fields["stream_path"].strip().lstrip("/")
        if "room" in fields:
            fields["room"] = (fields["room"] or "").strip() or None
        if "username" in fields:
            fields["username"] = fields["username"] or None
        if "is_active" in fields:
            fields["is_active"] = int(fields["is_active"])
        if fields:
            sets = ", ".join(f"`{k}` = %s" for k in fields)
            cursor.execute(f"UPDATE branch_cameras SET {sets}, updated_at = NOW() WHERE id = %s",
                           list(fields.values()) + [camera_id])
            conn.commit()
        return {"success": True, "message": "Kamera berhasil diperbarui",
                "data": fcs.format_camera(_get_camera(cursor, camera_id))}
    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error updating camera: {e}", exc_info=True)
        raise _internal_error("UPDATE_CAMERA_FAILED", e)
    finally:
        cursor.close()
        conn.close()


@router.delete("/cameras/{camera_id}")
def delete_camera(
    camera_id: int,
    auth: dict = Depends(verify_bearer_token),
    _: None = Depends(require_superadmin),
):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        _get_camera(cursor, camera_id)
        cursor.execute("DELETE FROM branch_cameras WHERE id = %s", (camera_id,))
        conn.commit()
        return {"success": True, "message": "Kamera berhasil dihapus"}
    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error deleting camera: {e}", exc_info=True)
        raise _internal_error("DELETE_CAMERA_FAILED", e)
    finally:
        cursor.close()
        conn.close()


# ============== Scan wajah ==============

@router.post("/checkins/face")
def scan_face_checkin(
    image: UploadFile = File(...),
    source: str = Form("kiosk"),
    camera_id: Optional[int] = Form(None),
    session_id: Optional[str] = Form(None),
    mirrored: Optional[bool] = Form(None),
    auth: dict = Depends(verify_bearer_token),
    branch_id: int = Depends(require_branch_id),
):
    """Scan satu frame wajah (kiosk dengan tantangan toleh kepala, atau frame CCTV)."""
    check_permission(auth, "checkin.create")
    data = image.file.read()
    conn = get_db_connection()
    try:
        result = fcs.scan_face(
            conn, image=data, source=(source or "kiosk").strip().lower(), branch_id=branch_id,
            actor_user_id=auth["user_id"], camera_id=camera_id, session_id=(session_id or None),
            mirrored=mirrored,
        )
        return {"success": True, "data": result}
    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error during face scan: {e}", exc_info=True)
        raise _internal_error("FACE_SCAN_FAILED", e)
    finally:
        conn.close()


# ============== Wajah member (oleh staff) ==============

@router.get("/users/{user_id}/face")
def get_member_face(user_id: int, auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "checkin.create")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        _ensure_member_target(cursor, auth, user_id)
        return {"success": True, "data": fcs.face_status(cursor, user_id)}
    finally:
        cursor.close()
        conn.close()


@router.post("/users/{user_id}/face")
def enroll_member_face(
    user_id: int,
    files: List[UploadFile] = File(...),
    consent: Optional[str] = Form(None),
    auth: dict = Depends(verify_bearer_token),
):
    """consent="true" = member memberi persetujuan di meja depan."""
    check_permission(auth, "checkin.create")
    images = [f.file.read() for f in files]
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        _ensure_member_target(cursor, auth, user_id)
        conn.commit()
        data = fcs.enroll_faces(conn, user_id, images, consent, auth["user_id"])
        return {"success": True, "message": "Wajah member berhasil didaftarkan", "data": data}
    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error enrolling member face: {e}", exc_info=True)
        raise _internal_error("ENROLL_FACE_FAILED", e)
    finally:
        cursor.close()
        conn.close()


@router.delete("/users/{user_id}/face")
def delete_member_face(user_id: int, auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "checkin.create")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        _ensure_member_target(cursor, auth, user_id)
        conn.commit()
        data = fcs.delete_faces(conn, user_id)
        return {"success": True, "message": "Data wajah member berhasil dihapus", "data": data}
    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error deleting member face: {e}", exc_info=True)
        raise _internal_error("DELETE_FACE_FAILED", e)
    finally:
        cursor.close()
        conn.close()

