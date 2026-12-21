import os
import logging
from datetime import datetime, timedelta
from typing import Optional, List

import jwt
from fastapi import Depends, HTTPException, status, Header, Query, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv

from app.db import get_db_connection

load_dotenv()

logger = logging.getLogger(__name__)

SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key-change-in-production")
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_HOURS = int(os.getenv("ACCESS_TOKEN_EXPIRE_HOURS", 24))
PIN_TOKEN_EXPIRE_HOURS = int(os.getenv("PIN_TOKEN_EXPIRE_HOURS", 1))

security = HTTPBearer()
pin_security = HTTPBearer(auto_error=False)


def get_user_permissions(user_id: int) -> List[str]:
    """
    Get REAL-TIME user permissions from database.

    Args:
        user_id: The user ID

    Returns:
        List of permission names for the user (kosong bila role-nya nonaktif).
    """
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT p.name
            FROM role_permissions rp
            JOIN permissions p ON rp.permission_id = p.id
            JOIN users u ON u.role_id = rp.role_id
            JOIN roles r ON r.id = u.role_id AND r.is_active = 1
            WHERE u.id = %s
            """,
            (user_id,),
        )
        permissions = [row["name"] for row in cursor.fetchall()]
        return permissions
    except Exception as e:
        logger.error(f"Error getting permissions for user {user_id}: {e}")
        return []
    finally:
        cursor.close()
        conn.close()


def verify_bearer_token(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    """
    Verify JWT Bearer token from Authorization header.
    Permissions are fetched REAL-TIME from database, not from token.

    Returns user context dict with: user_id, email, role_id, role_name, permission
    """
    token = credentials.credentials

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])

        # Check token type
        if payload.get("type") != "access":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "error_code": "INVALID_TOKEN_TYPE",
                    "message": "Token tidak valid",
                },
            )

        # Check expiration
        exp = payload.get("exp")
        if exp and datetime.utcnow() > datetime.fromtimestamp(exp):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "error_code": "TOKEN_EXPIRED",
                    "message": "Sesi Anda telah habis. Silakan login kembali.",
                },
            )

        user_id = payload.get("user_id")
        token_version = payload.get("token_version")

        # Verify token_version against database (for multi-device logout)
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        try:
            cursor.execute(
                """
                SELECT u.token_version, u.is_active, r.name as role_name,
                       r.is_active AS role_is_active
                FROM users u
                LEFT JOIN roles r ON u.role_id = r.id
                WHERE u.id = %s
                """,
                (user_id,),
            )
            user = cursor.fetchone()

            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail={
                        "error_code": "USER_NOT_FOUND",
                        "message": "User tidak ditemukan",
                    },
                )

            if not user["is_active"]:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail={
                        "error_code": "USER_INACTIVE",
                        "message": "Akun Anda tidak aktif. Hubungi administrator.",
                    },
                )

            # Role nonaktif = akses dicabut (login juga ditolak)
            if user["role_is_active"] is not None and not user["role_is_active"]:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail={
                        "error_code": "ROLE_INACTIVE",
                        "message": "Role akun Anda sedang nonaktif. Hubungi administrator.",
                    },
                )

            if user["token_version"] != token_version:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail={
                        "error_code": "TOKEN_REVOKED",
                        "message": "Sesi Anda telah berakhir. Silakan login kembali.",
                    },
                )

            # Get role_name from database (more accurate than token)
            role_name = user["role_name"] or payload.get("role_name", "member")

        finally:
            cursor.close()
            conn.close()

        # Get permissions REAL-TIME from database
        permissions = get_user_permissions(user_id)

        return {
            "user_id": payload.get("user_id"),
            "email": payload.get("email"),
            "role_id": payload.get("role_id"),
            "role_name": role_name,
            "permission": permissions,  # Real-time from database
            "token_version": payload.get("token_version"),
        }

    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "error_code": "TOKEN_EXPIRED",
                "message": "Sesi Anda telah habis. Silakan login kembali.",
            },
        )
    except jwt.InvalidTokenError as e:
        logger.error(f"Invalid token: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "error_code": "INVALID_TOKEN",
                "message": "Token tidak valid",
            },
        )


def create_access_token(data: dict, expires_hours: int = ACCESS_TOKEN_EXPIRE_HOURS) -> str:
    """
    Create JWT access token with minimal user data.
    Permissions are NOT stored in token - they are checked real-time from database.

    Args:
        data: dict containing user_id, email, role_id, role_name, token_version
        expires_hours: token expiration time in hours (default 24)

    Returns:
        JWT token string
    """
    # Only include essential data in token (NOT permissions)
    to_encode = {
        "user_id": data.get("user_id"),
        "email": data.get("email"),
        "role_id": data.get("role_id"),
        "role_name": data.get("role_name"),
        "token_version": data.get("token_version"),
    }

    expire = datetime.utcnow() + timedelta(hours=expires_hours)
    to_encode.update({
        "exp": expire,
        "type": "access",
    })
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def create_pin_token(user_id: int, pin_version: int, expires_hours: int = PIN_TOKEN_EXPIRE_HOURS) -> str:
    """
    Create JWT PIN token for sensitive operations (transactions).

    Args:
        user_id: User ID
        pin_version: PIN version for invalidation
        expires_hours: token expiration time in hours (default 1)

    Returns:
        JWT PIN token string
    """
    expire = datetime.utcnow() + timedelta(hours=expires_hours)
    to_encode = {
        "user_id": user_id,
        "pin_version": pin_version,
        "exp": expire,
        "type": "pin",
    }
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def verify_pin_token(
    credentials: HTTPAuthorizationCredentials = Depends(pin_security),
) -> dict:
    """
    Verify PIN token from X-Pin-Token header.
    Used for sensitive operations like transactions.

    Returns user context dict with: user_id, pin_version
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "error_code": "PIN_TOKEN_REQUIRED",
                "message": "PIN token diperlukan untuk operasi ini. Silakan verifikasi PIN terlebih dahulu.",
            },
        )

    token = credentials.credentials

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])

        # Check token type
        if payload.get("type") != "pin":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "error_code": "INVALID_PIN_TOKEN",
                    "message": "PIN token tidak valid",
                },
            )

        # Check expiration
        exp = payload.get("exp")
        if exp and datetime.utcnow() > datetime.fromtimestamp(exp):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "error_code": "PIN_TOKEN_EXPIRED",
                    "message": "PIN token telah kadaluarsa. Silakan verifikasi PIN kembali.",
                },
            )

        user_id = payload.get("user_id")
        pin_version = payload.get("pin_version")

        # Verify pin_version against database
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        try:
            cursor.execute(
                "SELECT pin_version, has_pin FROM users WHERE id = %s",
                (user_id,),
            )
            user = cursor.fetchone()

            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail={
                        "error_code": "USER_NOT_FOUND",
                        "message": "User tidak ditemukan",
                    },
                )

            if not user["has_pin"]:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail={
                        "error_code": "PIN_NOT_SET",
                        "message": "PIN belum diatur. Silakan atur PIN terlebih dahulu.",
                    },
                )

            if user["pin_version"] != pin_version:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail={
                        "error_code": "PIN_TOKEN_REVOKED",
                        "message": "PIN token tidak valid. Silakan verifikasi PIN kembali.",
                    },
                )

        finally:
            cursor.close()
            conn.close()

        return {
            "user_id": user_id,
            "pin_version": pin_version,
        }

    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "error_code": "PIN_TOKEN_EXPIRED",
                "message": "PIN token telah kadaluarsa. Silakan verifikasi PIN kembali.",
            },
        )
    except jwt.InvalidTokenError as e:
        logger.error(f"Invalid PIN token: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "error_code": "INVALID_PIN_TOKEN",
                "message": "PIN token tidak valid",
            },
        )


