"""
Face Engine - deteksi & pengenalan wajah (porting dari tapo-api/app/engine.py).

- Deteksi : OpenCV cv2.FaceDetectorYN (YuNet)  -> bbox + 5 landmark + skor
- Embedding: OpenCV cv2.FaceRecognizerSF (SFace) -> vektor 128-d, dinormalisasi L2,
             kemiripan = cosine (dot product), ambang dasar SFace 0.363.

Model dimuat SEKALI per proses (lazy, saat pertama dipakai). Galeri embedding
(member_faces) di-cache di memori dan dimuat ulang bila setting
`face_gallery_version` berubah (dinaikkan setiap daftar/hapus wajah), sehingga
aman untuk beberapa worker.
"""
import logging
import os
import threading
from pathlib import Path
from typing import Dict, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent.parent
MODELS_DIR = Path(os.getenv("FACE_MODELS_DIR", str(BASE_DIR / "models")))
DETECTOR_MODEL = "face_detection_yunet_2023mar.onnx"
RECOGNIZER_MODEL = "face_recognition_sface_2021dec.onnx"

# Ambang skor minimum detektor (filter lebih ketat dilakukan per kasus)
DETECTOR_SCORE_THRESHOLD = 0.6
EMBEDDING_DIM = 128


class FaceEngine:
    """YuNet + SFace. Model DNN OpenCV tidak thread-safe → semua inferensi di bawah lock."""

    def __init__(self):
        import cv2

        det_path = MODELS_DIR / DETECTOR_MODEL
        rec_path = MODELS_DIR / RECOGNIZER_MODEL
        if not det_path.exists() or not rec_path.exists():
            raise RuntimeError(f"Model wajah tidak ditemukan di {MODELS_DIR}")
        self.cv2 = cv2
        self.detector = cv2.FaceDetectorYN.create(str(det_path), "", (320, 320), DETECTOR_SCORE_THRESHOLD)
        self.recognizer = cv2.FaceRecognizerSF.create(str(rec_path), "")
        self._lock = threading.Lock()

    def decode(self, data: bytes) -> Optional[np.ndarray]:
        """Bytes JPEG/PNG → frame BGR (None bila bukan gambar)."""
        if not data:
            return None
        arr = np.frombuffer(data, dtype=np.uint8)
        return self.cv2.imdecode(arr, self.cv2.IMREAD_COLOR)

    def detect(self, frame: np.ndarray, detect_width: Optional[int] = 640) -> np.ndarray:
        """Array (N, 15): bbox(4) + 5 landmark(10) + skor, dalam koordinat frame asli."""
        h, w = frame.shape[:2]
        scale = 1.0
        img = frame
        if detect_width and w > detect_width:
            scale = w / detect_width
            img = self.cv2.resize(frame, (detect_width, round(h / scale)))

        with self._lock:
            self.detector.setInputSize((img.shape[1], img.shape[0]))
            _, faces = self.detector.detect(img)

        if faces is None:
            return np.empty((0, 15), np.float32)
        faces = faces.copy()
        faces[:, :14] *= scale
        return faces

    def align(self, frame: np.ndarray, face_row: np.ndarray) -> np.ndarray:
        with self._lock:
            return self.recognizer.alignCrop(frame, face_row)

    def embed(self, frame: np.ndarray, face_row: np.ndarray) -> np.ndarray:
        with self._lock:
            aligned = self.recognizer.alignCrop(frame, face_row)
            feat = self.recognizer.feature(aligned)
        feat = feat.flatten().astype(np.float32)
        return feat / (np.linalg.norm(feat) + 1e-9)


_engine: Optional[FaceEngine] = None
_engine_lock = threading.Lock()


def get_engine() -> FaceEngine:
    """Lazy-load engine sekali per proses."""
    global _engine
    if _engine is None:
        with _engine_lock:
            if _engine is None:
                logger.info("Memuat model wajah YuNet + SFace dari %s", MODELS_DIR)
                _engine = FaceEngine()
    return _engine


# ============== Geometri wajah ==============

def face_area(row: np.ndarray) -> float:
    return float(row[2] * row[3])


