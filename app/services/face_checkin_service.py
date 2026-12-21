"""
Face Check-in Service - pendaftaran wajah member, pengaturan check-in per cabang,
dan alur scan wajah (kiosk + CCTV).

Dipakai oleh:
- app/routers/cms/face.py      (setting cabang, kamera, scan, daftar wajah oleh staff)
- app/routers/member/face.py   (member daftar wajah sendiri)
- app/routers/member/settings.py (metode check-in yang aktif)

ATURAN AKSI (sama untuk kiosk & CCTV, memakai checkin_service supaya identik
dengan scan QR: lock_user, cooldown, membership, cabang):
1. Booking kelas / PT hari ini di cabang ini yang jendela kehadirannya terbuka
   (mulai: jam mulai - *_checkin_before_minutes, sampai: jam selesai sesi)
   → tandai hadir ('class_attended' / 'pt_attended').
2. Selain itu gym: ada check-in gym terbuka → checkout (kiosk & kamera exit saja).
3. Belum check-in & ada booking kelas/PT hari ini di cabang ini dalam jendela kedatangan
   (jam mulai - class_cancel_hours / pt_cancel_hours) → 'class_arrival': booking diberi
   arrived_at; punya membership → check-in gym TANPA potong visit; tanpa membership
   (class pass / PT saja) → hanya dicatat datang. Kehadiran ditandai scheduler
   (job auto_attend) saat jendela kehadiran terbuka.
4. Selain itu → perform_gym_checkin (butuh membership aktif; paket visit hanya terpotong
   sekali per hari).
Kamera exit tanpa check-in gym terbuka: bila member tercatat datang untuk kelas/PT hari ini
→ status 'cooldown' "{nama} sudah tercatat datang untuk kelas" (bukan error), selain itu
'rejected' "{nama} belum check-in".

KIOSK (dengan tantangan liveness "toleh kepala"):
  frame → tepat satu wajah dominan → cocok (≥ face_match_threshold, unggul ≥ 0.05
  dari member lain) → buat sesi {challenge kiri/kanan, baseline yaw, 15 detik}
  → frame berikutnya dengan session_id: member sama + yaw bergeser ≥ 0.25 ke arah
  yang diminta → jalankan aksi.

  Definisi kiri/kanan: dari sudut pandang MEMBER (kiri = kiri member sendiri).
  Pada frame TIDAK di-mirror (gambar mentah kamera depan) menoleh ke kiri member
  membuat hidung bergeser ke KANAN gambar (yaw naik). Bila aplikasi mengirim frame
  yang sudah di-mirror (seperti preview selfie), kirim mirrored=true (atau set
  env FACE_KIOSK_MIRRORED=true) supaya tanda dibalik.

CCTV (tanpa tantangan): ≥ face_cctv_threshold + margin, member sama terdeteksi di
  ≥ 2 frame dalam 6 detik per kamera → aksi sesuai zona kamera:
  entrance = check-in (tidak pernah checkout), exit = checkout saja,
  studio = kehadiran kelas di ruangan kamera saja. Cooldown 60 detik per member per kamera.

Sesi kiosk & tracker CCTV disimpan di memori proses (API berjalan 1 proses).
"""
import logging
import os
import random
import threading
import time
import uuid
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import quote

from fastapi import HTTPException, status

from app.services import checkin_service
from app.services import face_engine as fe

logger = logging.getLogger(__name__)

# ============== Konstanta ==============

ENROLL_MIN_SCORE = 0.8          # skor deteksi minimal sampel pendaftaran
ENROLL_MIN_FACE_PX = 80         # lebar/tinggi wajah minimal (px) untuk pendaftaran
ENROLL_MAX_FILES = 5
ENROLL_MAX_BYTES = 8 * 1024 * 1024

KIOSK_MIN_SCORE = 0.75
KIOSK_MIN_FACE_PX = 60
KIOSK_DOMINANT_RATIO = 0.5      # wajah lain ≥ 50% luas wajah terbesar = "lebih dari satu wajah"
CCTV_MIN_SCORE = 0.7
CCTV_MIN_FACE_PX = 40
CCTV_MAX_FACES = 5

