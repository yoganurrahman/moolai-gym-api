"""
Penyesuaian Kuota - tambah / kurangi kuota PT & kelas member secara manual
(kompensasi kelas batal, koreksi salah input, bonus promo).

kind:
  pt         → member_pt_sessions.total_sessions (sisa = total - terpakai)
  class_pass → member_class_passes.total_classes (sisa = total - terpakai)
  membership → member_memberships.class_remaining (kuota kelas membership)

Urutan lock sama dengan booking (member → paket), jadi aman dijalankan
bersamaan dengan booking / pembatalan. Kuota tidak bisa dikurangi di bawah yang
sudah terpakai / dibooking. Setiap perubahan dicatat di quota_adjustments.
"""
import logging
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.db import get_db_connection
from app.middleware import check_permission, verify_bearer_token
from app.services.notify import notify
from app.services.pt_service import refresh_package_status

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/quota", tags=["CMS - Quota Adjustment"])

KINDS = {
    "pt": "sesi PT",
    "class_pass": "kelas (class pass)",
    "membership": "kelas (membership)",
}


class AdjustRequest(BaseModel):
    delta: int = Field(..., ge=-500, le=500)
    reason: str = Field(..., min_length=3, max_length=255)
    extend_days: int = Field(0, ge=0, le=365)


def _http(code: str, message: str, http_status: int = status.HTTP_400_BAD_REQUEST):
    return HTTPException(status_code=http_status, detail={"error_code": code, "message": message})


def _check_kind(kind: str) -> None:
    if kind not in KINDS:
        raise _http("INVALID_KIND", "Jenis kuota tidak dikenal", status.HTTP_404_NOT_FOUND)


def _owner(cursor, kind: str, entitlement_id: int) -> int:
    table = {"pt": "member_pt_sessions", "class_pass": "member_class_passes",
             "membership": "member_memberships"}[kind]
    cursor.execute(f"SELECT user_id FROM {table} WHERE id = %s", (entitlement_id,))
    row = cursor.fetchone()
    if not row:
        raise _http("NOT_FOUND", "Paket tidak ditemukan", status.HTTP_404_NOT_FOUND)
    return row["user_id"]


def _apply_pt(cursor, pkg_id: int, delta: int, extend_days: int) -> dict:
    cursor.execute(
        """
        SELECT mps.*, pp.name AS package_name FROM member_pt_sessions mps
        JOIN pt_packages pp ON pp.id = mps.pt_package_id
        WHERE mps.id = %s FOR UPDATE OF mps
        """,
        (pkg_id,),
    )
    p = cursor.fetchone()
    if p["status"] == "expired" and not extend_days:
        raise _http("PACKAGE_EXPIRED", "Paket sudah kedaluwarsa. Isi perpanjangan masa berlaku untuk mengaktifkan lagi")
    new_total = int(p["total_sessions"]) + delta
    used = int(p["used_sessions"] or 0)
    if new_total < used:
        raise _http(
            "BELOW_USED",
            f"Kuota tidak bisa dikurangi di bawah sesi yang sudah terpakai / dibooking ({used} sesi)",
        )
    new_expire = p["expire_date"] + timedelta(days=extend_days)
    if new_expire < date.today():
        raise _http("STILL_EXPIRED", "Masa berlaku setelah diperpanjang masih lewat hari ini")
    cursor.execute(
        """
        UPDATE member_pt_sessions
        SET total_sessions = %s, expire_date = %s,
            status = CASE WHEN status = 'expired' THEN 'active' ELSE status END
        WHERE id = %s
        """,
        (new_total, new_expire, pkg_id),
    )
    refresh_package_status(cursor, pkg_id)
    return {
        "name": p["package_name"], "remaining_before": int(p["total_sessions"]) - used,
        "remaining_after": new_total - used, "expire_before": p["expire_date"], "expire_after": new_expire,
    }


