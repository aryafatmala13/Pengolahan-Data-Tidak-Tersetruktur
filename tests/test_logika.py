"""Tes logika murni (tanpa FastAPI/MongoDB): jalankan dengan `pytest tests/test_logika.py`."""
import io
import random
from datetime import datetime, timezone
from pathlib import Path
import tempfile

import numpy as np
import pytest
from PIL import Image

from app import services as s
from app.ml import Classifier


def _png(w=40, h=30, mode="RGB", fmt="PNG"):
    buf = io.BytesIO()
    Image.new(mode, (w, h), (200, 30, 30) if mode == "RGB" else 128).save(buf, fmt)
    return buf.getvalue()


# ---- nilai & dokumen
def test_hitung_nilai_dan_dokumen():
    waktu = datetime(2026, 12, 14, 3, 0, tzinfo=timezone.utc)  # 11:00 WITA
    d = s.buat_dokumen_setoran(id_warga="W001", foto=None, kelas="plastik", confidence=0.91234567,
                               probabilitas={"plastik": 0.9}, berat_kg=2.5, harga=s.HARGA_DEFAULT,
                               waktu=waktu, mode_model="dummy")
    assert d["nilai_estimasi"] == 7500 and d["bulan"] == "2026-12"
    assert d["kelas_final"] == "plastik" and d["kelas_koreksi"] is None
    assert d["confidence"] == 0.9123


def test_bulan_memakai_wita():
    # 31 Des 2026 17:00 UTC = 1 Jan 2027 01:00 WITA
    assert s.bulan_dari(datetime(2026, 12, 31, 17, 0, tzinfo=timezone.utc)) == "2027-01"


def test_koreksi_menghitung_ulang_nilai():
    f = s.terapkan_koreksi(2.0, "logam", s.HARGA_DEFAULT)
    assert f["kelas_final"] == "logam" and f["nilai_estimasi"] == 12000
    with pytest.raises(ValueError):
        s.terapkan_koreksi(2.0, "kayu", s.HARGA_DEFAULT)


# ---- gambar
def test_baca_gambar_valid_dan_mode_lain():
    assert s.baca_gambar(_png()).mode == "RGB"
    assert s.baca_gambar(_png(mode="L")).mode == "RGB"      # grayscale -> RGB
    assert s.baca_gambar(_png(fmt="WEBP")).size == (40, 30)


@pytest.mark.parametrize("data", [b"bukan gambar", b"", b"\x89PNG\r\n\x1a\n" + b"x" * 20])
def test_baca_gambar_tidak_valid(data):
    with pytest.raises(ValueError):
        s.baca_gambar(data)


def test_baca_gambar_format_tidak_didukung():
    with pytest.raises(ValueError, match="Format"):
        s.baca_gambar(_png(fmt="BMP"))


def test_simpan_foto_membuang_exif():
    img = Image.new("RGB", (2000, 1000), (10, 120, 10))
    exif = Image.Exif()
    exif[0x010F] = "MerekKamera"
    buf = io.BytesIO(); img.save(buf, "JPEG", exif=exif.tobytes())
    asli = s.baca_gambar(buf.getvalue())
    with tempfile.TemporaryDirectory() as d:
        rel = s.simpan_foto(asli, Path(d))
        with Image.open(Path(d) / Path(rel).name) as hasil:
            assert max(hasil.size) == 1024 and not hasil.getexif()


# ---- model dummy
def test_dummy_deterministik_dan_valid():
    c = Classifier(Path("/tidak/ada.keras"), Path("/tidak/ada.json"))
    assert c.mode == "dummy"
    a = s.baca_gambar(_png(64, 64)); b = s.baca_gambar(_png(64, 64))
    k1, c1, p1 = c.predict(a); k2, c2, p2 = c.predict(b)
    assert (k1, c1) == (k2, c2) and k1 in s.KELAS
    assert abs(sum(p1.values()) - 1) < 1e-9 and set(p1) == set(s.KELAS)
    assert c1 == max(p1.values())


def test_require_model_gagal_keras():
    with pytest.raises(RuntimeError):
        Classifier(Path("/tidak/ada.keras"), Path("/tidak/ada.json"), require=True)


# ---- data dummy & statistik
def _data():
    rng = random.Random(1)
    warga, setoran = s.buat_data_dummy(rng, datetime(2026, 12, 14, 6, 0, tzinfo=timezone.utc), s.HARGA_DEFAULT)
    return warga, setoran


