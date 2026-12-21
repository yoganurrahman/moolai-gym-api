"""
Access-control helpers shared by CMS user/role management and branch scoping.

Rules (privilege escalation guard):
- Only a superadmin may assign the superadmin role, or create/edit/reset/delete
  a superadmin user.
- A non-superadmin caller may only assign roles (or manage users holding roles)
  whose permission set is a STRICT subset of the caller's own permissions.
  Peer (sama/lebih tinggi aksesnya, mis. admin vs admin) = superadmin-only.
- Nobody may change their own role / status / default branch via CMS.
- Branch-restricted callers (staff / role custom) hanya boleh mengelola user
  yang default_branch_id-nya ada di cabang yang boleh mereka akses.
"""
from typing import Iterable, Optional, Set

from fastapi import HTTPException, status

SUPERADMIN_ROLE = "superadmin"
BUILTIN_ROLES = ("superadmin", "admin", "member", "trainer", "staff")

# Permissions that the plain "member" role also has (class.view tetap di sini
# supaya role custom lama yang masih punya class.view tidak dianggap CMS).
# A role is considered a CMS role when it has any permission outside this set
# (used for routing and for branch scoping of custom roles).
MEMBER_BASIC_PERMISSIONS = {"package.view", "class.view", "branch.view"}


def is_superadmin(auth: dict) -> bool:
    return (auth.get("role_name") or "").lower() == SUPERADMIN_ROLE


def _forbidden(error_code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={"error_code": error_code, "message": message},
    )


def get_role_permission_names(cursor, role_id: Optional[int]) -> Set[str]:
    if role_id is None:
        return set()
    cursor.execute(
        """
        SELECT p.name
        FROM role_permissions rp
        JOIN permissions p ON rp.permission_id = p.id
        WHERE rp.role_id = %s
        """,
        (role_id,),
    )
    return {row["name"] for row in cursor.fetchall()}


def get_permission_names_by_ids(cursor, permission_ids: Iterable[int]) -> Set[str]:
    ids = list({int(pid) for pid in permission_ids})
    if not ids:
        return set()
    placeholders = ",".join(["%s"] * len(ids))
    cursor.execute(
        f"SELECT id, name FROM permissions WHERE id IN ({placeholders})", ids
    )
    rows = cursor.fetchall()
    if len(rows) != len(ids):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error_code": "PERMISSION_NOT_FOUND",
                "message": "Satu atau lebih permission tidak ditemukan",
            },
        )
    return {row["name"] for row in rows}


def ensure_permissions_subset(auth: dict, permission_names: Set[str]) -> None:
    """Caller may only grant permissions they hold themselves (superadmin: all)."""
    if is_superadmin(auth):
        return
    caller_perms = set(auth.get("permission") or [])
    missing = permission_names - caller_perms
    if missing:
        raise _forbidden(
            "PERMISSION_ESCALATION",
            "Anda tidak dapat memberikan akses yang tidak Anda miliki: "
            + ", ".join(sorted(missing)),
        )


def ensure_can_assign_role(cursor, auth: dict, role_id: int) -> dict:
    """Validate that the caller may assign `role_id`. Returns the role row."""
    cursor.execute("SELECT id, name, is_active FROM roles WHERE id = %s", (role_id,))
    role = cursor.fetchone()
    if not role:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error_code": "ROLE_NOT_FOUND", "message": "Role tidak ditemukan"},
        )
    if not role["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error_code": "ROLE_INACTIVE", "message": "Role sedang nonaktif dan tidak dapat diberikan"},
        )
    if is_superadmin(auth):
        return role
    if (role["name"] or "").lower() == SUPERADMIN_ROLE:
        raise _forbidden(
            "CANNOT_ASSIGN_SUPERADMIN",
            "Hanya superadmin yang dapat memberikan role superadmin",
        )
    role_perms = get_role_permission_names(cursor, role["id"])
    ensure_permissions_subset(auth, role_perms)
    if role_perms and role_perms == set(auth.get("permission") or []):
        # Role setara dengan pemanggil (mis. admin memberi role admin) = superadmin-only
        raise _forbidden(
            "CANNOT_ASSIGN_PEER_ROLE",
            "Hanya superadmin yang dapat memberikan role dengan akses setara Anda",
        )
    return role