def _apply_class_pass(cursor, pass_id: int, delta: int, extend_days: int) -> dict:
    cursor.execute(
        """
        SELECT mcp.*, cp.name AS package_name FROM member_class_passes mcp
        LEFT JOIN class_packages cp ON cp.id = mcp.class_package_id
        WHERE mcp.id = %s FOR UPDATE OF mcp
        """,
        (pass_id,),
    )
    p = cursor.fetchone()
    if p["status"] == "expired" and not extend_days:
        raise _http("PACKAGE_EXPIRED", "Class pass sudah kedaluwarsa. Isi perpanjangan masa berlaku untuk mengaktifkan lagi")
    new_total = int(p["total_classes"]) + delta
    used = int(p["used_classes"] or 0)
    if new_total < used:
        raise _http(
            "BELOW_USED",
            f"Kuota tidak bisa dikurangi di bawah kelas yang sudah terpakai / dibooking ({used} kelas)",
        )
    new_expire = p["expire_date"] + timedelta(days=extend_days) if p["expire_date"] else None
    if new_expire and new_expire < date.today():
        raise _http("STILL_EXPIRED", "Masa berlaku setelah diperpanjang masih lewat hari ini")
    remaining = new_total - used
    # Sisa > 0 → aktif lagi; sisa 0 → selesai
    new_status = "active" if remaining > 0 else "completed"
    cursor.execute(
        "UPDATE member_class_passes SET total_classes = %s, expire_date = %s, status = %s WHERE id = %s",
        (new_total, new_expire, new_status, pass_id),
    )
    return {
        "name": p["package_name"] or "Class pass", "remaining_before": int(p["total_classes"]) - used,
        "remaining_after": remaining, "expire_before": p["expire_date"], "expire_after": new_expire,
    }


def _membership_quota_field(m: dict) -> Optional[str]:
    """Kolom kuota membership yang bisa disesuaikan: kelas, visit, atau None."""
    if m.get("class_remaining") is not None:
        return "class_remaining"
    if m.get("package_type") == "visit" or m.get("visit_remaining") is not None:
        return "visit_remaining"
    return None


def _apply_membership(cursor, membership_id: int, delta: int, extend_days: int) -> dict:
    """Kuota kelas / visit (+/-) dan/atau perpanjang masa aktif. Membership yang
    sudah expired (≤ 90 hari) bisa diaktifkan lagi lewat perpanjangan: masa aktif
    baru dihitung dari hari ini (mis. Daily Pass +1 hari = berlaku hari ini)."""
    cursor.execute(
        """
        SELECT mm.*, mp.name AS package_name, mp.package_type FROM member_memberships mm
        JOIN membership_packages mp ON mp.id = mm.package_id
        WHERE mm.id = %s FOR UPDATE OF mm
        """,
        (membership_id,),
    )
    m = cursor.fetchone()
    today = date.today()
    if m["status"] not in ("active", "frozen", "expired"):
        raise _http("MEMBERSHIP_INACTIVE", "Membership sudah dibatalkan / di-refund")
    # Expired karena tanggal lewat → aktif lagi lewat perpanjangan masa aktif.
    # Expired karena visit habis (tanpa tanggal lewat) → aktif lagi saat visit ditambah.
    date_expired = m["end_date"] is not None and m["end_date"] < today
    expired = m["status"] == "expired" or date_expired
    if date_expired and m["end_date"] < today - timedelta(days=90):
        raise _http("EXPIRED_TOO_LONG", "Membership expired lebih dari 90 hari. Buat transaksi membership baru")
    if date_expired and not extend_days:
        raise _http("MEMBERSHIP_EXPIRED", "Membership sudah expired. Isi perpanjangan masa aktif untuk mengaktifkan lagi")

    field = _membership_quota_field(m)
    unit = {"class_remaining": "kelas", "visit_remaining": "visit"}.get(field)
    before = int(m[field] or 0) if field else 0
    after = before + delta
    if delta and not field:
        raise _http("NO_QUOTA", "Paket ini tidak punya kuota kelas / visit. Gunakan perpanjangan masa aktif")
    if after < 0:
        raise _http("BELOW_ZERO", f"Sisa kuota {unit} hanya {before}")

    old_end = m["end_date"]
    new_end = old_end
    if extend_days:
        if old_end is None:
            raise _http("NO_END_DATE", "Membership ini tidak punya tanggal berakhir")
        if date_expired:
            # Aktif lagi mulai hari ini; tidak boleh tumpang tindih membership aktif lain
            cursor.execute(
                """
                SELECT id FROM member_memberships
                WHERE user_id = %s AND id <> %s AND status IN ('active', 'frozen')
                  AND (end_date IS NULL OR end_date >= %s)
                LIMIT 1
                """,
                (m["user_id"], membership_id, today),
            )
            if cursor.fetchone():
                raise _http(
                    "HAS_ACTIVE_MEMBERSHIP",
                    "Member masih punya membership aktif lain. Perpanjang membership yang aktif saja",
                )
            new_end = today + timedelta(days=extend_days - 1)
        else:
            new_end = old_end + timedelta(days=extend_days)
            # Antrian membership berikutnya digeser (sama dengan unfreeze)
            cursor.execute(
                """
                UPDATE member_memberships
                SET start_date = DATE_ADD(start_date, INTERVAL %s DAY),
                    end_date = CASE WHEN end_date IS NULL THEN NULL
                                    ELSE DATE_ADD(end_date, INTERVAL %s DAY) END
                WHERE user_id = %s AND id <> %s AND status = 'active'
                  AND start_date > %s AND start_date > %s
                """,
                (extend_days, extend_days, m["user_id"], membership_id, old_end, today),
            )

    sets, params = ["end_date = %s"], [new_end]
    if field:
        sets.append(f"{field} = %s")
        params.append(after)
    if expired:
        if field == "visit_remaining" and after <= 0:
            raise _http("NO_VISITS", "Tambah visit supaya membership bisa dipakai lagi")
        sets.append("status = 'active'")
    cursor.execute(f"UPDATE member_memberships SET {', '.join(sets)} WHERE id = %s", params + [membership_id])
    return {
        "name": m["package_name"], "unit": unit, "remaining_before": before, "remaining_after": after,
        "expire_before": old_end, "expire_after": new_end,
    }


