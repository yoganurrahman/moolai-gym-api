"""
Member Transactions Router - Member's transaction history + self-checkout
"""
import json
import logging
import uuid
from datetime import datetime, timedelta
from typing import Optional, List

import os

from fastapi import APIRouter, HTTPException, status, Depends, Query, File, Form, UploadFile, Response
from pydantic import BaseModel, Field

from app.db import get_db_connection
from app.services import transaction_gateway as tg
from app.services.finance import ensure_payment_option
from app.services.notify import fmt_rp, fmt_when, notify, notify_staff
from app.services.invoice_pdf import invoice_filename, load_invoice_data, render_invoice_pdf
from app.tasks.nightly_jobs import PENDING_TRANSACTION_TTL_HOURS
from app.utils.image_convert import WEBP_EXT, ImageConvertError, convert_to_webp, validate_upload_type
from app.middleware import verify_bearer_token, require_branch_id
# Mesin harga bersama (single source of truth) — sama persis dengan checkout CMS
from app.routers.cms.transactions import (
    price_cart,
    raise_if_discount_rejected,
    quote_response,
    insert_transaction,
    checkout_response_data,
    set_read_committed,
    count_pending_reservations,
    FAILURE_CANCELLED,
    ITEM_IMAGE_SQL,
    _complete_payment,
    _lock_pending_transaction,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/transactions", tags=["Member - Transactions"])


# ============== Request Models ==============

class MemberCheckoutItem(BaseModel):
    item_type: str = Field(..., pattern=r"^(membership|class_pass|product|pt_package)$")
    item_id: int
    quantity: int = Field(1, ge=1, le=100)
    trainer_id: Optional[int] = None  # Required for pt_package


class MemberCheckoutRequest(BaseModel):
    items: List[MemberCheckoutItem]
    payment_method: str = Field(..., pattern=r"^[a-z0-9_]{2,30}$")  # kode payment_options
    auto_renew: bool = False
    promo_ids: Optional[List[int]] = None
    voucher_codes: Optional[List[str]] = None
    use_points: bool = False


class MemberQuoteRequest(BaseModel):
    items: List[MemberCheckoutItem]
    payment_method: Optional[str] = None
    promo_ids: Optional[List[int]] = None
    voucher_codes: Optional[List[str]] = None
    use_points: bool = False


class MemberCancelRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=200)


# ============== Endpoints ==============