MATCH_MARGIN = 0.05             # selisih minimal dengan member lain terbaik kedua
CHALLENGE_TTL_SECONDS = 15
CHALLENGE_YAW_DELTA = 0.25
CHALLENGE_SIM_RELAX = 0.10      # wajah menoleh → kemiripan turun; ambang dilonggarkan
CHALLENGE_SIM_FLOOR = 0.30
KIOSK_ACTION_COOLDOWN_SECONDS = 60
CCTV_TRACK_WINDOW_SECONDS = 6
CCTV_TRACK_MIN_FRAMES = 2
CCTV_COOLDOWN_SECONDS = 60

DEFAULT_KIOSK_THRESHOLD = 0.40
DEFAULT_CCTV_THRESHOLD = 0.45

KIOSK_MIRRORED_DEFAULT = os.getenv("FACE_KIOSK_MIRRORED", "false").lower() == "true"

FACES_DIR = fe.BASE_DIR / "data" / "faces"

DEFAULT_BRANCH_SETTINGS = {"qr_enabled": True, "face_kiosk_enabled": True, "cctv_enabled": False}

CHALLENGE_MESSAGES = {
    "turn_left": "Tolehkan kepala ke kiri",
    "turn_right": "Tolehkan kepala ke kanan",
}


def _error(code: int, error_code: str, message: str, **extra) -> HTTPException:
    detail = {"error_code": error_code, "message": message}
    detail.update(extra)
    return HTTPException(status_code=code, detail=detail)


def get_setting_float(cursor, key: str, default: float) -> float:
    cursor.execute("SELECT `value` FROM settings WHERE `key` = %s", (key,))
    row = cursor.fetchone()
    try:
        return float(row["value"]) if row and row["value"] is not None else default
    except (TypeError, ValueError):
        return default


def get_thresholds(cursor) -> dict:
    return {
        "kiosk": get_setting_float(cursor, "face_match_threshold", DEFAULT_KIOSK_THRESHOLD),
        "cctv": get_setting_float(cursor, "face_cctv_threshold", DEFAULT_CCTV_THRESHOLD),
    }


# ============== Setting cabang & kamera ==============

def get_branch_checkin_settings(cursor, branch_id: Optional[int]) -> dict:
    """Metode check-in aktif untuk cabang (baris tidak ada = default tabel)."""
    data = dict(DEFAULT_BRANCH_SETTINGS)
    if branch_id:
        cursor.execute(
            "SELECT qr_enabled, face_kiosk_enabled, cctv_enabled FROM branch_checkin_settings WHERE branch_id = %s",
            (branch_id,),
        )
        row = cursor.fetchone()
        if row:
            data = {k: bool(row[k]) for k in DEFAULT_BRANCH_SETTINGS}
    return data


def build_rtsp_url(camera: dict) -> str:
    auth = ""
    if camera.get("username"):
        auth = quote(camera["username"], safe="")
        if camera.get("password"):
            auth += ":" + quote(camera["password"], safe="")
        auth += "@"
    path = (camera.get("stream_path") or "stream2").lstrip("/")
    return f"rtsp://{auth}{camera['ip_address']}:{camera.get('port') or 554}/{path}"


def format_camera(camera: dict, include_rtsp: bool = False) -> dict:
    """Respons kamera: password mentah TIDAK pernah dikembalikan (has_password saja)."""
    data = {
        "id": camera["id"],
        "branch_id": camera.get("branch_id"),
        "name": camera["name"],
        "ip_address": camera["ip_address"],
        "port": camera["port"],
        "username": camera.get("username"),
        "has_password": bool(camera.get("password")),
        "stream_path": camera["stream_path"],
        "zone": camera["zone"],
        "room": camera.get("room"),
        "is_active": bool(camera["is_active"]),
    }
    for key in ("created_at", "updated_at"):
        if key in camera:
            val = camera.get(key)
            data[key] = val.isoformat() if hasattr(val, "isoformat") else val
    if include_rtsp:
        data["rtsp_url"] = build_rtsp_url(camera)
    return data


# ============== Pendaftaran wajah ==============

