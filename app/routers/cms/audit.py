"""Audit log viewer (CMS, khusus superadmin). Hanya baca — log tidak bisa diubah/dihapus."""
import json
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.db import get_db_connection
from app.middleware import require_superadmin, verify_bearer_token

router = APIRouter(prefix="/audit-logs", tags=["CMS - Audit Logs"])


def _parse(row: dict) -> dict:
    for key in ("old_data", "new_data", "request_data"):
        try:
            row[key] = json.loads(row[key]) if row.get(key) else None
        except (json.JSONDecodeError, TypeError):
            pass
    return row


@router.get("")
def list_audit_logs(
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    source: Optional[str] = Query(None, description="request | auth"),
    status_filter: Optional[str] = Query(None, alias="status", description="success | failed"),
    table_name: Optional[str] = Query(None),
    record_id: Optional[int] = Query(None),
    user_id: Optional[int] = Query(None),
    branch_id: Optional[int] = Query(None),
    q: Optional[str] = Query(None, max_length=100),
    page: int = Query(1, ge=1),
    limit: int = Query(30, ge=1, le=100),
    auth: dict = Depends(verify_bearer_token),
    _: None = Depends(require_superadmin),
):
    where, params = [], []
    if date_from:
        where.append("a.created_at >= %s")
        params.append(datetime.combine(date_from, datetime.min.time()))
    if date_to:
        where.append("a.created_at < %s")
        params.append(datetime.combine(date_to + timedelta(days=1), datetime.min.time()))
    for col, val in (("a.source", source), ("a.status", status_filter), ("a.table_name", table_name),
                     ("a.record_id", record_id), ("a.user_id", user_id), ("a.branch_id", branch_id)):
        if val not in (None, ""):
            where.append(f"{col} = %s")
            params.append(val)
    if q:
        where.append("(a.summary LIKE %s OR a.user_name LIKE %s OR a.path LIKE %s)")
        like = f"%{q}%"
        params += [like, like, like]
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(f"SELECT COUNT(*) AS cnt FROM audit_logs a {where_sql}", params)
        total = int(cursor.fetchone()["cnt"])
        cursor.execute(
            f"""
            SELECT a.id, a.source, a.branch_id, b.name AS branch_name, a.table_name, a.record_id,
                   a.action, a.method, a.path, a.status, a.status_code, a.summary,
                   a.user_id, a.user_name, a.role_name, a.ip_address, a.created_at,
                   (a.old_data IS NOT NULL OR a.new_data IS NOT NULL) AS has_changes
            FROM audit_logs a
            LEFT JOIN branches b ON b.id = a.branch_id
            {where_sql}
            ORDER BY a.created_at DESC, a.id DESC
            LIMIT %s OFFSET %s
            """,
            params + [limit, (page - 1) * limit],
        )
        rows = cursor.fetchall()
        for r in rows:
            r["has_changes"] = bool(r["has_changes"])
        return {
            "success": True,
            "data": rows,
            "pagination": {
                "page": page, "limit": limit, "total": total,
                "total_pages": (total + limit - 1) // limit if total else 0,
            },
        }
    finally:
        cursor.close()
        conn.close()


@router.get("/{log_id}")
def get_audit_log(
    log_id: int,
    auth: dict = Depends(verify_bearer_token),
    _: None = Depends(require_superadmin),
):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT a.*, b.name AS branch_name FROM audit_logs a
            LEFT JOIN branches b ON b.id = a.branch_id
            WHERE a.id = %s
            """,
            (log_id,),
        )
        row = cursor.fetchone()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "AUDIT_LOG_NOT_FOUND", "message": "Log tidak ditemukan"},
            )
        return {"success": True, "data": _parse(row)}
    finally:
        cursor.close()
        conn.close()
