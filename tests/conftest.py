"""Konfigurasi pengujian: pakai database palsu di memori dan model dummy."""
import os
import tempfile

os.environ["MONGO_URI"] = "mongomock://"
os.environ["DB_NAME"] = "bank_sampah_test"
os.environ["UPLOAD_DIR"] = tempfile.mkdtemp()
os.environ["MODEL_PATH"] = "/tidak/ada/model.keras"
os.environ["API_KEY"] = ""