def face_status(cursor, user_id: int) -> dict:
    cursor.execute("SELECT COUNT(*) AS cnt FROM member_faces WHERE user_id = %s", (user_id,))
    count = cursor.fetchone()["cnt"]
    cursor.execute("SELECT face_consent_at FROM users WHERE id = %s", (user_id,))
    row = cursor.fetchone()
    consent = row["face_consent_at"] if row else None
    return {
        "enrolled": count > 0,
        "sample_count": count,
        "consent_at": consent.isoformat() if consent else None,
    }


def _is_true(value) -> bool:
    return str(value or "").strip().lower() in ("true", "1", "yes")


def enroll_faces(conn, user_id: int, images: List[bytes], consent, actor_user_id: int) -> dict:
    """
    Ganti seluruh sampel wajah user dengan gambar baru (1–5). Per gambar diambil
    wajah terbesar; skor < 0.8 / terlalu kecil → dilewati (masuk daftar errors).
    Tolak bila wajah cocok dengan galeri member LAIN (≥ ambang kiosk).
    """
    if not _is_true(consent):
        raise _error(status.HTTP_400_BAD_REQUEST, "CONSENT_REQUIRED",
                     "Persetujuan penggunaan data wajah diperlukan")
    if not images or len(images) > ENROLL_MAX_FILES:
        raise _error(status.HTTP_400_BAD_REQUEST, "INVALID_FILE_COUNT",
                     f"Kirim 1 sampai {ENROLL_MAX_FILES} foto wajah")

    engine = fe.get_engine()
    cursor = conn.cursor(dictionary=True)
    try:
        kiosk_threshold = get_thresholds(cursor)["kiosk"]
        gallery = fe.get_gallery(cursor)
        conn.commit()  # akhiri snapshot baca

        errors = []
        accepted = []  # (embedding, aligned crop)
        for idx, data in enumerate(images):
            if len(data) > ENROLL_MAX_BYTES:
                errors.append({"index": idx, "message": "Ukuran foto terlalu besar (maks 8MB)"})
                continue
            frame = engine.decode(data)
            if frame is None:
                errors.append({"index": idx, "message": "File bukan gambar yang valid"})
                continue
            faces = engine.detect(frame, detect_width=1280)
            if len(faces) == 0:
                errors.append({"index": idx, "message": "Wajah tidak terdeteksi"})
                continue
            row = max(faces, key=fe.face_area)
            if float(row[14]) < ENROLL_MIN_SCORE:
                errors.append({"index": idx, "message": "Wajah kurang jelas, gunakan foto yang lebih terang"})
                continue
            if row[2] < ENROLL_MIN_FACE_PX or row[3] < ENROLL_MIN_FACE_PX:
                errors.append({"index": idx, "message": "Wajah terlalu kecil, dekatkan kamera"})
                continue
            emb = engine.embed(frame, row)
            others = fe.rank_matches(emb, gallery, exclude_user_id=user_id)
            if others and others[0][1] >= kiosk_threshold:
                raise _error(status.HTTP_409_CONFLICT, "FACE_BELONGS_TO_OTHER",
                             "Wajah ini sudah terdaftar untuk member lain")
            accepted.append((emb, engine.align(frame, row)))

        if not accepted:
            raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, "NO_FACE",
                         "Tidak ada foto dengan wajah yang jelas. Ulangi pengambilan foto.",
                         errors=errors)

        # Simpan crop wajah (112x112) di data/faces/{user_id}/ — tidak dilayani publik
        user_dir = FACES_DIR / str(user_id)
        user_dir.mkdir(parents=True, exist_ok=True)
        new_paths = []
        checkin_service.lock_user(cursor, user_id)
        cursor.execute("SELECT image_path FROM member_faces WHERE user_id = %s", (user_id,))
        old_paths = [r["image_path"] for r in cursor.fetchall() if r["image_path"]]
        cursor.execute("DELETE FROM member_faces WHERE user_id = %s", (user_id,))
        for emb, crop in accepted:
            rel = f"data/faces/{user_id}/{uuid.uuid4().hex}.webp"
            path = fe.BASE_DIR / rel
            # Crop disimpan WebP agar ringan
            if engine.cv2.imwrite(str(path), crop, [engine.cv2.IMWRITE_WEBP_QUALITY, 85]):
                new_paths.append(path)
            else:
                rel = None
            cursor.execute(
                "INSERT INTO member_faces (user_id, embedding, image_path, created_by) VALUES (%s, %s, %s, %s)",
                (user_id, fe.embedding_to_blob(emb), rel, actor_user_id),
            )
        cursor.execute("UPDATE users SET face_consent_at = NOW() WHERE id = %s", (user_id,))
        fe.bump_gallery_version(cursor)
        try:
            conn.commit()
        except Exception:
            for p in new_paths:
                p.unlink(missing_ok=True)
            raise
        _remove_files(old_paths)

        data = face_status(cursor, user_id)
        data["errors"] = errors
        return data
    finally:
        cursor.close()