@router.post("/quote")
def member_quote(
    request: MemberQuoteRequest,
    auth: dict = Depends(verify_bearer_token),
    branch_id: int = Depends(require_branch_id),
):
    """Dry-run checkout: total persis sama dengan /checkout (dipakai sheet
    checkout Shop untuk menampilkan total). Tidak menyimpan apa pun.
    Promo/voucher yang tidak berlaku dikembalikan di `rejected` beserta alasannya."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        pricing = price_cart(
            cursor, request.items, branch_id, auth["user_id"],
            promo_ids=request.promo_ids, voucher_codes=request.voucher_codes, use_points=request.use_points,
        )
        return {"success": True, "data": quote_response(pricing)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error during member quote: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "QUOTE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/checkout")
def member_checkout(
    request: MemberCheckoutRequest,
    auth: dict = Depends(verify_bearer_token),
    branch_id: int = Depends(require_branch_id),
):
    """
    Member self-checkout. Creates a pending transaction for the authenticated member.
    Supports membership, class_pass, pt_package and product items.
    """
    if not request.items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error_code": "EMPTY_CART", "message": "Keranjang kosong"},
        )

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        set_read_committed(cursor)
        buyer_user_id = auth["user_id"]
        # Urutan kunci sama dengan approve: member → stok → promo/voucher
        cursor.execute("SELECT id FROM users WHERE id = %s FOR UPDATE", (buyer_user_id,))

        # Get branch code
        cursor.execute("SELECT code FROM branches WHERE id = %s", (branch_id,))
        branch_row = cursor.fetchone()
        if not branch_row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "BRANCH_NOT_FOUND", "message": "Branch tidak ditemukan"},
            )

        pricing = price_cart(
            cursor, request.items, branch_id, buyer_user_id,
            promo_ids=request.promo_ids, voucher_codes=request.voucher_codes, lock=True,
            use_points=request.use_points,
        )
        raise_if_discount_rejected(pricing)
        # Tagihan Rp0 tidak memakai metode bayar; selain itu harus aktif untuk member
        if float(pricing["grand_total"] or 0) > 0:
            ensure_payment_option(cursor, request.payment_method, "member")

        transaction_id, transaction_code = insert_transaction(
            cursor,
            pricing,
            branch_id=branch_id,
            branch_code=branch_row["code"],
            buyer_user_id=buyer_user_id,
            staff_id=None,  # no staff for self-checkout
            payment_method=request.payment_method,
            # Checkout member dikenali dari staff_id NULL; notes hanya untuk catatan manusia
            notes=None,
            auto_renew=request.auto_renew,
        )
        # Tagihan Rp0 (voucher / promo gratis 100%): langsung lunas & item aktif,
        # tanpa bukti bayar / approval (jalur yang sama dengan approve-payment)
        if float(pricing["grand_total"] or 0) <= 0:
            transaction = _lock_pending_transaction(cursor, transaction_id)
            _complete_payment(cursor, transaction, None)
            notify(
                cursor, buyer_user_id, ntype="success", branch_id=branch_id,
                title="Pembelian berhasil",
                message=f"Transaksi {transaction_code} gratis (Rp0) dan paket kamu sudah aktif.",
                data={"target": "transaction", "transaction_id": transaction_id},
            )
            conn.commit()
            data = checkout_response_data(pricing, transaction_id, transaction_code)
            data.update({"payment_status": "paid", "paid_amount": 0})
            return {"success": True, "message": "Transaksi gratis, paket sudah aktif", "data": data}

        # Item activation (stock deduct, membership, class pass, PT) happens on CMS approval

        deadline = datetime.now() + timedelta(hours=PENDING_TRANSACTION_TTL_HOURS)
        notify(
            cursor, buyer_user_id, ntype="billing", branch_id=branch_id,
            title="Selesaikan pembayaran",
            message=(f"Transaksi {transaction_code} sebesar {fmt_rp(pricing['grand_total'])} menunggu "
                     f"pembayaran. Bayar dan kirim bukti sebelum {fmt_when(deadline)}."),
            data={"target": "transaction", "transaction_id": transaction_id},
        )

        conn.commit()

        return {
            "success": True,
            "message": "Checkout berhasil, silakan lakukan pembayaran",
            "data": checkout_response_data(pricing, transaction_id, transaction_code),
        }

    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error during member checkout: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "CHECKOUT_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/{transaction_id}/cancel")
def cancel_my_transaction(
    transaction_id: int,
    request: MemberCancelRequest = MemberCancelRequest(),
    auth: dict = Depends(verify_bearer_token),
):
    """Member membatalkan transaksi PENDING miliknya sendiri.
    payment_status='failed', failure_type='cancelled' (nilai yang sama dengan
    kontrak status di migration 20261219_a_transactions.sql). Tidak ada stok /
    paket yang perlu dikembalikan (baru diproses saat approve) dan reservasi
    promo/voucher otomatis lepas karena transaksi tidak lagi pending."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT id, payment_status FROM transactions WHERE id = %s AND user_id = %s FOR UPDATE",
            (transaction_id, auth["user_id"]),
        )
        trx = cursor.fetchone()
        if not trx:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "TRANSACTION_NOT_FOUND", "message": "Transaksi tidak ditemukan"},
            )
        if trx["payment_status"] != "pending":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"error_code": "TRANSACTION_NOT_PENDING", "message": "Transaksi sudah diproses dan tidak bisa dibatalkan"},
            )

        reason = (request.reason or "").strip()
        reason_text = f"Dibatalkan oleh member{': ' + reason if reason else ''}"[:255]
        now = datetime.now()
        cursor.execute(
            """
            UPDATE transactions
            SET payment_status = 'failed', failure_type = %s, failure_reason = %s, failed_at = %s,
                failed_by = %s, updated_at = %s
            WHERE id = %s AND user_id = %s AND payment_status = 'pending'
            """,
            (FAILURE_CANCELLED, reason_text, now, auth["user_id"], now, transaction_id, auth["user_id"]),
        )
        if cursor.rowcount != 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"error_code": "TRANSACTION_NOT_PENDING", "message": "Transaksi sudah diproses dan tidak bisa dibatalkan"},
            )
        # Sesi bayar online yang masih terbuka ikut dihentikan
        stale = tg.void_pending(cursor, transaction_id)
        conn.commit()
        tg.expire_after_commit(stale)
        return {"success": True, "message": "Transaksi berhasil dibatalkan"}
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error cancelling transaction: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "CANCEL_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/submit-payment")
def submit_payment(
    transaction_id: int = Form(...),
    file: Optional[UploadFile] = File(None),
    payment_method: Optional[str] = Form(None),
    auth: dict = Depends(verify_bearer_token),
):
    """
    Submit payment for pending transaction ("Saya sudah bayar").
    - Semua metode boleh melampirkan bukti (JPG/PNG/WebP, maks 5MB).
    - Tunai: bukti wajib (aturan lama).
    - Selalu mengisi payment_submitted_at → admin tahu member sudah submit dan
      transaksi tidak ikut kedaluwarsa otomatis 24 jam.
    """
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Get pending transaction owned by this user
        cursor.execute(
            "SELECT * FROM transactions WHERE id = %s AND user_id = %s AND payment_status = 'pending' FOR UPDATE",
            (transaction_id, auth["user_id"]),
        )
        transaction = cursor.fetchone()

        if not transaction:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "TRANSACTION_NOT_FOUND", "message": "Transaksi tidak ditemukan atau sudah diproses"},
            )

        # Member boleh ganti cara bayar manual di langkah ini (mis. Transfer → Tunai).
        # Metode online (Midtrans) dibayar lewat halaman Midtrans, bukan di sini.
        if payment_method and payment_method != transaction["payment_method"]:
            from app.services import midtrans as mt
            if payment_method == mt.PAYMENT_OPTION_CODE and mt.is_ready(mt.read_settings(cursor)):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"error_code": "USE_ONLINE_PAYMENT", "message": "Metode ini dibayar lewat halaman Midtrans"},
                )
            ensure_payment_option(cursor, payment_method, "member")
            cursor.execute(
                "UPDATE transactions SET payment_method = %s WHERE id = %s", (payment_method, transaction_id)
            )
            transaction["payment_method"] = payment_method

        # Beralih ke bayar manual: sesi Midtrans yang masih terbuka dihentikan
        # (QR / VA lama tidak bisa dibayar lagi → tidak ada pembayaran ganda)
        stale_sessions = tg.void_pending(cursor, transaction_id)

        # Tunai: bayar langsung di kasir cabang (kasir yang mengonfirmasi), tanpa
        # bukti. Tidak ditandai "sudah bayar" → tetap kedaluwarsa 24 jam bila
        # member tidak datang.
        if transaction["payment_method"] == "cash" and file is None:
            conn.commit()
            tg.expire_after_commit(stale_sessions)
            return {
                "success": True,
                "message": f"Bayar tunai di kasir cabang dengan menunjukkan kode {transaction['transaction_code']}",
                "data": {"transaction_id": transaction_id, "payment_method": "cash"},
            }

        payment_proof_path = None

        if file:
            # Validate file type (semua dikonversi ke WebP)
            try:
                validate_upload_type(file.content_type, file.filename)
            except ImageConvertError as e:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"error_code": e.error_code, "message": e.message},
                )

            file_content = file.file.read()

            # Validate file size (5MB max)
            if len(file_content) > 5 * 1024 * 1024:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"error_code": "FILE_TOO_LARGE", "message": "Ukuran file maksimal 5MB"},
                )

            # Save file
            upload_dir = os.environ.get("UPLOAD_DIR", "uploads/images")
            proof_dir = os.path.join(upload_dir, "payment_proof")
            os.makedirs(proof_dir, exist_ok=True)

            # Konversi ke WebP agar ringan
            try:
                webp_content, _, _ = convert_to_webp(file_content)
            except ImageConvertError as e:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"error_code": e.error_code, "message": e.message},
                )

            unique_name = f"{uuid.uuid4().hex}{WEBP_EXT}"
            file_path = os.path.join(proof_dir, unique_name)

            with open(file_path, "wb") as f:
                f.write(webp_content)

            payment_proof_path = f"uploads/images/payment_proof/{unique_name}"

        now = datetime.now()
        cursor.execute(
            """
            UPDATE transactions
            SET payment_proof = IFNULL(%s, payment_proof), payment_submitted_at = %s, updated_at = %s
            WHERE id = %s AND payment_status = 'pending'
            """,
            (payment_proof_path, now, now, transaction_id),
        )

        # Kasir/admin cabang itu: ada pembayaran yang perlu diverifikasi
        cursor.execute("SELECT name FROM users WHERE id = %s", (auth["user_id"],))
        member_row = cursor.fetchone() or {}
        notify_staff(
            cursor, branch_id=transaction["branch_id"], permission="transaction.approve",
            ntype="billing",
            title="Pembayaran perlu diverifikasi",
            message=(f"{member_row.get('name') or 'Member'} mengirim pembayaran "
                     f"{transaction['transaction_code']} ({fmt_rp(transaction['grand_total'])}). "
                     "Cek bukti lalu setujui atau tolak."),
            data={"target": "transaction", "transaction_id": transaction_id},
        )

        conn.commit()
        tg.expire_after_commit(stale_sessions)

        return {
            "success": True,
            "message": "Pembayaran berhasil disubmit, menunggu verifikasi admin",
            "data": {
                "transaction_id": transaction_id,
                "payment_proof": payment_proof_path or transaction.get("payment_proof"),
                "payment_submitted_at": now.isoformat(),
            },
        }

    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error submitting payment: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "SUBMIT_PAYMENT_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/active-promos")
