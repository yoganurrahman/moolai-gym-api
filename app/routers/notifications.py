"""Kotak masuk notifikasi in-app — sama untuk semua role (member, trainer, CMS)."""
import json
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.db import get_db_connection
from app.middleware import verify_bearer_token

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


def _unread_count(cursor, user_id: int) -> int:
    cursor.execute(
        "SELECT COUNT(*) AS cnt FROM notifications WHERE user_id = %s AND is_read = 0",
        (user_id,),
    )
    return int(cursor.fetchone()["cnt"])


@router.get("")
def list_notifications(
    page: int = Query(1, ge=1),
    limit: int = Query(30, ge=1, le=100),
    unread_only: bool = Query(False),
    auth: dict = Depends(verify_bearer_token),
):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        where = "user_id = %s" + (" AND is_read = 0" if unread_only else "")
        cursor.execute(f"SELECT COUNT(*) AS cnt FROM notifications WHERE {where}", (auth["user_id"],))
        total = int(cursor.fetchone()["cnt"])
        cursor.execute(
            f"""
            SELECT id, branch_id, type, title, message, data, is_read, read_at, created_at
            FROM notifications
            WHERE {where}
            ORDER BY created_at DESC, id DESC
            LIMIT %s OFFSET %s
            """,
            (auth["user_id"], limit, (page - 1) * limit),
        )
        items = cursor.fetchall()
        for n in items:
            try:
                n["data"] = json.loads(n["data"]) if n.get("data") else {}
            except (json.JSONDecodeError, TypeError):
                n["data"] = {}
            n["is_read"] = bool(n["is_read"])
        return {
            "success": True,
            "data": items,
            "unread_count": _unread_count(cursor, auth["user_id"]),
            "pagination": {"page": page, "limit": limit, "total": total},
        }
    finally:
        cursor.close()
        conn.close()


@router.get("/unread-count")
def unread_count(auth: dict = Depends(verify_bearer_token)):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        return {"success": True, "data": {"unread_count": _unread_count(cursor, auth["user_id"])}}
    finally:
        cursor.close()
        conn.close()


@router.post("/read-all")
def read_all(auth: dict = Depends(verify_bearer_token)):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "UPDATE notifications SET is_read = 1, read_at = %s WHERE user_id = %s AND is_read = 0",
            (datetime.now(), auth["user_id"]),
        )
        conn.commit()
        return {"success": True, "data": {"unread_count": 0}}
    finally:
        cursor.close()
        conn.close()


@router.post("/{notification_id}/read")
def read_one(notification_id: int, auth: dict = Depends(verify_bearer_token)):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "UPDATE notifications SET is_read = 1, read_at = COALESCE(read_at, %s) WHERE id = %s AND user_id = %s",
            (datetime.now(), notification_id, auth["user_id"]),
        )
        if cursor.rowcount == 0:
            cursor.execute("SELECT id FROM notifications WHERE id = %s AND user_id = %s",
                           (notification_id, auth["user_id"]))
            if not cursor.fetchone():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={"error_code": "NOTIFICATION_NOT_FOUND", "message": "Notifikasi tidak ditemukan"},
                )
        conn.commit()
        return {"success": True, "data": {"unread_count": _unread_count(cursor, auth["user_id"])}}
    finally:
        cursor.close()
        conn.close()