def require_permission(permission_name: str):
    """
    Dependency to check if user has specific permission.
    Superadmin bypasses all permission checks.
    Permissions are checked REAL-TIME from database.

    Usage:
        @router.get("/")
        def list_items(
            auth: dict = Depends(verify_bearer_token),
            _: None = Depends(require_permission("item.view"))
        ):
    """
    def permission_checker(auth: dict = Depends(verify_bearer_token)) -> None:
        role_name = auth.get("role_name", "")

        # Superadmin bypass
        if role_name.lower() == "superadmin":
            return None

        # Check permission (already real-time from verify_bearer_token)
        user_permissions = auth.get("permission", [])
        if permission_name in user_permissions:
            return None

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error_code": "PERMISSION_DENIED",
                "message": f"Anda tidak memiliki akses untuk operasi ini",
            },
        )

    return permission_checker


def require_any_permission(*permission_names: str):
    """
    Dependency to check if user has ANY of the specified permissions (OR logic).
    Permissions are checked REAL-TIME from database.

    Usage:
        @router.get("/")
        def list_items(
            auth: dict = Depends(verify_bearer_token),
            _: None = Depends(require_any_permission("item.view", "item.manage"))
        ):
    """
    def permission_checker(auth: dict = Depends(verify_bearer_token)) -> None:
        role_name = auth.get("role_name", "")

        # Superadmin bypass
        if role_name.lower() == "superadmin":
            return None

        # Check permission (already real-time from verify_bearer_token)
        user_permissions = auth.get("permission", [])
        for perm in permission_names:
            if perm in user_permissions:
                return None

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error_code": "PERMISSION_DENIED",
                "message": f"Anda tidak memiliki akses untuk operasi ini",
            },
        )

    return permission_checker


