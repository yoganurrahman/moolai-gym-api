"""
Tanggal tutup cabang (libur nasional, renovasi, dll).

Tabel branch_closures: branch_id NULL = berlaku di semua cabang. Dipakai oleh
check-in gym, booking kelas & PT (ditolak) serta daftar jadwal kelas (sesi
tampil dibatalkan). Pembatalan booking yang sudah ada dilakukan saat tanggal
tutup dibuat (lihat routers/cms/branch_closures.py).
"""
from datetime import date, timedelta
from typing import Iterable, Optional

from fastapi import HTTPException, status

CLOSED_PREFIX = "Cabang tutup"

_MONTHS = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


def fmt_day(d: date) -> str:
    return f"{d.day} {_MONTHS[d.month - 1]} {d.year}"


def fmt_range(start: date, end: date) -> str:
    return fmt_day(start) if start == end else f"{fmt_day(start)} – {fmt_day(end)}"


def closures_between(cursor, branch_ids: Optional[Iterable[int]], date_from: date, date_to: date) -> list:
    """Tanggal tutup yang beririsan dengan [date_from, date_to] untuk cabang tsb
    (branch_ids None = semua). Termasuk yang berlaku untuk semua cabang."""
    params = [date_to, date_from]
    where_branch = ""
    if branch_ids is not None:
        ids = [int(b) for b in branch_ids if b is not None]
        if ids:
            where_branch = f" AND (branch_id IS NULL OR branch_id IN ({','.join(['%s'] * len(ids))}))"
            params += ids
        else:
            where_branch = " AND branch_id IS NULL"
    cursor.execute(
        f"""
        SELECT id, branch_id, start_date, end_date, reason FROM branch_closures
        WHERE start_date <= %s AND end_date >= %s{where_branch}
        ORDER BY start_date, id
        """,
        params,
    )
    return cursor.fetchall()


def closure_on(cursor, branch_id: Optional[int], day: date) -> Optional[dict]:
    """Tanggal tutup yang berlaku untuk cabang pada hari tsb, atau None."""
    rows = closures_between(cursor, [branch_id] if branch_id else [], day, day)
    return rows[0] if rows else None


def closed_reason(row: dict) -> str:
    return f"{CLOSED_PREFIX}: {row['reason']}"


def ensure_branch_open(cursor, branch_id: Optional[int], day: date, what: str = "Booking",
                       lock: bool = True) -> None:
    """Tolak aksi (booking / check-in) bila cabang tutup pada hari tsb.

    Baris cabang dikunci shared (gerbang): penyimpanan tanggal tutup mengunci
    eksklusif (lock_branches_for_closure), jadi booking yang lolos cek ini pasti
    sudah ter-commit sebelum tanggal tutup membatalkan booking — tidak ada yang
    terlewat. lock=False untuk check-in (tidak ada yang perlu dibatalkan) atau
    bila pemanggil sudah memegang lock lain yang dipakai penyimpanan tanggal tutup."""
    if branch_id and lock:
        cursor.execute("SELECT id FROM branches WHERE id = %s FOR SHARE", (branch_id,))
    row = closure_on(cursor, branch_id, day)
    if row:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error_code": "BRANCH_CLOSED",
                "message": f"{what} tidak tersedia: cabang tutup {fmt_day(day)} ({row['reason']})",
            },
        )


def closed_dates(cursor, branch_id: Optional[int], date_from: date, date_to: date) -> dict:
    """{date: reason} hari tutup cabang dalam rentang."""
    out = {}
    for row in closures_between(cursor, [branch_id] if branch_id else [], date_from, date_to):
        d = max(row["start_date"], date_from)
        while d <= min(row["end_date"], date_to):
            out.setdefault(d, row["reason"])
            d += timedelta(days=1)
    return out


def lock_branches_for_closure(cursor, branch_ids: Iterable[Optional[int]]) -> None:
    """Kunci eksklusif baris cabang (urut id) sebelum menyimpan / menghapus
    tanggal tutup. None di dalam branch_ids = semua cabang."""
    ids = set(branch_ids)
    if None in ids:
        cursor.execute("SELECT id FROM branches ORDER BY id FOR UPDATE")
    elif ids:
        ph = ",".join(["%s"] * len(ids))
        cursor.execute(f"SELECT id FROM branches WHERE id IN ({ph}) ORDER BY id FOR UPDATE", sorted(ids))
    cursor.fetchall()
