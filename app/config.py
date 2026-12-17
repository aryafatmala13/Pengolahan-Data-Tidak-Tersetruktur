"""Konfigurasi aplikasi. Semua nilai dibaca dari environment variable / file .env."""
import os
from pathlib import Path

try:  # python-dotenv opsional: kalau tidak terpasang, pakai environment biasa
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

BASE_DIR = Path(__file__).resolve().parent.parent


def _env(nama: str, default: str) -> str:
    return os.environ.get(nama, default)


class Settings:
    # --- Basis data ---
    # Lokal : mongodb://localhost:27017
    # Atlas : mongodb+srv://<user>:<password>@<cluster>.mongodb.net
    # Uji   : mongomock://  (database palsu di memori, hanya untuk pengujian)
    MONGO_URI = _env("MONGO_URI", "mongodb://localhost:27017")
    DB_NAME = _env("DB_NAME", "bank_sampah")

    # --- Keamanan ---
    # Kosong = tidak ada autentikasi (hanya untuk pengembangan lokal).
    # Isi dengan string acak panjang saat demo / produksi.
    API_KEY = _env("API_KEY", "")
    MAX_UPLOAD_MB = float(_env("MAX_UPLOAD_MB", "5"))

    # --- Model ---
    MODEL_PATH = Path(_env("MODEL_PATH", str(BASE_DIR / "models" / "model.keras")))
    LABELS_PATH = Path(_env("LABELS_PATH", str(BASE_DIR / "models" / "labels.json")))
    # 1 = server menolak start bila model asli gagal dimuat (disarankan saat produksi)
    REQUIRE_MODEL = _env("REQUIRE_MODEL", "0") == "1"
    # Prediksi dengan confidence di bawah nilai ini dianggap "ragu-ragu"
    CONF_THRESHOLD = float(_env("CONF_THRESHOLD", "0.7"))

    # --- Berkas ---
    UPLOAD_DIR = Path(_env("UPLOAD_DIR", str(BASE_DIR / "uploads")))

    @property
    def max_upload_bytes(self) -> int:
        return int(self.MAX_UPLOAD_MB * 1024 * 1024)


settings = Settings()
