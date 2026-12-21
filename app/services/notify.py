"""
Kotak masuk notifikasi (in-app) untuk semua role.

Semua kejadian memakai fungsi di sini supaya formatnya seragam:
- notify()        : ke user tertentu (member / trainer / siapa pun)
- notify_staff()  : ke user CMS yang punya permission tertentu di cabang itu
                    (staff/kasir: cabang default-nya; admin & superadmin: semua)

Notifikasi tidak boleh menggagalkan aksi utama → error hanya di-log.
`data` dipakai app untuk membuka layar terkait, mis.
{"target": "transaction", "transaction_id": 12}.
"""
import json
import logging
from datetime import datetime
from typing import Iterable, Optional

logger = logging.getLogger(__name__)

# Nilai enum notifications.type
TYPES = {"info", "success", "warning", "error", "promo", "reminder", "billing"}


def notify(
    cursor,
    user_ids,
    *,
    title: str,
    message: str,
    ntype: str = "info",
    branch_id: Optional[int] = None,
    data: Optional[dict] = None,
    dedupe_key: Optional[str] = None,
) -> int:
    """Simpan notifikasi untuk satu / beberapa user. `dedupe_key` (per user)
    mencegah notifikasi yang sama terkirim dua kali (job berkala).
    Returns jumlah baris yang tersimpan."""
    if isinstance(user_ids, int):
        user_ids = [user_ids]
    ids = sorted({int(u) for u in (user_ids or []) if u})
    if not ids:
        return 0
    if ntype not in TYPES:
        ntype = "info"
    payload = json.dumps(data or {}, default=str)
    now = datetime.now()
    sent = 0
    for uid in ids:
        try:
            cursor.execute(
                """
                INSERT IGNORE INTO notifications
                    (branch_id, user_id, type, title, message, data, dedupe_key, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (branch_id, uid, ntype, title[:100], message, payload, dedupe_key, now),
            )
            sent += cursor.rowcount or 0
        except Exception as e:  # pragma: no cover - jangan gagalkan aksi utama
            logger.warning(f"notify user {uid} gagal: {e}")
    return sent


def staff_recipients(cursor, branch_id: Optional[int], permission: str,
                     exclude_user_id: Optional[int] = None) -> list:
    """User CMS aktif yang punya `permission` dan boleh mengakses `branch_id`."""
    cursor.execute(
        """
        SELECT u.id, u.default_branch_id, LOWER(r.name) AS role_name
        FROM users u
        JOIN roles r ON r.id = u.role_id
        WHERE u.is_active = 1
          AND LOWER(r.name) NOT IN ('member', 'trainer')
          AND (LOWER(r.name) = 'superadmin' OR EXISTS (
                SELECT 1 FROM role_permissions rp
                JOIN permissions p ON p.id = rp.permission_id
                WHERE rp.role_id = u.role_id AND p.name = %s))
        """,
        (permission,),
    )
    ids = []
    for row in cursor.fetchall():
        if row["id"] == exclude_user_id:
            continue
        unrestricted = row["role_name"] in ("superadmin", "admin")
        if unrestricted or branch_id is None or row["default_branch_id"] == branch_id:
            ids.append(row["id"])
    return ids


def notify_staff(
    cursor,
    *,
    branch_id: Optional[int],
    permission: str,
    title: str,
    message: str,
    ntype: str = "info",
    data: Optional[dict] = None,
    dedupe_key: Optional[str] = None,
    exclude_user_id: Optional[int] = None,
) -> int:
    try:
        ids = staff_recipients(cursor, branch_id, permission, exclude_user_id)
    except Exception as e:  # pragma: no cover
        logger.warning(f"notify_staff gagal ambil penerima: {e}")
        return 0
    return notify(cursor, ids, title=title, message=message, ntype=ntype,
                  branch_id=branch_id, data=data, dedupe_key=dedupe_key)


def trainer_user_id(cursor, trainer_id: Optional[int]) -> Optional[int]:
    """trainers.id → users.id (untuk notifikasi ke trainer)."""
    if not trainer_id:
        return None
    cursor.execute("SELECT user_id FROM trainers WHERE id = %s", (trainer_id,))
    row = cursor.fetchone()
    return row["user_id"] if row else None


def fmt_rp(value) -> str:
    return "Rp " + f"{int(round(float(value or 0))):,}".replace(",", ".")


_DAYS = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


def fmt_when(d, t=None) -> str:
    """'Sen, 22 Des 14:00' dari date (+ time / 'HH:MM:SS' / timedelta)."""
    if isinstance(d, datetime):
        t = t or d.time()
        d = d.date()
    s = f"{_DAYS[d.weekday()][:3]}, {d.day} {_MONTHS[d.month - 1]}"
    if t is not None:
        if hasattr(t, "total_seconds"):  # timedelta dari kolom TIME
            total = int(t.total_seconds())
            s += f" {total // 3600:02d}:{(total % 3600) // 60:02d}"
        elif hasattr(t, "strftime"):
            s += f" {t.strftime('%H:%M')}"
        else:
            s += f" {str(t)[:5]}"
    return s