APPLY = {"pt": _apply_pt, "class_pass": _apply_class_pass, "membership": _apply_membership}


@router.post("/{kind}/{entitlement_id}/adjust")
def adjust_quota(kind: str, entitlement_id: int, request: AdjustRequest,
                 auth: dict = Depends(verify_bearer_token)):
    """Tambah (+) / kurangi (-) kuota, opsional perpanjang masa berlaku (PT / class pass)."""
    check_permission(auth, "quota.adjust")
    _check_kind(kind)
    if request.delta == 0 and request.extend_days == 0:
        raise _http("NO_CHANGE", "Isi jumlah kuota atau perpanjangan masa berlaku")
    reason = request.reason.strip()

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        user_id = _owner(cursor, kind, entitlement_id)
        # Lock order = booking: member → paket
        cursor.execute("SELECT id FROM users WHERE id = %s FOR UPDATE", (user_id,))
        res = APPLY[kind](cursor, entitlement_id, request.delta, request.extend_days)
        cursor.execute(
            """
            INSERT INTO quota_adjustments
            (kind, entitlement_id, user_id, delta, remaining_before, remaining_after,
             extend_days, expire_before, expire_after, reason, created_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (kind, entitlement_id, user_id, request.delta, res["remaining_before"], res["remaining_after"],
             request.extend_days, res["expire_before"], res["expire_after"], reason, auth["user_id"]),
        )

        unit = res.get("unit", "sesi" if kind == "pt" else "kelas")
        parts = []
        if request.delta:
            parts.append(f"{'ditambah' if request.delta > 0 else 'dikurangi'} {abs(request.delta)} {unit}")
        if request.extend_days:
            parts.append(f"masa berlaku diperpanjang {request.extend_days} hari")
        summary = [f"Sisa sekarang {res['remaining_after']} {unit}"] if unit else []
        if request.extend_days and res["expire_after"]:
            summary.append(f"berlaku s/d {res['expire_after'].strftime('%d-%m-%Y')}")
        summary_text = ", ".join(summary)
        summary_text = summary_text[:1].upper() + summary_text[1:]
        notify(
            cursor, user_id, ntype="info",
            title=f"{res['name']} disesuaikan",
            message=f"{res['name']} {' dan '.join(parts)} ({reason}). {summary_text}.",
            data={"target": "pt_booking" if kind == "pt" else "class_booking"},
        )
        conn.commit()
        return {
            "success": True,
            "message": f"Disesuaikan. {summary_text}",
            "data": {
                "remaining_before": res["remaining_before"],
                "remaining_after": res["remaining_after"],
                "expire_date": str(res["expire_after"]) if res["expire_after"] else None,
            },
        }
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Error adjusting quota: {e}", exc_info=True)
        raise _http("ADJUST_QUOTA_FAILED", str(e), status.HTTP_500_INTERNAL_SERVER_ERROR)
    finally:
        cursor.close()
        conn.close()


@router.get("/{kind}/{entitlement_id}/history")
def quota_history(kind: str, entitlement_id: int, auth: dict = Depends(verify_bearer_token)):
    """Riwayat penyesuaian kuota satu paket (terbaru dulu)."""
    check_permission(auth, "quota.adjust")
    _check_kind(kind)
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT qa.*, u.name AS created_by_name FROM quota_adjustments qa
            LEFT JOIN users u ON u.id = qa.created_by
            WHERE qa.kind = %s AND qa.entitlement_id = %s
            ORDER BY qa.id DESC LIMIT 50
            """,
            (kind, entitlement_id),
        )
        rows = cursor.fetchall()
        for r in rows:
            for k in ("expire_before", "expire_after"):
                r[k] = str(r[k]) if r[k] else None
            r["created_at"] = r["created_at"].isoformat() if r["created_at"] else None
        return {"success": True, "data": rows}
    finally:
        cursor.close()
        conn.close()


