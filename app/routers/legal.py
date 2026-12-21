"""
Dokumen legal: Syarat & Ketentuan dan Disclaimer.

Publik (tanpa login — dipakai di layar registrasi):
  GET  /api/legal                 → daftar dokumen + versi
  GET  /api/legal/{doc}           → isi HTML + versi
  GET  /api/legal/{doc}/pdf       → PDF (A4)
CMS (settings.update):
  PUT  /api/cms/legal/{doc}       → simpan HTML (versi otomatis naik)
  POST /api/cms/legal/{doc}/preview → PDF dari HTML yang belum disimpan
"""
import logging

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from app.db import get_db_connection
from app.middleware import check_permission, verify_bearer_token
from app.services.legal_pdf import LEGAL_DOCS, load_legal, render_legal_pdf

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Legal"])


class LegalUpdateRequest(BaseModel):
    html: str = Field(..., max_length=200_000)


def _not_found():
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"error_code": "LEGAL_DOC_NOT_FOUND", "message": "Dokumen tidak ditemukan"},
    )


def _load(doc: str):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        data = load_legal(cursor, doc)
    finally:
        cursor.close()
        conn.close()
    if data is None:
        raise _not_found()
    return data


def _pdf_response(data: dict, html: str, inline: bool = True) -> Response:
    pdf = render_legal_pdf(data["title"], html, gym_name=data["gym_name"], updated=data["updated_label"])
    filename = f"{data['title'].replace(' & ', '-dan-').replace(' ', '-')}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'{"inline" if inline else "attachment"}; filename="{filename}"'},
    )


def current_versions(cursor) -> dict:
    """{'terms': versi, 'disclaimer': versi} — dipakai saat registrasi."""
    return {doc: load_legal(cursor, doc)["version"] for doc in LEGAL_DOCS}


@router.get("/api/legal")
def list_legal_documents():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        docs = [load_legal(cursor, doc) for doc in LEGAL_DOCS]
    finally:
        cursor.close()
        conn.close()
    return {
        "success": True,
        "data": [
            {k: d[k] for k in ("doc", "title", "version", "updated_at", "updated_label")} for d in docs
        ],
    }


@router.get("/api/legal/{doc}")
def get_legal_document(doc: str):
    data = _load(doc)
    return {"success": True, "data": {k: data[k] for k in
                                      ("doc", "title", "html", "version", "updated_at", "updated_label")}}


@router.get("/api/legal/{doc}/pdf")
def get_legal_pdf(doc: str, download: bool = False):
    data = _load(doc)
    return _pdf_response(data, data["html"], inline=not download)


@router.put("/api/cms/legal/{doc}")
def update_legal_document(doc: str, request: LegalUpdateRequest, auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "settings.update")
    if doc not in LEGAL_DOCS:
        raise _not_found()
    key, title = LEGAL_DOCS[doc]
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "INSERT INTO settings (`key`, `value`, `type`, `description`) VALUES (%s, %s, 'string', %s) "
            "ON DUPLICATE KEY UPDATE `value` = VALUES(`value`)",
            (key, request.html, f"{title} (HTML)"),
        )
        conn.commit()
        data = load_legal(cursor, doc)
    except Exception as e:
        conn.rollback()
        logger.error(f"Error updating legal doc {doc}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "UPDATE_LEGAL_FAILED", "message": "Gagal menyimpan dokumen"},
        )
    finally:
        cursor.close()
        conn.close()
    return {"success": True, "message": f"{title} disimpan",
            "data": {k: data[k] for k in ("doc", "title", "version", "updated_at", "updated_label")}}


@router.post("/api/cms/legal/{doc}/preview")
def preview_legal_document(doc: str, request: LegalUpdateRequest, auth: dict = Depends(verify_bearer_token)):
    check_permission(auth, "settings.view")
    data = _load(doc)
    return _pdf_response(data, request.html)
