"""Pembungkus model klasifikasi.

KONTRAK MODEL (penting untuk notebook pelatihan):
  1. Simpan model Keras ke  models/model.keras
  2. Simpan urutan kelas ke models/labels.json, mis. ["plastik","kertas","logam","kaca","organik","residu"]
     (urutan = indeks output model)
  3. Input model : gambar RGB 224x224, tipe float32, nilai piksel 0-255 (BELUM dinormalisasi).
     Normalisasi (mis. Rescaling atau mobilenet_v2.preprocess_input) HARUS menjadi lapisan di
     dalam model, supaya API tidak perlu tahu cara preprocessing-nya.
  4. Output model: vektor softmax berukuran jumlah kelas.

Bila model belum ada, kelas ini berjalan dalam mode "dummy": hasilnya ACAK (deterministik per gambar)
dan setiap respons diberi tanda mode_model="dummy". Jangan dipakai untuk menilai kinerja model.
"""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

import numpy as np
from PIL import Image

from .services import KELAS

log = logging.getLogger("bank_sampah.ml")
UKURAN_INPUT = (224, 224)


class Classifier:
    def __init__(self, model_path: Path, labels_path: Path, require: bool = False):
        self.labels: list[str] = list(KELAS)
        self.mode = "dummy"
        self._model = None
        try:
            self._muat(Path(model_path), Path(labels_path))
        except Exception as e:  # noqa: BLE001
            if require:
                raise RuntimeError(f"REQUIRE_MODEL=1 tetapi model gagal dimuat: {e}") from e
            log.warning("Model asli tidak dimuat (%s). Memakai mode DUMMY (hasil acak).", e)

    def _muat(self, model_path: Path, labels_path: Path) -> None:
        if not model_path.exists():
            raise FileNotFoundError(f"{model_path} tidak ditemukan")
        if not labels_path.exists():
            raise FileNotFoundError(f"{labels_path} tidak ditemukan")
        labels = json.loads(labels_path.read_text(encoding="utf-8"))
        if not isinstance(labels, list) or not labels:
            raise ValueError("labels.json harus berupa list nama kelas")
        import tensorflow as tf  # impor lambat: hanya bila model asli dipakai
        model = tf.keras.models.load_model(model_path)
        n_out = model.output_shape[-1]
        if n_out != len(labels):
            raise ValueError(f"Output model ({n_out}) != jumlah label ({len(labels)})")
        self._model, self.labels, self.mode = model, labels, "keras"
        log.info("Model dimuat: %s | kelas: %s", model_path.name, labels)

    def predict(self, img: Image.Image) -> tuple[str, float, dict[str, float]]:
        """Mengembalikan (kelas, confidence, {kelas: probabilitas})."""
        if self.mode == "keras":
            x = np.asarray(img.convert("RGB").resize(UKURAN_INPUT), dtype="float32")[None, ...]
            probs = np.asarray(self._model.predict(x, verbose=0)[0], dtype="float64")
        else:
            probs = self._acak_deterministik(img)
        probs = probs / probs.sum()
        i = int(np.argmax(probs))
        return self.labels[i], float(probs[i]), {k: float(p) for k, p in zip(self.labels, probs)}

    def _acak_deterministik(self, img: Image.Image) -> np.ndarray:
        kecil = img.convert("RGB").resize((8, 8))
        seed = int(hashlib.sha256(kecil.tobytes()).hexdigest()[:8], 16)
        logit = np.random.default_rng(seed).normal(size=len(self.labels)) * 1.5
        e = np.exp(logit - logit.max())
        return e / e.sum()