@router.get("/member/{user_id}")
def member_quotas(user_id: int, auth: dict = Depends(verify_bearer_token)):
    """Semua paket milik member untuk menu "Kuota PT & Kelas" di CMS: paket PT,
    class pass, dan membership (aktif / frozen / expired ≤ 90 hari)."""
    check_permission(auth, "quota.adjust")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT mps.id, pp.name, mps.total_sessions AS total, mps.used_sessions AS used,
                   mps.remaining_sessions AS remaining, mps.expire_date, mps.status,
                   tu.name AS trainer_name
            FROM member_pt_sessions mps
            JOIN pt_packages pp ON pp.id = mps.pt_package_id
            LEFT JOIN trainers t ON t.id = mps.trainer_id
            LEFT JOIN users tu ON tu.id = t.user_id
            WHERE mps.user_id = %s
              AND (mps.status <> 'expired' OR mps.expire_date >= CURDATE() - INTERVAL 90 DAY)
            ORDER BY mps.status = 'active' DESC, mps.expire_date DESC
            """,
            (user_id,),
        )
        pt = list(cursor.fetchall())
        cursor.execute(
            """
            SELECT mcp.id, COALESCE(cp.name, 'Class pass') AS name, mcp.total_classes AS total,
                   mcp.used_classes AS used, mcp.remaining_classes AS remaining,
                   mcp.expire_date, mcp.status
            FROM member_class_passes mcp
            LEFT JOIN class_packages cp ON cp.id = mcp.class_package_id
            WHERE mcp.user_id = %s
              AND (mcp.status <> 'expired' OR mcp.expire_date >= CURDATE() - INTERVAL 90 DAY)
            ORDER BY mcp.status = 'active' DESC, mcp.expire_date DESC
            """,
            (user_id,),
        )
        passes = list(cursor.fetchall())
        cursor.execute(
            """
            SELECT mm.id, mp.name, mp.package_type, mm.end_date AS expire_date, mm.status,
                   CASE WHEN mm.class_remaining IS NOT NULL THEN 'kelas'
                        WHEN mp.package_type = 'visit' OR mm.visit_remaining IS NOT NULL THEN 'visit'
                   END AS unit,
                   COALESCE(mm.class_remaining, mm.visit_remaining) AS remaining
            FROM member_memberships mm
            JOIN membership_packages mp ON mp.id = mm.package_id
            WHERE mm.user_id = %s
              AND (mm.status IN ('active', 'frozen')
                   OR (mm.status = 'expired'
                       AND COALESCE(mm.end_date, DATE(mm.updated_at), DATE(mm.created_at))
                           >= CURDATE() - INTERVAL 90 DAY))
            ORDER BY mm.status = 'expired', mm.end_date DESC
            """,
            (user_id,),
        )
        memberships = list(cursor.fetchall())
        for row in pt + passes + memberships:
            row["expire_date"] = str(row["expire_date"]) if row.get("expire_date") else None
        return {"success": True, "data": {"pt": pt, "class_pass": passes, "membership": memberships}}
    finally:
        cursor.close()
        conn.close()
