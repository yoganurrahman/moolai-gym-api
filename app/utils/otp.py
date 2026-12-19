"""
OTP Utility for Moolai Gym
Handles OTP generation, storage, and verification for multiple use cases.

Security:
- Codes are generated with `secrets` (CSPRNG).
- Only an HMAC-SHA256 digest of the code is stored (never the plain code).
- Each OTP allows at most OTP_MAX_ATTEMPTS wrong guesses, then it is invalidated.
- Resend cooldown (OTP_RESEND_COOLDOWN_SECONDS) and an hourly cap per contact/type.
"""
import hashlib
import hmac
import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, Literal

from app.db import get_db_connection
from app.config import OTP_EXPIRY_MINUTES, OTP_LENGTH, SECRET_KEY

# Brute-force / spam protection
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_COOLDOWN_SECONDS = 60
OTP_MAX_PER_HOUR = 5

# OTP Types
OTPType = Literal[
    "password_reset",
    "email_verification",
    "phone_verification",
    "two_factor_auth",
    "transaction_verification",
    "login_verification",
    "registration_verification"
]

ContactType = Literal["email", "phone"]


class OTPRateLimitError(Exception):
    """Raised when an OTP is requested too often for the same contact."""

    def __init__(self, message: str, retry_after: int):
        super().__init__(message)
        self.message = message
        self.retry_after = retry_after


def generate_otp_code(length: int = None) -> str:
    """
    Generate a cryptographically secure numeric OTP code.
    """
    if length is None:
        length = OTP_LENGTH
    return "".join(secrets.choice("0123456789") for _ in range(length))


