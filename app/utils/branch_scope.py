"""
Helper bersama untuk pembatasan akses cabang (branch scoping).

Caller terbatas (staff, role CMS kustom, trainer) hanya boleh membaca/menulis
data cabang yang bisa mereka akses. Superadmin/admin (dan member) tidak dibatasi.
Aturan detailnya ada di app.middleware.get_user_branch_scope.
"""
from typing import List, Optional

from fastapi import HTTPException, status

from app.middleware import get_user_branch_scope


def branch_forbidden() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={"error_code": "BRANCH_FORBIDDEN", "message": "Anda tidak memiliki akses ke cabang ini"},
    )


def get_allowed_branches(cursor, auth: dict) -> Optional[List[int]]:
    """None = tidak dibatasi (semua cabang); list = cabang yang boleh diakses."""
    scope = get_user_branch_scope(auth["user_id"], cursor)
    if not scope.get("restricted"):
        return None
    return list(scope.get("allowed") or [])


def ensure_branch_access(cursor, auth: dict, branch_id) -> None:
    """Raise 403 bila caller terbatas mengakses cabang di luar cakupannya.

    branch_id None (data tanpa cabang) juga ditolak untuk caller terbatas.
    """
    allowed = get_allowed_branches(cursor, auth)
    if allowed is not None and branch_id not in allowed:
        raise branch_forbidden()