def delete_faces(conn, user_id: int) -> dict:
    """Hapus semua sampel + file crop, cabut persetujuan."""
    cursor = conn.cursor(dictionary=True)
    try:
        # Urutan lock sama dengan enroll_faces (users → member_faces)
        checkin_service.lock_user(cursor, user_id)
        cursor.execute("SELECT image_path FROM member_faces WHERE user_id = %s", (user_id,))
        paths = [r["image_path"] for r in cursor.fetchall() if r["image_path"]]
        cursor.execute("DELETE FROM member_faces WHERE user_id = %s", (user_id,))
        cursor.execute("UPDATE users SET face_consent_at = NULL WHERE id = %s", (user_id,))
        fe.bump_gallery_version(cursor)
        conn.commit()
        _remove_files(paths)
        return face_status(cursor, user_id)
    finally:
        cursor.close()


def _remove_files(rel_paths: List[str]) -> None:
    for rel in rel_paths:
        try:
            path = (fe.BASE_DIR / rel).resolve()
            if FACES_DIR.resolve() in path.parents:
                path.unlink(missing_ok=True)
        except Exception:
            logger.warning("Gagal menghapus file wajah %s", rel)


# ============== State di memori (sesi kiosk & tracker CCTV) ==============

_state_lock = threading.Lock()
_kiosk_sessions: Dict[str, dict] = {}
_cctv_tracks: Dict[int, Dict[int, List[float]]] = {}
_cctv_cooldown: Dict[tuple, float] = {}


def _purge_state(now: float) -> None:
    for sid in [s for s, v in _kiosk_sessions.items() if v["expires_at"] < now - 60]:
        _kiosk_sessions.pop(sid, None)
    for key in [k for k, ts in _cctv_cooldown.items() if now - ts > CCTV_COOLDOWN_SECONDS]:
        _cctv_cooldown.pop(key, None)


# ============== Helper scan ==============

def _get_member(cursor, user_id: int) -> dict:
    cursor.execute("SELECT id, name, avatar FROM users WHERE id = %s", (user_id,))
    row = cursor.fetchone() or {"id": user_id, "name": "-", "avatar": None}
    return {"id": row["id"], "name": row["name"], "avatar": row["avatar"]}


def _log_scan(conn, *, branch_id, source, camera_id, user_id, similarity, status_, action, message) -> None:
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            INSERT INTO face_scan_logs
            (branch_id, source, camera_id, user_id, similarity, status, action, message)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (branch_id, source, camera_id, user_id,
             round(similarity, 3) if similarity is not None else None,
             status_, action, (message or "")[:255]),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        logger.exception("Gagal menyimpan face_scan_logs")
    finally:
        cursor.close()


def _result(status_: str, message: str, **extra) -> dict:
    data = {"status": status_, "message": message}
    for k, v in extra.items():
        if v is not None:
            data[k] = v
    return data


def _format_duration(minutes: int) -> str:
    if minutes < 60:
        return f"Durasi {minutes} menit"
    return f"Durasi {minutes // 60} jam {minutes % 60} menit"


def _recent_kiosk_action(cursor, user_id: int):
    cursor.execute(
        """
        SELECT action FROM face_scan_logs
        WHERE user_id = %s AND status = 'matched' AND created_at >= %s
        ORDER BY id DESC LIMIT 1
        """,
        (user_id, datetime.now() - timedelta(seconds=KIOSK_ACTION_COOLDOWN_SECONDS)),
    )
    return cursor.fetchone()


ACTION_DONE_TEXT = {
    "gym_checkin": "check-in",
    "gym_checkout": "check-out",
    "class_attended": "mencatat kehadiran kelas",
    "pt_attended": "mencatat kehadiran PT",
    "class_arrival": "tercatat datang untuk kelas",
}