def hash_otp_code(contact_value: str, otp_type: str, otp_code: str) -> str:
    """HMAC-SHA256 of the code, bound to the contact and OTP type."""
    msg = f"{contact_value.strip().lower()}|{otp_type}|{otp_code.strip()}".encode("utf-8")
    return hmac.new(SECRET_KEY.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def _check_rate_limit(cursor, contact_value: str, otp_type: str) -> None:
    """Enforce resend cooldown and hourly cap. Raises OTPRateLimitError."""
    cursor.execute(
        """
        SELECT
            TIMESTAMPDIFF(SECOND, MAX(created_at), NOW()) AS since_last,
            SUM(created_at > NOW() - INTERVAL 1 HOUR) AS last_hour,
            TIMESTAMPDIFF(
                SECOND, NOW(),
                MIN(CASE WHEN created_at > NOW() - INTERVAL 1 HOUR
                         THEN created_at END) + INTERVAL 1 HOUR
            ) AS hour_reset_in
        FROM otp_verifications
        WHERE contact_value = %s AND otp_type = %s
          AND created_at > NOW() - INTERVAL 1 HOUR
        """,
        (contact_value, otp_type),
    )
    row = cursor.fetchone() or {}
    since_last = row.get("since_last")
    last_hour = int(row.get("last_hour") or 0)

    if since_last is not None and since_last < OTP_RESEND_COOLDOWN_SECONDS:
        wait = OTP_RESEND_COOLDOWN_SECONDS - int(since_last)
        raise OTPRateLimitError(
            f"Tunggu {wait} detik sebelum meminta kode OTP baru.", wait
        )
    if last_hour >= OTP_MAX_PER_HOUR:
        wait = max(int(row.get("hour_reset_in") or 60), 1)
        raise OTPRateLimitError(
            "Terlalu banyak permintaan kode OTP. Coba lagi dalam "
            f"{max(wait // 60, 1)} menit.",
            wait,
        )


def create_otp(
    otp_type: OTPType,
    contact_type: ContactType,
    contact_value: str,
    user_id: Optional[int] = None,
    expiry_minutes: int = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> tuple[str, bool]:
    """
    Create and store OTP in database (only its hash is stored).

    Raises:
        OTPRateLimitError: when the resend cooldown or hourly cap is hit.

    Returns:
        tuple: (otp_code, success)
    """
    if expiry_minutes is None:
        expiry_minutes = OTP_EXPIRY_MINUTES

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        _check_rate_limit(cursor, contact_value, otp_type)

        # Generate OTP code
        otp_code = generate_otp_code()

        # Calculate expiry time (stored as naive UTC, compared as UTC)
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=expiry_minutes)

        # Convert metadata to JSON string
        metadata_json = json.dumps(metadata) if metadata else None

        # Invalidate all previous unused OTP codes for same contact and type
        cursor.execute(
            """
            UPDATE otp_verifications
            SET is_expired = TRUE
            WHERE contact_value = %s
              AND otp_type = %s
              AND is_used = FALSE
              AND is_expired = FALSE
            """,
            (contact_value, otp_type),
        )

        # Insert new OTP (hash only)
        cursor.execute(
            """
            INSERT INTO otp_verifications
                (user_id, otp_type, contact_type, contact_value,
                 otp_code, attempts, expires_at, metadata)
            VALUES (%s, %s, %s, %s, %s, 0, %s, %s)
            """,
            (user_id, otp_type, contact_type, contact_value,
             hash_otp_code(contact_value, otp_type, otp_code),
             expires_at.replace(tzinfo=None), metadata_json),
        )

        conn.commit()
        return (otp_code, True)

    except OTPRateLimitError:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        print(f"Error creating OTP: {e}")
        return ("", False)
    finally:
        cursor.close()
        conn.close()


def verify_otp(
    contact_value: str,
    otp_code: str,
    otp_type: OTPType,
    mark_as_used: bool = True,
    conn=None,
) -> tuple[bool, Optional[Dict[str, Any]]]:
    """
    Verify OTP code against the latest active OTP for contact + type.

    Each wrong guess increments `attempts`; after OTP_MAX_ATTEMPTS the OTP is
    invalidated and a new one must be requested.

    Args:
        mark_as_used: mark the OTP used when valid.
        conn: optional caller connection. When given, the OTP row is locked
            (FOR UPDATE) and NOT committed on success, so the caller can mark it
            used in the same transaction as its own writes (commit/rollback is
            the caller's job). Failed attempts are always committed.

    Returns:
        tuple: (is_valid, otp_data)  - otp_data has "error" on failure.
    """
    own_conn = conn is None
    if own_conn:
        conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    generic_error = {"error": "Kode OTP tidak valid atau sudah kedaluwarsa"}

    try:
        cursor.execute(
            """
            SELECT otp_id, user_id, otp_code, attempts, expires_at, metadata, created_at
            FROM otp_verifications
            WHERE contact_value = %s
              AND otp_type = %s
              AND is_used = FALSE
              AND is_expired = FALSE
            ORDER BY created_at DESC, otp_id DESC
            LIMIT 1
            FOR UPDATE
            """,
            (contact_value, otp_type),
        )
        otp_record = cursor.fetchone()

        if not otp_record:
            conn.commit()
            return (False, generic_error)

        # Expired by time?
        expires_at = otp_record["expires_at"]
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) > expires_at:
            cursor.execute(
                "UPDATE otp_verifications SET is_expired = TRUE WHERE otp_id = %s",
                (otp_record["otp_id"],),
            )
            conn.commit()
            return (False, {"error": "Kode OTP sudah kedaluwarsa. Silakan minta kode baru."})

        attempts = int(otp_record.get("attempts") or 0)
        if attempts >= OTP_MAX_ATTEMPTS:
            cursor.execute(
                "UPDATE otp_verifications SET is_expired = TRUE WHERE otp_id = %s",
                (otp_record["otp_id"],),
            )
            conn.commit()
            return (False, {"error": "Terlalu banyak percobaan. Silakan minta kode OTP baru."})

        expected = otp_record["otp_code"] or ""
        provided = hash_otp_code(contact_value, otp_type, otp_code or "")
        if not hmac.compare_digest(expected, provided):
            attempts += 1
            locked = attempts >= OTP_MAX_ATTEMPTS
            cursor.execute(
                """
                UPDATE otp_verifications
                SET attempts = %s, is_expired = %s
                WHERE otp_id = %s
                """,
                (attempts, 1 if locked else 0, otp_record["otp_id"]),
            )
            conn.commit()
            if locked:
                return (False, {"error": "Terlalu banyak percobaan. Silakan minta kode OTP baru."})
            return (
                False,
                {"error": f"Kode OTP salah. Sisa percobaan: {OTP_MAX_ATTEMPTS - attempts}"},
            )

        # OTP is valid!
        if mark_as_used:
            cursor.execute(
                """
                UPDATE otp_verifications
                SET is_used = TRUE, used_at = NOW()
                WHERE otp_id = %s AND is_used = FALSE
                """,
                (otp_record["otp_id"],),
            )
            if cursor.rowcount != 1:
                if own_conn:
                    conn.rollback()
                return (False, generic_error)
            if own_conn:
                conn.commit()

        metadata = json.loads(otp_record["metadata"]) if otp_record["metadata"] else None

        return (True, {
            "otp_id": otp_record["otp_id"],
            "user_id": otp_record["user_id"],
            "metadata": metadata,
            "created_at": otp_record["created_at"],
        })

    except Exception as e:
        conn.rollback()
        print(f"Error verifying OTP: {e}")
        return (False, {"error": "Gagal memverifikasi kode OTP"})
    finally:
        cursor.close()
        if own_conn:
            conn.close()


def invalidate_otp(
    contact_value: str,
    otp_type: OTPType,
) -> bool:
    """
    Invalidate all unused OTP codes for a contact and type

    Args:
        contact_value: Email or phone number
        otp_type: Type of OTP to invalidate

    Returns:
        bool: Success status
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        cursor.execute(
            """
            UPDATE otp_verifications
            SET is_expired = TRUE
            WHERE contact_value = %s
              AND otp_type = %s
              AND is_used = FALSE
              AND is_expired = FALSE
            """,
            (contact_value, otp_type),
        )

        conn.commit()
        cursor.close()
        conn.close()

        return True

    except Exception as e:
        conn.rollback()
        cursor.close()
        conn.close()
        print(f"Error invalidating OTP: {e}")
        return False


def cleanup_expired_otps(older_than_hours: int = 24) -> int:
    """
    Clean up expired OTP codes older than specified hours

    Args:
        older_than_hours: Delete OTPs older than this many hours

    Returns:
        int: Number of deleted records
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        cutoff_time = datetime.now(timezone.utc) - timedelta(hours=older_than_hours)

        cursor.execute(
            """
            DELETE FROM otp_verifications
            WHERE expires_at < %s
            """,
            (cutoff_time,),
        )

        deleted_count = cursor.rowcount

        conn.commit()
        cursor.close()
        conn.close()

        return deleted_count

    except Exception as e:
        conn.rollback()
        cursor.close()
        conn.close()
        print(f"Error cleaning up OTPs: {e}")
        return 0