def can_assign_role(auth: dict, role_name: Optional[str], role_perms: Set[str]) -> bool:
    """Versi boolean ensure_can_assign_role (untuk daftar role yang bisa dipilih)."""
    if is_superadmin(auth):
        return True
    if (role_name or "").lower() == SUPERADMIN_ROLE:
        return False
    return role_perms < set(auth.get("permission") or [])


def ensure_can_manage_user(cursor, auth: dict, user_id: int) -> dict:
    """
    Validate that the caller may edit/reset/delete `user_id`.
    Returns the target user row (id, role_id, role_name, default_branch_id,
    is_active).
    - superadmin: siapa pun (hapus/nonaktifkan diri sendiri dicek di endpoint)
    - diri sendiri: boleh (field yang dibatasi dicek di endpoint)
    - lainnya: target harus punya akses LEBIH RENDAH (strict subset) dan, bila
      pemanggil dibatasi cabang, berada di cabang yang boleh diakses.
    """
    cursor.execute(
        """
        SELECT u.id, u.role_id, u.default_branch_id, u.is_active, r.name AS role_name
        FROM users u
        LEFT JOIN roles r ON u.role_id = r.id
        WHERE u.id = %s
        """,
        (user_id,),
    )
    target = cursor.fetchone()
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error_code": "USER_NOT_FOUND", "message": "User tidak ditemukan"},
        )
    if is_superadmin(auth) or target["id"] == auth.get("user_id"):
        return target
    if (target["role_name"] or "").lower() == SUPERADMIN_ROLE:
        raise _forbidden(
            "CANNOT_MANAGE_SUPERADMIN",
            "Hanya superadmin yang dapat mengubah akun superadmin",
        )
    target_perms = get_role_permission_names(cursor, target["role_id"])
    caller_perms = set(auth.get("permission") or [])
    if not target_perms.issubset(caller_perms):
        raise _forbidden(
            "CANNOT_MANAGE_HIGHER_ROLE",
            "Anda tidak dapat mengubah akun dengan akses lebih tinggi dari Anda",
        )
    if target_perms and target_perms == caller_perms:
        raise _forbidden(
            "CANNOT_MANAGE_PEER",
            "Akun dengan akses setara Anda hanya dapat diubah oleh superadmin",
        )
    ensure_branch_in_scope(cursor, auth, target["default_branch_id"])
    return target


def get_caller_branch_scope(cursor, auth: dict) -> dict:
    """Branch scope pemanggil (aturan sama dengan dependency X-Branch-Id)."""
    from app.middleware import get_user_branch_scope

    return get_user_branch_scope(auth["user_id"], cursor)


def ensure_branch_in_scope(cursor, auth: dict, branch_id: Optional[int]) -> None:
    """
    Pemanggil yang dibatasi cabang hanya boleh menyentuh user / menetapkan
    default_branch_id di cabang yang boleh mereka akses (None = di luar scope).
    """
    if is_superadmin(auth):
        return
    scope = get_caller_branch_scope(cursor, auth)
    if not scope["restricted"]:
        return
    if branch_id is None or branch_id not in scope["allowed"]:
        raise _forbidden(
            "BRANCH_FORBIDDEN",
            "Anda hanya dapat mengelola user di cabang Anda sendiri",
        )


def is_cms_role(role_name: Optional[str], permissions: Iterable[str]) -> bool:
    """A role is a CMS role if it is not member/trainer and has any CMS permission."""
    name = (role_name or "").lower()
    if name in ("superadmin", "admin", "staff"):
        return True
    if name in ("member", "trainer"):
        return False
    return any(p not in MEMBER_BASIC_PERMISSIONS for p in permissions)


def get_app_area(role_name: Optional[str], permissions: Iterable[str]) -> str:
    """Area aplikasi user: trainer -> 'trainer', role CMS -> 'cms', selain itu 'member'."""
    name = (role_name or "member").lower()
    if name == "trainer":
        return "trainer"
    if is_cms_role(name, permissions):
        return "cms"
    return "member"