def _try_booking_attendance(cursor, user_id: int, branch_id: int, actor_user_id: int,
                            *, include_pt: bool = True, room: Optional[str] = None) -> Optional[dict]:
    """Tandai hadir booking kelas/PT pertama yang jendelanya terbuka. None = tidak ada."""
    it = checkin_service.attend_open_booking(
        cursor, user_id, branch_id, actor_user_id=actor_user_id, method="face", via="wajah",
        include_pt=include_pt, room=room,
    )
    if not it:
        return None
    if it["kind"] == "class":
        return {"action": "class_attended", "detail": it["label"],
                "message_tpl": "Kehadiran kelas {class_name} tercatat, {name}!", "class_name": it["name"]}
    return {"action": "pt_attended", "detail": it["name"],
            "message_tpl": "Kehadiran PT tercatat, {name}!"}


def perform_face_action(conn, user_id: int, branch_id: int, actor_user_id: int, mode: str,
                        room: Optional[str] = None) -> dict:
    """
    Jalankan aksi check-in untuk member yang sudah dikenali.
    mode: 'kiosk' | 'entrance' | 'exit' | 'studio'.
    Return dict {status, action?, message, detail?} — status 'matched' | 'rejected' | 'cooldown'.
    """
    cursor = conn.cursor(dictionary=True)
    try:
        # Lock dulu baru baca: semua cek (check-in terbuka, cooldown, visit)
        # melihat data terbaru walau QR/kamera lain memproses user yang sama
        checkin_service.lock_user(cursor, user_id)
        member = _get_member(cursor, user_id)
        first = member["name"]

        # 1) Kehadiran kelas / PT
        if mode != "exit":
            booked = _try_booking_attendance(
                cursor, user_id, branch_id, actor_user_id,
                include_pt=(mode != "studio"), room=room if mode == "studio" else None,
            )
            if booked:
                conn.commit()
                return {"status": "matched", "action": booked["action"], "detail": booked["detail"],
                        "message": booked["message_tpl"].format(name=first, class_name=booked.get("class_name", ""))}
        if mode == "studio":
            conn.rollback()
            return {"status": "rejected", "message": f"Tidak ada kelas yang bisa dicatat untuk {first} di studio ini"}

        # 2) Gym
        open_gym = checkin_service.get_open_gym_checkin(cursor, user_id)
        if open_gym:
            if mode == "entrance":
                conn.rollback()
                return {"status": "cooldown", "message": f"{first} sudah check-in"}
            checkout_time = checkin_service.perform_gym_checkout(cursor, open_gym)
            conn.commit()
            minutes = int((checkout_time - open_gym["checkin_time"]).total_seconds() / 60)
            return {"status": "matched", "action": "gym_checkout", "detail": _format_duration(minutes),
                    "message": f"Sampai jumpa, {first}! Check-out berhasil"}
        if mode == "exit":
            arrived = checkin_service.find_arrived_booking(cursor, user_id, branch_id)
            conn.rollback()
            if arrived:
                # Datang untuk kelas/PT tanpa check-in gym (class pass / PT saja) → bukan error
                what = "kelas" if arrived["kind"] == "class" else "sesi PT"
                return {"status": "cooldown", "detail": arrived["label"],
                        "message": f"{first} sudah tercatat datang untuk {what}"}
            return {"status": "rejected", "message": f"{first} belum check-in"}

        # 3) Datang untuk kelas/PT (jendela kedatangan, jendela kehadiran belum terbuka)
        arrival = checkin_service.record_class_arrival(cursor, user_id, branch_id)
        if arrival:
            checkin_service.class_arrival_gym_checkin(
                cursor, user_id, branch_id, actor_user_id, method="face", subject="member",
            )
            conn.commit()
            return {"status": "matched", "action": "class_arrival", "detail": arrival["label"],
                    "message": checkin_service.arrival_message(first, arrival)}

        # 4) Check-in gym biasa
        result = checkin_service.perform_gym_checkin(
            cursor, user_id, branch_id, actor_user_id, method="face", subject="member",
        )
        conn.commit()
        detail = result["membership"]["package_name"]
        if result["visit_note"]:
            detail += f" ({result['visit_note']})"
        return {"status": "matched", "action": "gym_checkin", "detail": detail,
                "message": f"Selamat datang, {first}! Check-in berhasil"}
    except HTTPException as e:
        conn.rollback()
        detail = e.detail if isinstance(e.detail, dict) else {"message": str(e.detail)}
        code = detail.get("error_code")
        return {"status": "cooldown" if code == "CHECKIN_COOLDOWN" else "rejected",
                "message": detail.get("message") or "Check-in ditolak"}
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()