def require_all_permissions(*permission_names: str):
    """
    Dependency to check if user has ALL of the specified permissions (AND logic).
    Permissions are checked REAL-TIME from database.

    Usage:
        @router.get("/")
        def sensitive_operation(
            auth: dict = Depends(verify_bearer_token),
            _: None = Depends(require_all_permissions("item.view", "item.delete"))
        ):
    """
    def permission_checker(auth: dict = Depends(verify_bearer_token)) -> None:
        role_name = auth.get("role_name", "")

        # Superadmin bypass
        if role_name.lower() == "superadmin":
            return None

        # Check permission (already real-time from verify_bearer_token)
        user_permissions = auth.get("permission", [])
        has_all = all(perm in user_permissions for perm in permission_names)
        if has_all:
            return None

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error_code": "PERMISSION_DENIED",
                "message": f"Anda tidak memiliki akses untuk operasi ini",
            },
        )

    return permission_checker


def has_permission(auth: dict, permission_name: str) -> bool:
    """Sama dengan check_permission tapi mengembalikan bool (tanpa raise)."""
    return (auth.get("role_name", "") or "").lower() == "superadmin" or \
        permission_name in (auth.get("permission", []) or [])


def check_permission(auth: dict, permission_name: str) -> None:
    """
    Check if user has specific permission. Raises HTTPException if not.
    Superadmin bypasses all permission checks.
    Permissions are already REAL-TIME from auth context.

    Usage:
        @router.get("/")
        def list_items(auth: dict = Depends(verify_bearer_token)):
            check_permission(auth, "item.view")
            # ... rest of the code
    """
    role_name = auth.get("role_name", "")

    # Superadmin bypass
    if role_name.lower() == "superadmin":
        return None

    # Check permission (already real-time from verify_bearer_token)
    user_permissions = auth.get("permission", [])
    if permission_name in user_permissions:
        return None

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "error_code": "PERMISSION_DENIED",
            "message": f"Anda tidak memiliki akses untuk operasi ini",
        },
    )


def require_superadmin(auth: dict = Depends(verify_bearer_token)) -> None:
    """Dependency: hanya superadmin yang boleh melanjutkan."""
    if (auth.get("role_name") or "").lower() == "superadmin":
        return None
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "error_code": "SUPERADMIN_ONLY",
            "message": "Hanya superadmin yang dapat melakukan operasi ini",
        },
    )


def require_cms_access(auth: dict = Depends(verify_bearer_token)) -> None:
    """
    Guard global untuk seluruh /api/cms/*: hanya role CMS (superadmin, admin,
    staff, atau role custom yang punya permission CMS). Member & trainer
    ditolak walaupun punya permission tertentu.
    Memakai verify_bearer_token yang sama dengan endpoint (di-cache FastAPI per
    request, jadi token hanya diverifikasi sekali).
    """
    from app.utils.access import get_app_area

    if get_app_area(auth.get("role_name"), auth.get("permission") or []) == "cms":
        return None
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "error_code": "CMS_ACCESS_DENIED",
            "message": "Akun Anda tidak memiliki akses ke CMS",
        },
    )


