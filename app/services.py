"""Logika murni (tanpa FastAPI / MongoDB) sehingga mudah diuji.

Isi: konstanta kelas dan harga, validasi gambar, perhitungan nilai,
koreksi label, ringkasan statistik + rekomendasi, dan generator data dummy.
"""
from __future__ import annotations

import calendar
import io
import random
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageOps

# Urutan kelas HARUS sama dengan urutan output model (lihat models/labels.json)
KELAS = ["plastik", "kertas", "logam", "kaca", "organik", "residu"]

# Harga CONTOH (Rp/kg). Sesuaikan dengan harga bank sampah desa setempat
# dengan mengedit koleksi `harga_sampah` di MongoDB.
HARGA_DEFAULT = {
    "plastik": 3000,
    "kertas": 1500,
    "logam": 6000,
    "kaca": 500,
    "organik": 0,
    "residu": 0,
}

WITA = timezone(timedelta(hours=8))  # Bali: UTC+8
FORMAT_DIIZINKAN = {"JPEG", "MPO", "PNG", "WEBP"}  # MPO = JPEG multi-frame dari beberapa ponsel
MAKS_SISI_PIKSEL = 12000
NAMA_BULAN = ["", "Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


# --------------------------------------------------------------------------- gambar
def baca_gambar(data: bytes) -> Image.Image:
    """Validasi byte -> gambar RGB. Melempar ValueError (pesan siap tampil) bila tidak valid."""
    try:
        img = Image.open(io.BytesIO(data))
        fmt = img.format
        img.verify()  # cek integritas; objek tidak bisa dipakai lagi setelah verify
        img = Image.open(io.BytesIO(data))
    except Exception:
        raise ValueError("File bukan gambar yang valid.")
    if fmt not in FORMAT_DIIZINKAN:
        raise ValueError("Format gambar tidak didukung. Gunakan JPEG, PNG, atau WEBP (HEIC belum didukung).")
    if max(img.size) > MAKS_SISI_PIKSEL:
        raise ValueError("Resolusi gambar terlalu besar.")
    try:
        img = ImageOps.exif_transpose(img)  # putar sesuai orientasi kamera sebelum EXIF dibuang
        return img.convert("RGB")
    except Exception:
        raise ValueError("Gambar rusak dan tidak dapat dibaca.")


def simpan_foto(img: Image.Image, upload_dir: Path) -> str:
    """Simpan sebagai JPEG (maks 1024 px). Re-encode otomatis membuang metadata EXIF
    (termasuk koordinat GPS), jadi privasi warga lebih terjaga. Mengembalikan path relatif."""
    upload_dir.mkdir(parents=True, exist_ok=True)
    salinan = img.copy()
    salinan.thumbnail((1024, 1024))
    nama = f"{uuid.uuid4().hex}.jpg"
    salinan.save(upload_dir / nama, "JPEG", quality=85)
    return f"uploads/{nama}"


# --------------------------------------------------------------------------- nilai & dokumen
def hitung_nilai(berat_kg: float, harga_per_kg: float) -> int:
    return int(round(berat_kg * harga_per_kg))


def bulan_dari(dt: datetime) -> str:
    """'YYYY-MM' menurut waktu WITA."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(WITA).strftime("%Y-%m")


def buat_dokumen_setoran(*, id_warga: str, foto: str | None, kelas: str, confidence: float,
                         probabilitas: dict, berat_kg: float, harga: dict,
                         waktu: datetime, mode_model: str) -> dict:
    """Satu-satunya tempat skema dokumen `setoran` dibuat (dipakai API dan seed)."""
    harga_kg = harga.get(kelas, 0)
    berat_kg = round(float(berat_kg), 2)  # nilai dihitung dari berat yang tersimpan, bukan yang belum dibulatkan
    return {
        "id_warga": id_warga,
        "foto": foto,
        "kelas": kelas,                 # hasil prediksi model (tidak diubah)
        "kelas_final": kelas,           # kelas yang dipakai statistik (berubah bila dikoreksi)
        "kelas_koreksi": None,          # None = belum diperiksa petugas
        "confidence": round(float(confidence), 4),
        "probabilitas": {k: round(float(v), 4) for k, v in probabilitas.items()},
        "berat_kg": berat_kg,
        "harga_per_kg": harga_kg,
        "nilai_estimasi": hitung_nilai(berat_kg, harga_kg),
        "bulan": bulan_dari(waktu),
        "waktu": waktu,
        "mode_model": mode_model,       # keras | dummy | seed
    }


def terapkan_koreksi(berat_kg: float, kelas_benar: str, harga: dict) -> dict:
    """Field yang di-$set saat petugas mengoreksi/mengonfirmasi label."""
    if kelas_benar not in KELAS:
        raise ValueError(f"Kelas harus salah satu dari: {', '.join(KELAS)}")
    harga_kg = harga.get(kelas_benar, 0)
    return {
        "kelas_koreksi": kelas_benar,
        "kelas_final": kelas_benar,
        "harga_per_kg": harga_kg,
        "nilai_estimasi": hitung_nilai(berat_kg, harga_kg),
    }


def serialisasi(doc: dict) -> dict:
    """Dokumen MongoDB -> dict siap JSON (ObjectId -> str, datetime -> ISO WITA)."""
    out = {}
    for k, v in doc.items():
        if k == "_id":
            out["id"] = str(v)
        elif isinstance(v, datetime):
            if v.tzinfo is None:
                v = v.replace(tzinfo=timezone.utc)
            out[k] = v.astimezone(WITA).isoformat()
        else:
            out[k] = v
    return out


# --------------------------------------------------------------------------- statistik
def _label_bulan(bulan: str) -> str:
    th, bl = bulan.split("-")
    return f"{NAMA_BULAN[int(bl)]} {th}"


def _hari_efektif(bulan: str, sekarang: datetime | None) -> int:
    """Jumlah hari yang sudah berjalan: penuh untuk bulan lalu, sampai hari ini untuk bulan berjalan.
    Dipakai agar bulan berjalan yang belum lengkap tidak dibandingkan 'apel dengan jeruk'."""
    th, bl = (int(x) for x in bulan.split("-"))
    total = calendar.monthrange(th, bl)[1]
    if sekarang is not None:
        s = sekarang.astimezone(WITA) if sekarang.tzinfo else sekarang.replace(tzinfo=timezone.utc).astimezone(WITA)
        if (s.year, s.month) == (th, bl):
            return max(1, min(total, s.day))
    return total


def buat_rekomendasi(per_bulan: list[dict], kualitas: dict, ambang_conf: float = 0.7) -> list[dict]:
    """Rekomendasi berbasis aturan dari data bulan terbaru vs bulan sebelumnya.
    Setiap item: {tingkat: 'info'|'peringatan', pesan: str}."""
    rek: list[dict] = []
    if not per_bulan:
        return [{"tingkat": "info", "pesan": "Belum ada data setoran. Tambahkan setoran untuk melihat rekomendasi."}]

    cur = per_bulan[-1]
    prev = per_bulan[-2] if len(per_bulan) >= 2 else None

    if prev:
        hari_cur, hari_prev = cur.get("hari", 30), prev.get("hari", 30)
        for k in KELAS:
            b_prev = prev["berat"].get(k, 0)
            # abaikan kelas dengan < 5 setoran di bulan pembanding: terlalu sedikit untuk disimpulkan
            if b_prev > 0 and prev.get("jumlah", {}).get(k, 5) >= 5:
                r_cur = cur["berat"].get(k, 0) / hari_cur      # kg per hari
                r_prev = b_prev / hari_prev
                perubahan = (r_cur - r_prev) / r_prev
                detail = f"({r_prev:.2f} → {r_cur:.2f} kg/hari)"
                if perubahan >= 0.25:
                    rek.append({"tingkat": "info", "pesan":
                        f"Rata-rata setoran {k} per hari naik {perubahan:.0%} dibanding {_label_bulan(prev['bulan'])} "
                        f"{detail}. Siapkan kapasitas penyimpanan dan jadwal pengangkutan."})
                elif perubahan <= -0.25:
                    rek.append({"tingkat": "info", "pesan":
                        f"Rata-rata setoran {k} per hari turun {abs(perubahan):.0%} dibanding {_label_bulan(prev['bulan'])} "
                        f"{detail}. Pertimbangkan sosialisasi ke warga."})

    total = cur["total_berat"]
    if total > 0:
        porsi_residu = cur["berat"].get("residu", 0) / total
        if porsi_residu >= 0.30:
            rek.append({"tingkat": "peringatan", "pesan":
                f"Sampah residu mencapai {porsi_residu:.0%} dari total {_label_bulan(cur['bulan'])}. "
                "Adakan edukasi pemilahan karena residu tidak bernilai jual."})
        porsi_organik = cur["berat"].get("organik", 0) / total
        if porsi_organik >= 0.35:
            rek.append({"tingkat": "info", "pesan":
                f"Sampah organik {porsi_organik:.0%} dari total. Pertimbangkan pengolahan kompos agar bernilai."})

    rata = kualitas.get("rata_confidence")
    if rata is not None and rata < ambang_conf:
        rek.append({"tingkat": "peringatan", "pesan":
            f"Rata-rata confidence model {rata:.0%} (di bawah {ambang_conf:.0%}). "
            "Periksa hasil secara manual dan pertimbangkan menambah data latih."})
    pk = kualitas.get("persen_koreksi")
    if pk is not None and pk >= 0.15:
        rek.append({"tingkat": "peringatan", "pesan":
            f"{pk:.0%} prediksi yang diperiksa petugas ternyata salah. Indikasi model drift: "
            "kumpulkan foto yang dikoreksi dan lakukan retraining."})

    if not rek:
        rek.append({"tingkat": "info", "pesan": "Tidak ada peringatan. Komposisi setoran dan kinerja model normal."})
    return rek


def ringkas_statistik(rows_komposisi: list[dict], top_rows: list[dict], kualitas_row: dict | None,
                      nama_warga: dict[str, str], ambang_conf: float = 0.7,
                      sekarang: datetime | None = None) -> dict:
    """Hasil pipeline agregasi MongoDB -> JSON untuk dashboard.

    rows_komposisi : [{_id:{bulan,kelas}, berat, jumlah, nilai}]
    top_rows       : [{_id: id_warga, berat, nilai, setoran}]
    kualitas_row   : {total, rata_conf, ragu, diperiksa, salah} atau None
    """
    bulan_map: dict[str, dict] = {}
    for r in rows_komposisi:
        b, k = r["_id"]["bulan"], r["_id"]["kelas"]
        m = bulan_map.setdefault(b, {
            "bulan": b, "label": _label_bulan(b),
            "berat": {x: 0.0 for x in KELAS}, "jumlah": {x: 0 for x in KELAS},
            "total_berat": 0.0, "total_nilai": 0, "total_setoran": 0})
        if k not in m["berat"]:
            continue
        m["berat"][k] = round(m["berat"][k] + r["berat"], 2)
        m["jumlah"][k] += r["jumlah"]
        m["total_berat"] = round(m["total_berat"] + r["berat"], 2)
        m["total_nilai"] += int(r["nilai"])
        m["total_setoran"] += r["jumlah"]
    per_bulan = [bulan_map[b] for b in sorted(bulan_map)]
    sekarang = sekarang or datetime.now(timezone.utc)
    for m in per_bulan:
        m["hari"] = _hari_efektif(m["bulan"], sekarang)

    kualitas = {"total": 0, "rata_confidence": None, "persen_ragu": None,
                "diperiksa": 0, "persen_koreksi": None}
    if kualitas_row and kualitas_row.get("total"):
        t = kualitas_row["total"]
        kualitas["total"] = t
        kualitas["rata_confidence"] = round(kualitas_row["rata_conf"], 4)
        kualitas["persen_ragu"] = round(kualitas_row["ragu"] / t, 4)
        kualitas["diperiksa"] = kualitas_row["diperiksa"]
        # persen koreksi hanya bermakna bila cukup banyak prediksi yang sudah diperiksa
        if kualitas_row["diperiksa"] >= 10:
            kualitas["persen_koreksi"] = round(kualitas_row["salah"] / kualitas_row["diperiksa"], 4)

    top = [{"id_warga": r["_id"], "nama": nama_warga.get(r["_id"], r["_id"]),
            "berat": round(r["berat"], 2), "nilai": int(r["nilai"]), "setoran": r["setoran"]}
           for r in top_rows]

    return {
        "kelas": KELAS,
        "per_bulan": per_bulan,
        "bulan_terbaru": per_bulan[-1]["bulan"] if per_bulan else None,
        "top_warga": top,
        "kualitas_model": kualitas,
        "ambang_confidence": ambang_conf,
        "rekomendasi": buat_rekomendasi(per_bulan, kualitas, ambang_conf),
    }


# --------------------------------------------------------------------------- data dummy
def _probabilitas_dummy(kelas: str, conf: float, rng: random.Random) -> dict:
    sisa = [rng.random() + 0.05 for _ in KELAS if _ != kelas]
    s = sum(sisa)
    it = iter(sisa)
    return {k: (conf if k == kelas else (1 - conf) * next(it) / s) for k in KELAS}


def buat_data_dummy(rng: random.Random, sekarang: datetime, harga: dict,
                    n_warga: int = 12, n_bulan: int = 6, per_bulan: int = 40) -> tuple[list[dict], list[dict]]:
    """Data dummy anonim untuk demo dashboard. Porsi plastik naik bertahap antar bulan; bulan berjalan hanya sampai hari ini."""
    warga = [{"id_warga": f"W{i:03d}", "nama": f"Warga Dummy {i:02d}",
              "banjar": f"Banjar Dummy {chr(64 + 1 + (i - 1) % 4)}"} for i in range(1, n_warga + 1)]
    rentang_berat = {"plastik": (0.5, 4), "kertas": (1, 6), "logam": (0.3, 3),
                     "kaca": (0.5, 5), "organik": (1, 8), "residu": (0.5, 4)}
    batas = sekarang.astimezone(timezone.utc)  # tidak boleh ada setoran di masa depan
    sekarang = sekarang.astimezone(WITA)
    setoran = []
    for m in range(n_bulan):  # m = 0 bulan terlama ... n_bulan-1 bulan ini
        selisih = n_bulan - 1 - m
        tahun, bulan = sekarang.year, sekarang.month - selisih
        while bulan <= 0:
            bulan += 12
            tahun -= 1
        hari_maks = sekarang.day if selisih == 0 else 28
        bobot = {"plastik": 0.16 + 0.035 * m, "kertas": 0.20, "logam": 0.10,
                 "kaca": 0.12, "organik": 0.26 - 0.01 * m, "residu": 0.14}
        n = round((per_bulan + rng.randint(-5, 5)) * hari_maks / 28)  # bulan berjalan lebih sedikit
        for _ in range(n):
            kelas = rng.choices(KELAS, weights=[bobot[k] for k in KELAS])[0]
            conf = min(0.995, max(0.45, rng.betavariate(8, 1.6)))
            waktu = datetime(tahun, bulan, rng.randint(1, hari_maks), rng.randint(8, 16),
                             rng.randint(0, 59), tzinfo=WITA).astimezone(timezone.utc)
            if waktu > batas:
                waktu = batas - timedelta(minutes=rng.randint(1, 600))
            lo, hi = rentang_berat[kelas]
            doc = buat_dokumen_setoran(
                id_warga=rng.choice(warga)["id_warga"], foto=None, kelas=kelas, confidence=conf,
                probabilitas=_probabilitas_dummy(kelas, conf, rng),
                berat_kg=rng.uniform(lo, hi), harga=harga, waktu=waktu, mode_model="seed")
            if rng.random() < 0.30:  # ~30% sudah diperiksa petugas; ~10% di antaranya salah
                benar = kelas if rng.random() > 0.10 else rng.choice([k for k in KELAS if k != kelas])
                doc.update(terapkan_koreksi(doc["berat_kg"], benar, harga))
            setoran.append(doc)
    return warga, setoran