def get_active_promos_for_member(
    auth: dict = Depends(verify_bearer_token),
):
    """Get active promos available for member checkout"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT id, name, description, promo_type, discount_value, min_purchase, max_discount,
                   applicable_to, applicable_items, start_date, end_date, usage_limit, usage_count, per_user_limit,
                   new_member_only, is_stackable
            FROM promos
            WHERE is_active = 1 AND start_date <= NOW() AND end_date >= NOW()
            AND (usage_limit IS NULL OR usage_count < usage_limit)
            AND (member_only = 1 OR new_member_only = 0)
            ORDER BY created_at DESC
            """
        )
        promos = cursor.fetchall()

        # Convert decimals and parse applicable_items
        for p in promos:
            for key in ["discount_value", "min_purchase", "max_discount"]:
                if p.get(key) is not None:
                    p[key] = float(p[key])
            p["is_stackable"] = bool(p.get("is_stackable", 1))
            p["new_member_only"] = bool(p.get("new_member_only"))
            if p.get("applicable_items"):
                try:
                    p["applicable_items"] = json.loads(p["applicable_items"]) if isinstance(p["applicable_items"], str) else p["applicable_items"]
                except (json.JSONDecodeError, TypeError):
                    p["applicable_items"] = None

        return {"success": True, "data": promos}

    except Exception as e:
        logger.error(f"Error loading active promos: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "LOAD_PROMOS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/active-vouchers")
def get_active_vouchers_for_member(
    auth: dict = Depends(verify_bearer_token),
):
    """Get active vouchers available for member checkout"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT id, code, voucher_type, discount_value, min_purchase, max_discount,
                   applicable_to, applicable_items, start_date, end_date, usage_limit, usage_count, is_single_use,
                   is_stackable
            FROM vouchers
            WHERE is_active = 1 AND start_date <= NOW() AND end_date >= NOW()
            AND (usage_limit IS NULL OR usage_count < usage_limit)
            ORDER BY created_at DESC
            """
        )
        vouchers = cursor.fetchall()

        for v in vouchers:
            for key in ["discount_value", "min_purchase", "max_discount"]:
                if v.get(key) is not None:
                    v[key] = float(v[key])
            if v.get("applicable_items"):
                try:
                    v["applicable_items"] = json.loads(v["applicable_items"]) if isinstance(v["applicable_items"], str) else v["applicable_items"]
                except (json.JSONDecodeError, TypeError):
                    v["applicable_items"] = None

        return {"success": True, "data": vouchers}

    except Exception as e:
        logger.error(f"Error loading active vouchers: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "LOAD_VOUCHERS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/validate-voucher")
def validate_voucher_for_member(
    request: dict,
    auth: dict = Depends(verify_bearer_token),
):
    """Validate a voucher code for member checkout"""
    code = (request.get("code") or "").strip().upper()
    subtotal = float(request.get("subtotal", 0))

    if not code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error_code": "CODE_REQUIRED", "message": "Kode voucher wajib diisi"},
        )

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT * FROM vouchers
            WHERE code = %s AND is_active = 1
            AND start_date <= NOW() AND end_date >= NOW()
            AND (usage_limit IS NULL OR usage_count < usage_limit)
            """,
            (code,),
        )
        voucher = cursor.fetchone()

        if not voucher:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "VOUCHER_NOT_FOUND", "message": "Voucher tidak ditemukan atau sudah tidak berlaku"},
            )

        # Check is_single_use
        if voucher.get("is_single_use"):
            cursor.execute(
                "SELECT COUNT(*) as cnt FROM discount_usages WHERE discount_type = 'voucher' AND discount_id = %s AND user_id = %s",
                (voucher["id"], auth["user_id"]),
            )
            used = cursor.fetchone()["cnt"] + count_pending_reservations(cursor, "voucher", voucher["code"], user_id=auth["user_id"])
            if used > 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"error_code": "ALREADY_USED", "message": "Voucher ini sudah pernah digunakan (atau dipakai di transaksi yang masih pending)"},
                )

        # Check min_purchase
        min_purchase = float(voucher.get("min_purchase") or 0)
        if min_purchase > 0 and subtotal < min_purchase:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error_code": "MIN_PURCHASE_NOT_MET",
                    "message": f"Minimum pembelian Rp {min_purchase:,.0f} untuk voucher ini",
                },
            )

        # Calculate discount
        discount_amount = 0
        if voucher["voucher_type"] == "percentage":
            discount_amount = subtotal * (float(voucher["discount_value"]) / 100)
            if voucher.get("max_discount"):
                discount_amount = min(discount_amount, float(voucher["max_discount"]))
        elif voucher["voucher_type"] == "fixed":
            discount_amount = min(float(voucher["discount_value"]), subtotal)

        # Convert decimals
        for key in ["discount_value", "min_purchase", "max_discount"]:
            if voucher.get(key) is not None:
                voucher[key] = float(voucher[key])

        voucher["discount_amount"] = discount_amount

        return {"success": True, "data": voucher}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error validating voucher: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "VALIDATE_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/history")
def get_my_transactions(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    auth: dict = Depends(verify_bearer_token),
):
    """Get my transaction history"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Count total
        cursor.execute(
            "SELECT COUNT(*) as total FROM transactions WHERE user_id = %s",
            (auth["user_id"],),
        )
        total = cursor.fetchone()["total"]

        # Get data
        offset = (page - 1) * limit
        cursor.execute(
            """
            SELECT t.id, t.transaction_code, t.subtotal, t.discount_amount,
                   t.promo_ids, t.promo_discount, t.voucher_codes, t.voucher_discount,
                   t.tax_amount, t.grand_total,
                   t.payment_method, t.payment_status, t.payment_proof, t.payment_submitted_at,
                   t.failure_type, t.failure_reason, t.failed_at,
                   t.paid_at, t.created_at,
                   b.name as branch_name, b.code as branch_code,
                   (SELECT ti.item_name FROM transaction_items ti
                    WHERE ti.transaction_id = t.id ORDER BY ti.id LIMIT 1) AS first_item_name,
                   (SELECT COUNT(*) FROM transaction_items ti
                    WHERE ti.transaction_id = t.id) AS item_count
            FROM transactions t
            LEFT JOIN branches b ON t.branch_id = b.id
            WHERE t.user_id = %s
            ORDER BY t.created_at DESC
            LIMIT %s OFFSET %s
            """,
            (auth["user_id"], limit, offset),
        )
        transactions = cursor.fetchall()

        for t in transactions:
            for key in ["subtotal", "discount_amount", "promo_discount", "voucher_discount", "tax_amount", "grand_total"]:
                t[key] = float(t[key]) if t.get(key) else 0
            t["payment_submitted"] = bool(t.get("payment_submitted_at") or t.get("payment_proof"))

        return {
            "success": True,
            "data": transactions,
            "pagination": {
                "page": page,
                "limit": limit,
                "total": total,
                "total_pages": (total + limit - 1) // limit,
            },
        }

    except Exception as e:
        logger.error(f"Error getting transactions: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_TRANSACTIONS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/{transaction_id}/invoice")