# ============== Branch Context Dependencies ==============
#
# Branch access rules (enforced for every endpoint using get_branch_id /
# require_branch_id):
# - superadmin / admin: all active branches; no header = "all branches" (None).
# - member (and custom roles without CMS permissions): may use any branch.
# - trainer: only branches in trainer_branches (fallback: default_branch_id).
# - staff and any other CMS role: only their default_branch_id (plus
#   trainer_branches if the user is also a trainer).
# Restricted users sending a foreign X-Branch-Id get 403; restricted users
# without a header are scoped to their default (primary) branch, never "all".

optional_bearer = HTTPBearer(auto_error=False)

UNRESTRICTED_BRANCH_ROLES = ("superadmin", "admin", "member")
_MEMBER_BASIC_PERMISSIONS = {"package.view", "class.view", "branch.view"}


def get_user_branch_scope(user_id: int, cursor=None) -> dict:
    """
    Compute branch access for a user.

    Returns: {"restricted": bool, "allowed": [branch ids], "default": id|None,
              "role_name": str}
    For unrestricted users `allowed` is empty (meaning: all active branches).
    """
    own = cursor is None
    conn = None
    if own:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT u.id, u.role_id, u.default_branch_id, r.name AS role_name
            FROM users u
            LEFT JOIN roles r ON u.role_id = r.id
            WHERE u.id = %s
            """,
            (user_id,),
        )
        user = cursor.fetchone()
        if not user:
            return {"restricted": True, "allowed": [], "default": None, "role_name": ""}

        role_name = (user["role_name"] or "member").lower()
        if role_name in UNRESTRICTED_BRANCH_ROLES:
            return {
                "restricted": False,
                "allowed": [],
                "default": user["default_branch_id"],
                "role_name": role_name,
            }

        if role_name != "trainer":
            # Custom role without any CMS permission behaves like a member
            cursor.execute(
                """
                SELECT p.name FROM role_permissions rp
                JOIN permissions p ON rp.permission_id = p.id
                WHERE rp.role_id = %s
                """,
                (user["role_id"],),
            )
            perms = {row["name"] for row in cursor.fetchall()}
            if role_name != "staff" and not (perms - _MEMBER_BASIC_PERMISSIONS):
                return {
                    "restricted": False,
                    "allowed": [],
                    "default": user["default_branch_id"],
                    "role_name": role_name,
                }

        # Trainer assignments (primary first)
        cursor.execute(
            """
            SELECT tb.branch_id
            FROM trainer_branches tb
            JOIN trainers t ON tb.trainer_id = t.id
            JOIN branches b ON tb.branch_id = b.id AND b.is_active = 1
            WHERE t.user_id = %s
            ORDER BY tb.is_primary DESC, b.sort_order ASC
            """,
            (user_id,),
        )
        trainer_branch_ids = [row["branch_id"] for row in cursor.fetchall()]

        allowed: List[int] = []
        default_id = user["default_branch_id"]
        if role_name == "trainer":
            allowed = list(trainer_branch_ids)
            if not allowed and default_id:
                allowed = [default_id]
        else:
            if default_id:
                allowed.append(default_id)
            for bid in trainer_branch_ids:
                if bid not in allowed:
                    allowed.append(bid)

        # Drop inactive branches (default_branch_id may point to one)
        if allowed:
            placeholders = ",".join(["%s"] * len(allowed))
            cursor.execute(
                f"SELECT id FROM branches WHERE is_active = 1 AND id IN ({placeholders})",
                allowed,
            )
            active = {row["id"] for row in cursor.fetchall()}
            allowed = [bid for bid in allowed if bid in active]

        if default_id not in allowed:
            default_id = allowed[0] if allowed else None

        return {
            "restricted": True,
            "allowed": allowed,
            "default": default_id,
            "role_name": role_name,
        }
    finally:
        if own:
            cursor.close()
            conn.close()


def get_branch_scope(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(optional_bearer),
) -> Optional[dict]:
    """
    Branch scope of the caller, or None when there is no (valid) bearer token.
    Token validity/revocation itself is enforced by verify_bearer_token on the
    route; here we only need the user id to know which branches are allowed.
    """
    if not credentials:
        return None
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.InvalidTokenError:
        return None
    if payload.get("type") != "access" or not payload.get("user_id"):
        return None
    scope = get_user_branch_scope(payload["user_id"])
    # Trainer app endpoints are already scoped to the trainer's own data, so a
    # missing header there means "all MY branches" (trainer "Semua Cabang").
    # A foreign X-Branch-Id is still rejected.
    if (
        scope.get("restricted")
        and scope.get("role_name") == "trainer"
        and request.url.path.startswith("/api/trainer/")
    ):
        scope = dict(scope, allow_unscoped=True)
    return scope


def _branch_forbidden() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "error_code": "BRANCH_FORBIDDEN",
            "message": "Anda tidak memiliki akses ke cabang ini",
        },
    )


def _validate_branch_exists(bid: int) -> None:
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT id FROM branches WHERE id = %s AND is_active = 1", (bid,)
        )
        if not cursor.fetchone():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error_code": "INVALID_BRANCH",
                    "message": "Cabang tidak ditemukan atau tidak aktif",
                },
            )
    finally:
        cursor.close()
        conn.close()


def _resolve_branch(bid: Optional[int], scope: Optional[dict]) -> Optional[int]:
    if scope and scope.get("restricted"):
        if bid is None and scope.get("allow_unscoped"):
            return None
        if bid is None:
            # Restricted users are scoped to their default branch, never "all"
            if not scope.get("default"):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail={
                        "error_code": "NO_BRANCH_ACCESS",
                        "message": "Akun Anda belum ditempatkan di cabang mana pun. Hubungi administrator.",
                    },
                )
            return scope["default"]
        if bid not in scope.get("allowed", []):
            raise _branch_forbidden()
    if bid is not None:
        _validate_branch_exists(bid)
    return bid


def get_branch_id(
    x_branch_id: Optional[int] = Header(None, alias="X-Branch-Id"),
    branch_id: Optional[int] = Query(None, alias="branch_id"),
    scope: Optional[dict] = Depends(get_branch_scope),
) -> Optional[int]:
    """
    Extract optional branch_id from X-Branch-Id header or ?branch_id= query param.
    Header takes priority. Returns None ("all branches") only for unrestricted
    users. Restricted users get their default branch and 403 for foreign ones.
    """
    bid = x_branch_id or branch_id
    return _resolve_branch(bid, scope)


def require_branch_id(
    x_branch_id: Optional[int] = Header(None, alias="X-Branch-Id"),
    branch_id: Optional[int] = Query(None, alias="branch_id"),
    scope: Optional[dict] = Depends(get_branch_scope),
) -> int:
    """
    Extract required branch_id from X-Branch-Id header or ?branch_id= query param.
    Raises 400 if not provided (restricted users fall back to their default
    branch). Raises 403 for a branch the user may not access.
    """
    bid = x_branch_id or branch_id
    if bid is None and not (
        scope and scope.get("restricted") and not scope.get("allow_unscoped")
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error_code": "BRANCH_REQUIRED",
                "message": "branch_id diperlukan. Pilih cabang terlebih dahulu.",
            },
        )
    return _resolve_branch(bid, scope)


def assert_can_set_own_default_branch(cursor, user_id: int, branch_id: Optional[int]) -> None:
    """
    Guard for self-service default-branch changes.
    - unrestricted users (member/admin/superadmin): any active branch (or None)
    - trainers: only an assigned branch
    - staff / other CMS roles: not allowed (their default branch IS their
      access scope and is managed by an administrator)
    """
    scope = get_user_branch_scope(user_id, cursor)
    if not scope["restricted"]:
        return
    if scope["role_name"] == "trainer" and branch_id in scope["allowed"]:
        return
    if branch_id is not None and branch_id == scope.get("default"):
        return
    raise _branch_forbidden()