# ============== Scan ==============

def _filter_faces(faces, min_score: float, min_px: int) -> list:
    rows = [f for f in faces if float(f[14]) >= min_score and f[2] >= min_px and f[3] >= min_px]
    rows.sort(key=fe.face_area, reverse=True)
    return rows


def scan_face(conn, *, image: bytes, source: str, branch_id: int, actor_user_id: int,
              camera_id: Optional[int] = None, session_id: Optional[str] = None,
              mirrored: Optional[bool] = None) -> dict:
    if source not in ("kiosk", "cctv"):
        raise _error(status.HTTP_400_BAD_REQUEST, "INVALID_SOURCE", "source harus 'kiosk' atau 'cctv'")

    engine = fe.get_engine()
    frame = engine.decode(image)
    if frame is None:
        raise _error(status.HTTP_400_BAD_REQUEST, "INVALID_IMAGE", "File bukan gambar yang valid")

    cursor = conn.cursor(dictionary=True)
    try:
        settings = get_branch_checkin_settings(cursor, branch_id)
        camera = None
        if source == "kiosk":
            if not settings["face_kiosk_enabled"]:
                raise _error(status.HTTP_400_BAD_REQUEST, "FACE_KIOSK_DISABLED",
                             "Check-in wajah (kiosk) dinonaktifkan untuk cabang ini")
        else:
            if not settings["cctv_enabled"]:
                raise _error(status.HTTP_400_BAD_REQUEST, "CCTV_DISABLED",
                             "Check-in CCTV dinonaktifkan untuk cabang ini")
            if not camera_id:
                raise _error(status.HTTP_400_BAD_REQUEST, "CAMERA_REQUIRED", "camera_id wajib untuk source cctv")
            cursor.execute("SELECT * FROM branch_cameras WHERE id = %s", (camera_id,))
            camera = cursor.fetchone()
            if not camera or camera["branch_id"] != branch_id:
                raise _error(status.HTTP_404_NOT_FOUND, "CAMERA_NOT_FOUND", "Kamera tidak ditemukan di cabang ini")
            if not camera["is_active"]:
                raise _error(status.HTTP_400_BAD_REQUEST, "CAMERA_INACTIVE", "Kamera sedang nonaktif")
        thresholds = get_thresholds(cursor)
        gallery = fe.get_gallery(cursor)
        conn.commit()  # akhiri snapshot baca sebelum transaksi aksi
    finally:
        cursor.close()

    if source == "kiosk":
        return _scan_kiosk(conn, engine, frame, gallery, thresholds["kiosk"], branch_id, actor_user_id,
                           session_id, KIOSK_MIRRORED_DEFAULT if mirrored is None else mirrored)
    return _scan_cctv(conn, engine, frame, gallery, thresholds["cctv"], branch_id, actor_user_id, camera)


