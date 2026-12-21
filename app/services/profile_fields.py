"""Field profil opsional member (tanggal lahir, gender, alamat, kontak darurat,
catatan kesehatan) — satu aturan untuk endpoint member & CMS.

Aturan: field yang tidak dikirim (None) tidak diubah; string kosong berarti
dikosongkan (NULL), jadi member bisa menghapus data opsionalnya.
"""
from datetime import date, datetime
from typing import Optional

from fastapi import HTTPException, status
from pydantic import BaseModel, Field

# Kolom yang ikut di-SELECT untuk detail profil
PROFILE_SELECT = (
    "u.address, u.date_of_birth, u.gender, "
    "u.emergency_contact_name, u.emergency_contact_phone, u.health_notes"
)


class OptionalProfileFields(BaseModel):
    address: Optional[str] = Field(None, max_length=500)
    birth_date: Optional[str] = Field(None, description="YYYY-MM-DD, kosong = hapus")
    gender: Optional[str] = Field(None, pattern=r"^(male|female)?$")
    emergency_contact_name: Optional[str] = Field(None, max_length=100)
    emergency_contact_phone: Optional[str] = Field(None, pattern=r"^([0-9+\-\s]{8,20})?$")
    health_notes: Optional[str] = Field(None, max_length=1000)


def _blank_to_null(value: str) -> Optional[str]:
    value = value.strip()
    return value or None


def _parse_birth_date(value: str) -> Optional[date]:
    value = value.strip()
    if not value:
        return None
    try:
        parsed = datetime.strptime(value[:10], "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error_code": "INVALID_BIRTH_DATE", "message": "Format tanggal lahir tidak valid"},
        )
    if parsed > date.today() or parsed.year < 1900:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error_code": "INVALID_BIRTH_DATE", "message": "Tanggal lahir tidak valid"},
        )
    return parsed


def apply_optional_profile_fields(request: OptionalProfileFields, update_fields: list, params: list) -> None:
    """Tambahkan SET untuk field opsional yang dikirim ke query UPDATE users."""
    if request.address is not None:
        update_fields.append("address = %s")
        params.append(_blank_to_null(request.address))
    if request.birth_date is not None:
        update_fields.append("date_of_birth = %s")
        params.append(_parse_birth_date(request.birth_date))
    if request.gender is not None:
        update_fields.append("gender = %s")
        params.append(request.gender or None)
    if request.emergency_contact_name is not None:
        update_fields.append("emergency_contact_name = %s")
        params.append(_blank_to_null(request.emergency_contact_name))
    if request.emergency_contact_phone is not None:
        update_fields.append("emergency_contact_phone = %s")
        params.append(_blank_to_null(request.emergency_contact_phone))
    if request.health_notes is not None:
        update_fields.append("health_notes = %s")
        params.append(_blank_to_null(request.health_notes))


def format_profile_fields(user: dict) -> None:
    """Serialisasi tanggal lahir ke string ISO (YYYY-MM-DD)."""
    dob = user.get("date_of_birth")
    if isinstance(dob, (date, datetime)):
        user["date_of_birth"] = dob.isoformat()[:10]
