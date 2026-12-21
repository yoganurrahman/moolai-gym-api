"""
Shared membership operations used by both the CMS memberships router and the
scheduled jobs (so manual and automatic unfreeze behave the same).
"""
from datetime import date, datetime, timedelta


def compute_unfreeze_days(membership: dict, today: date) -> int:
    """
    Jumlah hari yang dikembalikan ke end_date saat unfreeze.
    = (min(today, frozen_until) - tanggal frozen_at), minimal 0.
    Jadi perpanjangan tidak pernah melebihi periode freeze yang disetujui
    (frozen_until - frozen_at) walaupun unfreeze terlambat dilakukan.
    """
    frozen_at = membership.get("frozen_at")
    if not frozen_at:
        return 0
    frozen_start = frozen_at.date() if isinstance(frozen_at, datetime) else frozen_at
    frozen_end = today
    if membership.get("frozen_until") and membership["frozen_until"] < today:
        frozen_end = membership["frozen_until"]
    return max(0, (frozen_end - frozen_start).days)


def unfreeze_membership_row(cursor, membership: dict, today: date) -> dict:
    """
    Aktifkan kembali membership frozen (row harus sudah di-lock FOR UPDATE).
    - end_date diperpanjang sebanyak hari freeze (dibatasi frozen_until).
    - Membership antrian (extend, start_date > end_date lama) milik user yang
      sama digeser dengan jumlah hari yang sama agar tidak overlap.
    Return dict {updated: bool, frozen_days, new_end_date, shifted}.
    """
    # Serialisasi dengan aktivasi membership baru (approve / checkout juga mengunci
    # member lalu membaca MAX(end_date)): antrian yang digeser di bawah selalu lengkap.
    cursor.execute("SELECT id FROM users WHERE id = %s FOR UPDATE", (membership["user_id"],))

    frozen_days = compute_unfreeze_days(membership, today)
    old_end = membership.get("end_date")
    new_end = old_end + timedelta(days=frozen_days) if old_end and frozen_days else old_end

    cursor.execute(
        """
        UPDATE member_memberships
        SET status = 'active', end_date = %s, frozen_at = NULL, frozen_until = NULL,
            freeze_reason = NULL, updated_at = %s
        WHERE id = %s AND status = 'frozen'
        """,
        (new_end, datetime.now(), membership["id"]),
    )
    if cursor.rowcount != 1:
        return {"updated": False, "frozen_days": 0, "new_end_date": old_end, "shifted": 0}

    shifted = 0
    if old_end and frozen_days:
        cursor.execute(
            """
            UPDATE member_memberships
            SET start_date = DATE_ADD(start_date, INTERVAL %s DAY),
                end_date = CASE WHEN end_date IS NULL THEN NULL
                                ELSE DATE_ADD(end_date, INTERVAL %s DAY) END,
                updated_at = %s
            WHERE user_id = %s AND id <> %s
              AND status = 'active'
              AND start_date > %s
              AND start_date > %s
            """,
            # Hanya antrian yang belum mulai (yang sudah dipakai tidak digeser)
            (frozen_days, frozen_days, datetime.now(), membership["user_id"], membership["id"], old_end, today),
        )
        shifted = cursor.rowcount

    return {"updated": True, "frozen_days": frozen_days, "new_end_date": new_end, "shifted": shifted}


AUTO_RENEW_MIN_DAYS = 7  # paket harian / visit tidak bisa auto-renew


def set_auto_renew(cursor, membership_id: int, enabled: bool, user_id: int = None) -> dict:
    """Nyalakan / matikan auto-renew membership. user_id → hanya milik user itu
    (endpoint member). Hanya membership aktif / frozen berbasis durasi ≥ 7 hari.
    Tagihan perpanjangan yang sudah terbit tidak dibatalkan otomatis."""
    from fastapi import HTTPException

    def fail(code, msg, http=400):
        return HTTPException(status_code=http, detail={"error_code": code, "message": msg})

    sql = (
        "SELECT mm.id, mm.user_id, mm.status, mm.end_date, mm.auto_renew, mp.duration_days, mp.name AS package_name "
        "FROM member_memberships mm JOIN membership_packages mp ON mp.id = mm.package_id WHERE mm.id = %s"
    )
    params = [membership_id]
    if user_id is not None:
        sql += " AND mm.user_id = %s"
        params.append(user_id)
    cursor.execute(sql + " FOR UPDATE", params)
    m = cursor.fetchone()
    if not m:
        raise fail("MEMBERSHIP_NOT_FOUND", "Membership tidak ditemukan", 404)
    if m["status"] not in ("active", "frozen"):
        raise fail("MEMBERSHIP_NOT_ACTIVE", "Auto renew hanya untuk membership yang masih aktif")
    if not m["end_date"] or (m["duration_days"] or 0) < AUTO_RENEW_MIN_DAYS:
        raise fail("AUTO_RENEW_NOT_SUPPORTED", "Paket ini tidak mendukung perpanjangan otomatis")
    cursor.execute(
        "UPDATE member_memberships SET auto_renew = %s, updated_at = %s WHERE id = %s",
        (1 if enabled else 0, datetime.now(), membership_id),
    )
    return {"membership_id": membership_id, "auto_renew": enabled, "package_name": m["package_name"],
            "end_date": m["end_date"].isoformat()}