def _scan_kiosk(conn, engine, frame, gallery, threshold, branch_id, actor_user_id, session_id, mirrored) -> dict:
    log = dict(branch_id=branch_id, source="kiosk", camera_id=None)
    now = time.time()

    session = None
    if session_id:
        with _state_lock:
            _purge_state(now)
            session = _kiosk_sessions.get(session_id)
        if not session or session["branch_id"] != branch_id or session["expires_at"] < now:
            with _state_lock:
                _kiosk_sessions.pop(session_id, None)
            res = _result("rejected", "Waktu habis, ulangi")
            _log_scan(conn, **log, user_id=session["user_id"] if session else None, similarity=None,
                      status_="rejected", action=None, message=res["message"])
            return res

    faces = _filter_faces(engine.detect(frame, detect_width=640), KIOSK_MIN_SCORE, KIOSK_MIN_FACE_PX)
    sess_extra = {}
    if session:
        sess_extra = {"session_id": session_id, "challenge": session["challenge"]}
    if not faces:
        return _result("no_face", "Wajah tidak terdeteksi. Posisikan wajah di depan kamera.", **sess_extra)
    dominant = [f for f in faces if fe.face_area(f) >= KIOSK_DOMINANT_RATIO * fe.face_area(faces[0])]
    if len(dominant) > 1:
        res = _result("multiple_faces",
                      "Terdeteksi lebih dari satu wajah. Pastikan hanya satu orang di depan kamera.", **sess_extra)
        _log_scan(conn, **log, user_id=None, similarity=None, status_="multiple_faces", action=None,
                  message=res["message"])
        return res

    row = faces[0]
    emb = engine.embed(frame, row)
    yaw = fe.estimate_yaw(row)

    # ── Frame lanjutan dalam sesi tantangan ──
    if session:
        uid = session["user_id"]
        ranked = fe.rank_matches(emb, gallery)
        sims = dict(ranked)
        own_sim = sims.get(uid, 0.0)
        other = next(((u, s) for u, s in ranked if u != uid), (None, 0.0))
        cursor = conn.cursor(dictionary=True)
        try:
            member = _get_member(cursor, uid)
        finally:
            cursor.close()
        if other[0] is not None and other[1] >= threshold and other[1] > own_sim:
            with _state_lock:
                _kiosk_sessions.pop(session_id, None)
            res = _result("rejected", "Wajah berbeda, ulangi", similarity=round(own_sim, 3))
            _log_scan(conn, **log, user_id=uid, similarity=own_sim, status_="rejected", action=None,
                      message=res["message"])
            return res
        relaxed = max(CHALLENGE_SIM_FLOOR, threshold - CHALLENGE_SIM_RELAX)
        sign = 1.0 if session["challenge"] == "turn_left" else -1.0
        if mirrored:
            sign = -sign
        delta = (yaw - session["baseline_yaw"]) * sign
        if own_sim < relaxed or delta < CHALLENGE_YAW_DELTA:
            return _result("challenge", CHALLENGE_MESSAGES[session["challenge"]], member=member,
                           similarity=round(own_sim, 3), **sess_extra)

        with _state_lock:
            if _kiosk_sessions.pop(session_id, None) is None:
                # Sesi sudah dipakai request lain (frame ganda) → jangan proses dua kali
                return _result("cooldown", f"{member['name']} sedang diproses", member=member)
        out = perform_face_action(conn, uid, branch_id, actor_user_id, mode="kiosk")
        res = _result(out["status"], out["message"], member=member, similarity=round(own_sim, 3),
                      action=out.get("action"), detail=out.get("detail"))
        _log_scan(conn, **log, user_id=uid, similarity=own_sim, status_=out["status"],
                  action=out.get("action"), message=out["message"])
        return res

    # ── Frame pertama: kenali → buat tantangan ──
    uid, best_sim, _second = fe.best_match(emb, gallery, threshold, MATCH_MARGIN)
    if uid is None:
        res = _result("unknown", "Wajah tidak dikenali. Daftarkan wajah atau gunakan QR.")
        _log_scan(conn, **log, user_id=None, similarity=best_sim, status_="unknown", action=None,
                  message=res["message"])
        return res

    cursor = conn.cursor(dictionary=True)
    try:
        member = _get_member(cursor, uid)
        recent = _recent_kiosk_action(cursor, uid)
        conn.commit()
    finally:
        cursor.close()
    if recent:
        done = ACTION_DONE_TEXT.get(recent["action"], "check-in")
        res = _result("cooldown", f"{member['name']} baru saja {done}. Coba lagi sebentar lagi.",
                      member=member, similarity=round(best_sim, 3))
        _log_scan(conn, **log, user_id=uid, similarity=best_sim, status_="cooldown", action=None,
                  message=res["message"])
        return res

    challenge = random.choice(["turn_left", "turn_right"])
    new_sid = uuid.uuid4().hex
    with _state_lock:
        _purge_state(now)
        _kiosk_sessions[new_sid] = {
            "user_id": uid, "challenge": challenge, "baseline_yaw": yaw,
            "branch_id": branch_id, "expires_at": now + CHALLENGE_TTL_SECONDS,
        }
    res = _result("challenge", CHALLENGE_MESSAGES[challenge], session_id=new_sid, challenge=challenge,
                  member=member, similarity=round(best_sim, 3))
    _log_scan(conn, **log, user_id=uid, similarity=best_sim, status_="challenge", action=None,
              message=res["message"])
    return res