def download_invoice(transaction_id: int, auth: dict = Depends(verify_bearer_token)):
    """Invoice PDF transaksi milik member."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        trx = load_invoice_data(cursor, transaction_id)
    finally:
        cursor.close()
        conn.close()
    if not trx or trx["user_id"] != auth["user_id"]:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error_code": "TRANSACTION_NOT_FOUND", "message": "Transaksi tidak ditemukan"},
        )
    return Response(
        content=render_invoice_pdf(trx),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{invoice_filename(trx)}"'},
    )


@router.get("/{transaction_id}")
def get_transaction_detail(transaction_id: int, auth: dict = Depends(verify_bearer_token)):
    """Get transaction detail"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT t.*, b.name as branch_name, b.code as branch_code
            FROM transactions t
            LEFT JOIN branches b ON t.branch_id = b.id
            WHERE t.id = %s AND t.user_id = %s
            """,
            (transaction_id, auth["user_id"]),
        )
        transaction = cursor.fetchone()

        if not transaction:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "TRANSACTION_NOT_FOUND", "message": "Transaksi tidak ditemukan"},
            )

        # Format decimals
        for key in ["subtotal", "discount_amount", "promo_discount", "voucher_discount", "subtotal_after_discount", "tax_amount", "service_charge_amount", "grand_total", "paid_amount"]:
            if transaction.get(key):
                transaction[key] = float(transaction[key])

        # Get items
        cursor.execute(
            f"""
            SELECT ti.item_type, ti.item_id, ti.item_name, ti.item_description, ti.quantity,
                   ti.unit_price, ti.discount_type, ti.discount_value, ti.discount_amount, ti.subtotal,
                   ti.trx_discount_amount, ti.promo_discount_amount, ti.voucher_discount_amount,
                   ti.net_amount, ti.discount_breakdown,
                   JSON_UNQUOTE(JSON_EXTRACT(ti.metadata, '$.trainer_id')) AS trainer_id,
                   {ITEM_IMAGE_SQL}
            FROM transaction_items ti
            WHERE ti.transaction_id = %s
            """,
            (transaction_id,),
        )
        items = cursor.fetchall()

        for item in items:
            item["unit_price"] = float(item["unit_price"]) if item.get("unit_price") else 0
            item["discount_amount"] = float(item["discount_amount"]) if item.get("discount_amount") else 0
            item["subtotal"] = float(item["subtotal"]) if item.get("subtotal") else 0
            for key in ("trx_discount_amount", "promo_discount_amount", "voucher_discount_amount"):
                item[key] = float(item[key] or 0)
            item["net_amount"] = float(item["net_amount"]) if item.get("net_amount") is not None else item["subtotal"]
            try:
                item["discount_breakdown"] = json.loads(item["discount_breakdown"]) if item.get("discount_breakdown") else []
            except (json.JSONDecodeError, TypeError):
                item["discount_breakdown"] = []
            tid = item.get("trainer_id")
            item["trainer_id"] = int(tid) if tid not in (None, "", "null") else None

        transaction["items"] = items
        transaction["payment_submitted"] = bool(transaction.get("payment_submitted_at") or transaction.get("payment_proof"))
        try:
            transaction["discount_breakdown"] = json.loads(transaction["discount_breakdown"]) if transaction.get("discount_breakdown") else None
        except (json.JSONDecodeError, TypeError):
            transaction["discount_breakdown"] = None

        # Transaksi lama tanpa breakdown → tetap tampilkan NAMA promo (bukan "#id")
        if not transaction["discount_breakdown"] and transaction.get("promo_ids"):
            try:
                pids = [int(x) for x in json.loads(transaction["promo_ids"]) if x is not None]
            except (json.JSONDecodeError, TypeError, ValueError):
                pids = []
            if pids:
                ph = ",".join(["%s"] * len(pids))
                cursor.execute(f"SELECT id, name FROM promos WHERE id IN ({ph})", pids)
                names = {r["id"]: r["name"] for r in cursor.fetchall()}
                transaction["discount_breakdown"] = {
                    "promos": [{"id": pid, "name": names.get(pid) or "Promo", "amount": None} for pid in pids],
                    "vouchers": [],
                }

        return {
            "success": True,
            "data": transaction,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting transaction detail: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_TRANSACTION_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


# ============== Bayar online (Midtrans) ==============

def _gateway_run(fn):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    stale = []
    try:
        data, stale = fn(cursor)
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Midtrans error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "ONLINE_PAYMENT_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()
    tg.expire_after_commit(stale)
    return {"success": True, "data": data}


@router.post("/{transaction_id}/midtrans")
def start_online_payment(transaction_id: int, auth: dict = Depends(verify_bearer_token)):
    """Buka halaman bayar Midtrans (QRIS / VA / e-wallet / kartu) untuk transaksi pending."""
    return _gateway_run(lambda c: tg.start(c, transaction_id, auth["user_id"]))


@router.post("/{transaction_id}/midtrans/check")
def check_online_payment(transaction_id: int, auth: dict = Depends(verify_bearer_token)):
    """Cek status pembayaran online terbaru (dipanggil aplikasi setelah halaman Midtrans)."""
    def run(cursor):
        cursor.execute("SELECT user_id FROM transactions WHERE id = %s", (transaction_id,))
        t = cursor.fetchone()
        if not t or t["user_id"] != auth["user_id"]:
            raise HTTPException(status_code=404, detail={"error_code": "TRANSACTION_NOT_FOUND",
                                                          "message": "Transaksi tidak ditemukan"})
        return tg.check(cursor, transaction_id)
    return _gateway_run(run)