def test_data_dummy_konsisten():
    warga, setoran = _data()
    assert len(warga) == 12 and len(setoran) > 150
    ids = {w["id_warga"] for w in warga}
    for d in setoran:
        assert d["id_warga"] in ids and d["kelas_final"] in s.KELAS
        assert d["nilai_estimasi"] == s.hitung_nilai(d["berat_kg"], d["harga_per_kg"])
        assert d["waktu"] <= datetime(2026, 12, 14, 6, 0, tzinfo=timezone.utc)  # tidak boleh di masa depan
    bulan = sorted({d["bulan"] for d in setoran})
    assert bulan[-1] == "2026-12" and len(bulan) >= 6 and bulan[-6:] == ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"]


def _agregasi(setoran):
    """Meniru pipeline $group MongoDB dengan Python (hanya untuk uji)."""
    from collections import defaultdict
    g = defaultdict(lambda: {"berat": 0, "jumlah": 0, "nilai": 0})
    for d in setoran:
        x = g[(d["bulan"], d["kelas_final"])]
        x["berat"] += d["berat_kg"]; x["jumlah"] += 1; x["nilai"] += d["nilai_estimasi"]
    return [{"_id": {"bulan": b, "kelas": k}, **v} for (b, k), v in g.items()]


def test_ringkas_statistik_bentuk_dan_total():
    warga, setoran = _data()
    st = s.ringkas_statistik(_agregasi(setoran), [], None, {})
    assert st["bulan_terbaru"] == "2026-12" and len(st["per_bulan"]) == 6
    assert abs(sum(m["total_berat"] for m in st["per_bulan"]) - sum(d["berat_kg"] for d in setoran)) < 0.5
    assert sum(m["total_nilai"] for m in st["per_bulan"]) == sum(d["nilai_estimasi"] for d in setoran)
    assert all(set(m["berat"]) == set(s.KELAS) for m in st["per_bulan"])


def test_rekomendasi_pemicu():
    def bulan(b, **kw):
        berat = {k: 0.0 for k in s.KELAS}; berat.update(kw)
        return {"bulan": b, "berat": berat, "total_berat": sum(berat.values())}
    pb = [bulan("2026-11", plastik=20, residu=10, kertas=30), bulan("2026-12", plastik=30, residu=30, kertas=20)]
    pesan = " ".join(r["pesan"] for r in s.buat_rekomendasi(pb, {"rata_confidence": 0.62, "persen_koreksi": 0.2}))
    assert "plastik per hari naik 50%" in pesan and "kertas per hari turun 33%" in pesan
    assert "residu mencapai 38%" in pesan and "confidence" in pesan and "model drift" in pesan


def test_rekomendasi_normal_dan_kosong():
    assert "Belum ada data" in s.buat_rekomendasi([], {})[0]["pesan"]
    stabil = [{"bulan": "2026-11", "berat": {**{k: 10.0 for k in s.KELAS}}, "total_berat": 60},
              {"bulan": "2026-12", "berat": {**{k: 10.0 for k in s.KELAS}}, "total_berat": 60}]
    assert "Tidak ada peringatan" in s.buat_rekomendasi(stabil, {"rata_confidence": 0.9, "persen_koreksi": 0.05})[0]["pesan"]


def test_persen_koreksi_butuh_minimal_10_diperiksa():
    row = {"total": 100, "rata_conf": 0.9, "ragu": 5, "diperiksa": 5, "salah": 5}
    assert s.ringkas_statistik([], [], row, {})["kualitas_model"]["persen_koreksi"] is None
    row["diperiksa"] = 20
    assert s.ringkas_statistik([], [], row, {})["kualitas_model"]["persen_koreksi"] == 0.25


def test_bulan_berjalan_dibandingkan_per_hari():
    """Bulan berjalan baru 10 hari dengan laju sama seperti bulan lalu -> tidak boleh dianggap 'turun'."""
    prev = {"bulan": "2026-11", "hari": 30, "berat": {**{k: 0.0 for k in s.KELAS}, "plastik": 30.0}, "total_berat": 30.0}
    cur = {"bulan": "2026-12", "hari": 10, "berat": {**{k: 0.0 for k in s.KELAS}, "plastik": 10.0}, "total_berat": 10.0}
    pesan = " ".join(r["pesan"] for r in s.buat_rekomendasi([prev, cur], {}))
    assert "turun" not in pesan and "naik" not in pesan


def test_hari_efektif():
    sekarang = datetime(2026, 12, 14, 6, 0, tzinfo=timezone.utc)
    assert s._hari_efektif("2026-12", sekarang) == 14
    assert s._hari_efektif("2026-11", sekarang) == 30
    st = s.ringkas_statistik([{"_id": {"bulan": "2026-12", "kelas": "plastik"}, "berat": 1, "jumlah": 1, "nilai": 1}],
                             [], None, {}, sekarang=sekarang)
    assert st["per_bulan"][0]["hari"] == 14