CCTV_ZONE_MODE = {"entrance": "entrance", "exit": "exit", "studio": "studio"}


def _scan_cctv(conn, engine, frame, gallery, threshold, branch_id, actor_user_id, camera) -> dict:
    cam_id = camera["id"]
    log = dict(branch_id=branch_id, source="cctv", camera_id=cam_id)
    now = time.time()

    faces = _filter_faces(engine.detect(frame, detect_width=640), CCTV_MIN_SCORE, CCTV_MIN_FACE_PX)
    if not faces:
        return _result("no_face", "Wajah tidak terdeteksi")

    matched = []  # (uid, sim)
    best_unknown = 0.0
    for row in faces[:CCTV_MAX_FACES]:
        uid, sim, _second = fe.best_match(engine.embed(frame, row), gallery, threshold, MATCH_MARGIN)
        if uid is None:
            best_unknown = max(best_unknown, sim)
        elif uid not in [m[0] for m in matched]:
            matched.append((uid, sim))
    if not matched:
        res = _result("unknown", "Wajah tidak dikenali")
        _log_scan(conn, **log, user_id=None, similarity=best_unknown, status_="unknown", action=None,
                  message=res["message"])
        return res
    matched.sort(key=lambda m: m[1], reverse=True)

    confirmed = None
    cooldown_uids = set()
    with _state_lock:
        _purge_state(now)
        tracks = _cctv_tracks.setdefault(cam_id, {})
        for uid in list(tracks):
            tracks[uid] = [t for t in tracks[uid] if now - t <= CCTV_TRACK_WINDOW_SECONDS]
            if not tracks[uid]:
                tracks.pop(uid)
        for uid, sim in matched:
            if now - _cctv_cooldown.get((cam_id, uid), 0.0) < CCTV_COOLDOWN_SECONDS:
                cooldown_uids.add(uid)
                continue
            hits = tracks.setdefault(uid, [])
            hits.append(now)
            if confirmed is None and len(hits) >= CCTV_TRACK_MIN_FRAMES:
                confirmed = (uid, sim)
        if confirmed:
            tracks.pop(confirmed[0], None)
            # Cooldown dipasang sebelum aksi supaya frame paralel tidak memproses ganda
            _cctv_cooldown[(cam_id, confirmed[0])] = now

    if confirmed:
        uid, sim = confirmed
        mode = CCTV_ZONE_MODE.get(camera["zone"], "entrance")
        out = perform_face_action(conn, uid, branch_id, actor_user_id, mode=mode, room=camera.get("room"))
        cursor = conn.cursor(dictionary=True)
        try:
            member = _get_member(cursor, uid)
        finally:
            cursor.close()
        res = _result(out["status"], out["message"], member=member, similarity=round(sim, 3),
                      action=out.get("action"), detail=out.get("detail"))
        _log_scan(conn, **log, user_id=uid, similarity=sim, status_=out["status"],
                  action=out.get("action"), message=out["message"])
        return res

    # Belum terkonfirmasi: tampilkan member pertama yang sedang dilacak, atau cooldown
    tracking = [m for m in matched if m[0] not in cooldown_uids]
    cursor = conn.cursor(dictionary=True)
    try:
        if tracking:
            uid, sim = tracking[0]
            member = _get_member(cursor, uid)
            res = _result("tracking", f"Mengenali {member['name']}...", member=member, similarity=round(sim, 3))
            st = "tracking"
        else:
            uid, sim = matched[0]
            member = _get_member(cursor, uid)
            res = _result("cooldown", f"{member['name']} sudah diproses", member=member, similarity=round(sim, 3))
            st = "cooldown"
    finally:
        cursor.close()
    _log_scan(conn, **log, user_id=uid, similarity=sim, status_=st, action=None, message=res["message"])
    return res