def estimate_yaw(row: np.ndarray) -> float:
    """
    Perkiraan yaw dari 5 landmark YuNet: posisi x hidung relatif terhadap titik
    tengah kedua mata, dinormalisasi jarak antar mata (koordinat GAMBAR).

    Landmark YuNet: [4:6] mata kanan-subjek (kiri gambar), [6:8] mata kiri-subjek,
    [8:10] hidung. Nilai ~0 = menghadap kamera. Pada gambar TIDAK di-mirror,
    member menoleh ke KIRI-nya → hidung bergeser ke kanan gambar → yaw naik (+).
    """
    rx, ry, lx, ly, nx = row[4], row[5], row[6], row[7], row[8]
    eye_dist = float(np.hypot(lx - rx, ly - ry))
    if eye_dist < 1e-3:
        return 0.0
    mid_x = (rx + lx) / 2.0
    return float((nx - mid_x) / eye_dist)


# ============== Galeri (cache per proses) ==============

def embedding_to_blob(emb: np.ndarray) -> bytes:
    return np.asarray(emb, dtype=np.float32).reshape(EMBEDDING_DIM).tobytes()


def blob_to_embedding(blob: bytes) -> Optional[np.ndarray]:
    if not blob or len(blob) != EMBEDDING_DIM * 4:
        return None
    return np.frombuffer(blob, dtype=np.float32).copy()


_gallery: Dict[int, np.ndarray] = {}
_gallery_version: Optional[str] = None
_gallery_lock = threading.Lock()


def _read_gallery_version(cursor) -> str:
    cursor.execute("SELECT `value` FROM settings WHERE `key` = 'face_gallery_version'")
    row = cursor.fetchone()
    return str(row["value"]) if row else "0"


def get_gallery(cursor) -> Dict[int, np.ndarray]:
    """user_id → matriks (N, 128). Dimuat ulang bila face_gallery_version berubah."""
    global _gallery, _gallery_version
    version = _read_gallery_version(cursor)
    if version == _gallery_version:
        return _gallery
    with _gallery_lock:
        if version == _gallery_version:
            return _gallery
        cursor.execute(
            """
            SELECT mf.user_id, mf.embedding
            FROM member_faces mf
            JOIN users u ON u.id = mf.user_id AND u.is_active = 1
            """
        )
        grouped: Dict[int, list] = {}
        for row in cursor.fetchall():
            emb = blob_to_embedding(row["embedding"])
            if emb is not None:
                grouped.setdefault(row["user_id"], []).append(emb)
        _gallery = {uid: np.stack(vecs) for uid, vecs in grouped.items()}
        _gallery_version = version
        logger.info("Galeri wajah dimuat: %d member (versi %s)", len(_gallery), version)
        return _gallery


def bump_gallery_version(cursor) -> None:
    """Panggil di transaksi yang sama dengan perubahan member_faces."""
    cursor.execute(
        "UPDATE settings SET `value` = CAST(CAST(`value` AS UNSIGNED) + 1 AS CHAR), updated_at = NOW() "
        "WHERE `key` = 'face_gallery_version'"
    )
    if cursor.rowcount == 0:
        cursor.execute(
            "INSERT INTO settings (`key`, `value`, `type`, `description`) "
            "VALUES ('face_gallery_version', '2', 'number', 'Versi galeri wajah')"
        )


def rank_matches(emb: np.ndarray, gallery: Dict[int, np.ndarray],
                 exclude_user_id: Optional[int] = None) -> list:
    """List (user_id, similarity) terurut menurun; similarity = max cosine per member."""
    scores = []
    for uid, vectors in gallery.items():
        if exclude_user_id is not None and uid == exclude_user_id:
            continue
        scores.append((uid, float(np.max(vectors @ emb))))
    scores.sort(key=lambda s: s[1], reverse=True)
    return scores


def best_match(emb: np.ndarray, gallery: Dict[int, np.ndarray], threshold: float,
               margin: float) -> Tuple[Optional[int], float, float]:
    """
    (user_id | None, best_sim, second_sim). Cocok bila best ≥ threshold DAN unggul
    ≥ margin dari member lain terbaik kedua (mencegah salah orang yang mirip).
    """
    ranked = rank_matches(emb, gallery)
    if not ranked:
        return None, 0.0, 0.0
    best_uid, best_sim = ranked[0]
    second_sim = ranked[1][1] if len(ranked) > 1 else 0.0
    if best_sim < threshold or (best_sim - second_sim) < margin:
        return None, best_sim, second_sim
    return best_uid, best_sim, second_sim
