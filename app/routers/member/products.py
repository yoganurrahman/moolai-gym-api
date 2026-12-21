"""
Member Products Router - Browse & purchase products
"""
import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, status, Depends, Query

from app.db import get_db_connection
from app.middleware import verify_bearer_token, get_branch_id

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/products", tags=["Member - Products"])


# ============== Endpoints ==============

@router.get("/categories")
def get_categories(auth: dict = Depends(verify_bearer_token)):
    """Get all active product categories with product count"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT pc.id, pc.name, pc.description, pc.image, pc.sort_order,
                   COUNT(p.id) as product_count
            FROM product_categories pc
            LEFT JOIN products p ON pc.id = p.category_id AND p.is_active = 1
            WHERE pc.is_active = 1
            GROUP BY pc.id
            ORDER BY pc.sort_order ASC, pc.name ASC
            """
        )
        categories = cursor.fetchall()

        return {
            "success": True,
            "data": categories,
        }

    except Exception as e:
        logger.error(f"Error getting categories: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_CATEGORIES_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("")
def get_products(
    category_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None),
    include_images: bool = Query(False),
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=100),
    auth: dict = Depends(verify_bearer_token),
    branch_id: Optional[int] = Depends(get_branch_id),
):
    """Get active products. When branch_id is provided, includes per-branch stock info."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        where_clauses = ["p.is_active = 1"]
        params = []

        if category_id:
            where_clauses.append("p.category_id = %s")
            params.append(category_id)

        if search:
            where_clauses.append("(p.name LIKE %s OR p.description LIKE %s)")
            params.extend([f"%{search}%", f"%{search}%"])

        where_sql = " WHERE " + " AND ".join(where_clauses)

        # Build branch JOIN clause
        branch_join = ""
        branch_select = ""
        if branch_id:
            branch_join = " LEFT JOIN branch_product_stock bps ON p.id = bps.product_id AND bps.branch_id = %s"
            branch_select = ", bps.stock AS branch_stock"

        # Count total
        count_params = ([branch_id] + params) if branch_id else list(params)
        cursor.execute(
            f"SELECT COUNT(*) as total FROM products p{branch_join}{where_sql}",
            count_params,
        )
        total = cursor.fetchone()["total"]

        # Get data
        offset = (page - 1) * limit
        data_params = ([branch_id] + params + [limit, offset]) if branch_id else (params + [limit, offset])
        cursor.execute(
            f"""
            SELECT p.id, p.name, p.description, p.price,
                   COALESCE(
                       (SELECT file_path FROM images
                        WHERE category = 'product' AND reference_id = p.id AND is_active = 1
                        ORDER BY sort_order ASC, id ASC LIMIT 1),
                       p.image
                   ) as image,
                   p.is_rental, p.rental_duration,
                   pc.name as category_name{branch_select}
            FROM products p
            LEFT JOIN product_categories pc ON p.category_id = pc.id
            {branch_join}
            {where_sql}
            ORDER BY pc.sort_order ASC, p.name ASC
            LIMIT %s OFFSET %s
            """,
            data_params,
        )
        products = cursor.fetchall()

        # Get product IDs for images query
        product_ids = [p["id"] for p in products]

        # Load images from images table if requested
        product_images = {}
        if include_images and product_ids:
            placeholders = ",".join(["%s"] * len(product_ids))
            cursor.execute(
                f"""
                SELECT reference_id, file_path, title, sort_order
                FROM images
                WHERE category = 'product'
                  AND reference_id IN ({placeholders})
                  AND is_active = 1
                ORDER BY sort_order ASC, id ASC
                """,
                product_ids,
            )
            for img in cursor.fetchall():
                ref_id = img["reference_id"]
                if ref_id not in product_images:
                    product_images[ref_id] = []
                product_images[ref_id].append({
                    "file_path": img["file_path"],
                    "title": img["title"],
                })

        for p in products:
            p["price"] = float(p["price"]) if p.get("price") else 0
            p["is_rental"] = bool(p.get("is_rental"))
            if branch_id:
                b_stock = p.pop("branch_stock", None)
                p["branch_stock"] = b_stock if b_stock is not None else 0
            else:
                p["branch_stock"] = 0

            # Add images from images table
            if include_images:
                p["images"] = product_images.get(p["id"], [])

        return {
            "success": True,
            "data": products,
            "pagination": {
                "page": page,
                "limit": limit,
                "total": total,
                "total_pages": (total + limit - 1) // limit,
            },
        }

    except Exception as e:
        logger.error(f"Error getting products: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_PRODUCTS_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.get("/{product_id}")
def get_product_detail(
    product_id: int,
    auth: dict = Depends(verify_bearer_token),
    branch_id: Optional[int] = Depends(get_branch_id),
):
    """Get single product detail with all images"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Build branch JOIN clause
        branch_join = ""
        branch_select = ""
        params = [product_id]
        if branch_id:
            branch_join = " LEFT JOIN branch_product_stock bps ON p.id = bps.product_id AND bps.branch_id = %s"
            branch_select = ", bps.stock AS branch_stock"
            params = [branch_id, product_id]

        cursor.execute(
            f"""
            SELECT p.id, p.name, p.description, p.price, p.sku,
                   COALESCE(
                       (SELECT file_path FROM images
                        WHERE category = 'product' AND reference_id = p.id AND is_active = 1
                        ORDER BY sort_order ASC, id ASC LIMIT 1),
                       p.image
                   ) as image,
                   p.is_rental, p.rental_duration,
                   pc.id as category_id, pc.name as category_name{branch_select}
            FROM products p
            LEFT JOIN product_categories pc ON p.category_id = pc.id
            {branch_join}
            WHERE p.id = %s AND p.is_active = 1
            """,
            params,
        )
        product = cursor.fetchone()

        if not product:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "PRODUCT_NOT_FOUND", "message": "Produk tidak ditemukan"},
            )

        product["price"] = float(product["price"]) if product.get("price") else 0
        product["is_rental"] = bool(product.get("is_rental"))
        if branch_id:
            b_stock = product.pop("branch_stock", None)
            product["branch_stock"] = b_stock if b_stock is not None else 0
        else:
            product["branch_stock"] = 0

        # Get all images
        cursor.execute(
            """
            SELECT id, file_path, title, sort_order
            FROM images
            WHERE category = 'product' AND reference_id = %s AND is_active = 1
            ORDER BY sort_order ASC, id ASC
            """,
            (product_id,),
        )
        images = cursor.fetchall()

        return {
            "success": True,
            "data": {
                "product": product,
                "images": images,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting product detail: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "GET_PRODUCT_DETAIL_FAILED", "message": str(e)},
        )
    finally:
        cursor.close()
        conn.close()


@router.post("/purchase", deprecated=True)
def purchase_products(auth: dict = Depends(verify_bearer_token)):
    """Legacy endpoint (dihapus): dulu langsung membuat transaksi `paid` dan
    memotong stok tanpa verifikasi pembayaran maupun penguncian stok.

    Pembelian produk sekarang WAJIB lewat checkout Shop
    (POST /api/member/transactions/checkout) — stok dipotong saat pembayaran disetujui.
    """
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail={
            "error_code": "ENDPOINT_DEPRECATED",
            "message": "Pembelian produk harus melalui checkout Shop (POST /api/member/transactions/checkout)",
            "redirect": "/api/member/transactions/checkout",
        },
    )
