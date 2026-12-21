"""
Kode transaksi: SI-{kode cabang}-{YYMMDD}-{urut} (mis. SI-JKT-261221-0042).

Nomor urut per cabang per hari dari tabel transaction_sequences. Increment
memakai INSERT ... ON DUPLICATE KEY UPDATE + LAST_INSERT_ID (atomik); baris
penghitung terkunci sampai transaksi pemanggil commit, jadi dua checkout
bersamaan tidak pernah mendapat nomor yang sama. Dipanggil setelah lock lain
(member / stok / diskon) supaya urutan lock tetap sama di semua jalur.
"""
from datetime import date
from typing import Optional


def next_transaction_code(cursor, branch_code: Optional[str], day: Optional[date] = None) -> str:
    day = day or date.today()
    code = (branch_code or "").strip().upper()
    cursor.execute(
        """
        INSERT INTO transaction_sequences (branch_code, seq_date, last_no)
        VALUES (%s, %s, LAST_INSERT_ID(1))
        ON DUPLICATE KEY UPDATE last_no = LAST_INSERT_ID(last_no + 1)
        """,
        (code, day),
    )
    cursor.execute("SELECT LAST_INSERT_ID() AS n")
    n = int(cursor.fetchone()["n"])
    parts = ["SI", code, day.strftime("%y%m%d"), f"{n:04d}"] if code else ["SI", day.strftime("%y%m%d"), f"{n:04d}"]
    return "-".join(parts)
