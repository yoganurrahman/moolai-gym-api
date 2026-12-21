"""
Helper konversi gambar ke WebP.

Semua upload gambar (images, bukti bayar, dll) dikonversi ke WebP agar ringan:
- orientasi EXIF diterapkan (foto HP tidak miring),
- sisi terpanjang diperkecil maksimal MAX_SIDE px,
- disimpan WEBP quality=80 method=6 (transparansi dipertahankan bila ada).
"""
import io
import os
from typing import Optional, Tuple

from PIL import Image, ImageOps, UnidentifiedImageError

WEBP_MIME = "image/webp"
WEBP_EXT = ".webp"
MAX_SIDE = 2000
WEBP_QUALITY = 80
WEBP_METHOD = 6

# Tipe yang diterima dari client (semua akan dikonversi ke WebP)
ACCEPTED_MIME_TYPES = ["image/jpeg", "image/jpg", "image/pjpeg", "image/png", "image/webp", "image/gif"]
# Beberapa client (mis. Flutter/multipart) mengirim tipe generik — isi file tetap divalidasi oleh Pillow
GENERIC_MIME_TYPES = ["application/octet-stream", "binary/octet-stream", ""]
HEIC_MIME_TYPES = ["image/heic", "image/heif", "image/heic-sequence", "image/heif-sequence"]
HEIC_EXTS = [".heic", ".heif"]

# Format hasil deteksi Pillow yang boleh diproses
_ALLOWED_PIL_FORMATS = {"JPEG", "MPO", "PNG", "WEBP", "GIF"}


class ImageConvertError(ValueError):
    """Error validasi/konversi gambar — pesan sudah dalam Bahasa Indonesia."""

    def __init__(self, message: str, error_code: str = "INVALID_FILE_TYPE"):
        super().__init__(message)
        self.message = message
        self.error_code = error_code


def validate_upload_type(content_type: Optional[str], filename: Optional[str] = None) -> None:
    """Cek awal tipe file dari header upload. Raise ImageConvertError bila ditolak."""
    ct = (content_type or "").lower().strip()
    ext = os.path.splitext(filename or "")[1].lower()
    if ct in HEIC_MIME_TYPES or ext in HEIC_EXTS:
        raise ImageConvertError(
            "Format HEIC/HEIF belum didukung. Silakan ubah ke JPG/PNG terlebih dahulu "
            "(di iPhone: Pengaturan > Kamera > Format > Paling Kompatibel)."
        )
    if ct not in ACCEPTED_MIME_TYPES and ct not in GENERIC_MIME_TYPES:
        raise ImageConvertError("Tipe file tidak didukung. Format yang diizinkan: JPG, PNG, WebP, GIF")


def webp_filename(original_name: Optional[str], fallback: str = "image") -> str:
    """Ganti ekstensi nama file asli menjadi .webp (untuk kolom file_name)."""
    base = os.path.splitext(os.path.basename(original_name or ""))[0] or fallback
    return f"{base}{WEBP_EXT}"


def _normalize_mode(img: Image.Image) -> Image.Image:
    """RGB, atau RGBA bila gambar punya transparansi."""
    has_alpha = img.mode in ("RGBA", "LA", "PA") or (
        img.mode == "P" and "transparency" in img.info
    )
    if has_alpha:
        return img if img.mode == "RGBA" else img.convert("RGBA")
    return img if img.mode == "RGB" else img.convert("RGB")


def _downscale(img: Image.Image, max_side: int) -> Image.Image:
    if max_side and max(img.size) > max_side:
        img = img.copy()
        img.thumbnail((max_side, max_side), Image.LANCZOS)
    return img


def convert_to_webp(
    data: bytes,
    max_side: int = MAX_SIDE,
    quality: int = WEBP_QUALITY,
) -> Tuple[bytes, int, int]:
    """
    Konversi bytes gambar (JPG/PNG/WebP/GIF) ke WebP.
    Return (webp_bytes, width, height). Raise ImageConvertError bila bukan gambar valid.
    """
    if not data:
        raise ImageConvertError("File gambar kosong")
    try:
        img = Image.open(io.BytesIO(data))
        img_format = (img.format or "").upper()
        if img_format not in _ALLOWED_PIL_FORMATS:
            raise ImageConvertError("Tipe file tidak didukung. Format yang diizinkan: JPG, PNG, WebP, GIF")

        out = io.BytesIO()
        if getattr(img, "is_animated", False) and getattr(img, "n_frames", 1) > 1:
            # GIF/WebP animasi → WebP animasi (orientasi EXIF jarang ada di animasi)
            frames, durations = [], []
            for i in range(img.n_frames):
                img.seek(i)
                frame = _downscale(_normalize_mode(img.convert("RGBA")), max_side)
                frames.append(frame)
                durations.append(img.info.get("duration", 100))
            frames[0].save(
                out, format="WEBP", save_all=True, append_images=frames[1:],
                duration=durations, loop=img.info.get("loop", 0),
                quality=quality, method=WEBP_METHOD,
            )
            width, height = frames[0].size
        else:
            img.load()
            img = ImageOps.exif_transpose(img)
            img = _downscale(_normalize_mode(img), max_side)
            img.save(out, format="WEBP", quality=quality, method=WEBP_METHOD)
            width, height = img.size
        return out.getvalue(), width, height
    except ImageConvertError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError):
        raise ImageConvertError("File bukan gambar yang valid atau rusak")
