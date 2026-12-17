# Bank Sampah Desa – Klasifikasi Jenis Sampah

Aplikasi web untuk **Kasus 4** (Pengolahan Data Tidak Terstruktur): petugas mengunggah foto sampah, model
mengklasifikasikannya ke 6 kelas (**plastik, kertas, logam, kaca, organik, residu**), hasilnya disimpan di
**MongoDB** lewat **REST API (FastAPI)**, lalu ditampilkan di dashboard untuk pengelola.

```
Foto → Preprocessing → Model (CNN / MobileNetV2) → MongoDB → REST API → Web + Dashboard
```

## Status pengerjaan

| Bagian | Status |
|---|---|
| Logika inti (nilai, rekomendasi, statistik, validasi gambar, data dummy) | Selesai, **18 tes lulus** |
| Antarmuka web (setor, riwayat, dashboard) | Selesai. Diuji di Chromium (desktop dan ponsel) terhadap **server tiruan** yang berkontrak sama, bukan terhadap FastAPI asli |
| Rute FastAPI + koneksi MongoDB | **Ditulis, belum pernah dijalankan.** Jalankan `pytest` (lihat bawah) dan laporkan error bila ada |
| Model asli (`models/model.keras`) | **Belum ada.** Dikerjakan di notebook; sementara API memakai mode dummy |

> Tanpa model asli, API berjalan dalam **mode dummy**: hasil klasifikasi **acak**. UI menampilkan banner
> kuning dan setiap setoran ditandai `mode_model: "dummy"`. Jangan dipakai untuk menilai kinerja.

## Menjalankan (lokal)

Prasyarat: **Python 3.10+** dan satu MongoDB (Atlas atau lokal).

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                 # lalu isi MONGO_URI
python -m app.seed                   # data dummy untuk demo dashboard
uvicorn app.main:app --reload
```

Buka `http://localhost:8000` (web) dan `http://localhost:8000/docs` (dokumentasi API interaktif).

**MongoDB Atlas (gratis, dipakai bersama tim):** buat cluster gratis, buat *database user*, tambahkan alamat IP
di *Network Access*, lalu salin *connection string* ke `MONGO_URI` di `.env`. Tiap anggota memakai string yang sama.
Pastikan batas tier gratis sesuai kebutuhan sebelum mendaftar.

**Mengganti ke MongoDB lokal** (misal internet kampus bermasalah saat demo): ubah satu baris `MONGO_URI=mongodb://localhost:27017`.

## Kontrak model (untuk notebook pelatihan)

Agar model dari Colab langsung bisa dipakai API, simpan sesuai aturan ini (detail di `models/README.md`):

1. `models/model.keras` dan `models/labels.json` (urutan kelas = urutan output).
2. Input `224×224×3`, float32, piksel **0–255 mentah**; normalisasi **di dalam model**.
3. Output softmax.
4. Pasang TensorFlow di server (`pip install -r requirements-ml.txt`) dengan versi yang sama seperti di Colab.

Setelah dipasang, `GET /health` akan menampilkan `"mode_model": "keras"`.

## Endpoint

| Metode | Path | Fungsi |
|---|---|---|
| POST | `/predict` | Form: `id_warga`, `berat_kg`, `file` → klasifikasi, simpan setoran, kembalikan hasil |
| GET | `/setoran?id_warga=&limit=&skip=` | Daftar setoran (terbaru dulu) |
| GET | `/warga/{id}/riwayat` | Riwayat dan total per warga |
| PATCH | `/setoran/{id}/koreksi` | Petugas mengoreksi/mengonfirmasi label (`{"kelas_benar": "..."}`) |
| GET | `/statistik` | Hasil agregasi untuk dashboard + rekomendasi |
| GET | `/warga`, `/harga`, `/health` | Data pendukung dan status |

Kode error: `400` input tidak valid · `401` API key salah · `404` data tidak ada · `413` file terlalu besar · `415` tipe file tidak didukung.

## Koleksi MongoDB

| Koleksi | Isi |
|---|---|
| `setoran` | `id_warga`, `foto`, `kelas` (prediksi), `kelas_final` (setelah koreksi), `kelas_koreksi`, `confidence`, `probabilitas{}`, `berat_kg`, `harga_per_kg`, `nilai_estimasi`, `bulan`, `waktu`, `mode_model` |
| `warga` | `id_warga`, `nama`, `banjar` (**data dummy/anonim**) |
| `harga_sampah` | `kelas`, `harga_per_kg` (nilai awal hanya contoh; sesuaikan dengan harga bank sampah setempat) |
| `log_api` | log tiap request (`path`, `status`, `durasi_ms`, `ip`); dihapus otomatis setelah 30 hari (TTL) |

**Pipeline agregasi** (`app/db.py`): `pipeline_komposisi` (`$group` per bulan × kelas), `pipeline_top_warga`
(`$group` + `$sort` + `$limit`), `pipeline_kualitas_model` (`$group` dengan `$cond` untuk indikator model).

Estimasi nilai = `harga_per_kg[kelas] × berat_kg`. Berat **diinput petugas**, karena foto tidak bisa menentukan berat.

## Rekomendasi di dashboard

Berbasis aturan (`app/services.py: buat_rekomendasi`), membandingkan **rata-rata per hari** bulan terbaru dengan
bulan sebelumnya (agar bulan berjalan yang belum lengkap tidak menyesatkan):

- Kelas naik/turun ≥ 25% (hanya bila bulan pembanding punya ≥ 5 setoran kelas itu).
- Residu ≥ 30% dari total → edukasi pemilahan. Organik ≥ 35% → pertimbangkan kompos.
- Rata-rata confidence < 70% → periksa manual, tambah data latih.
- ≥ 15% prediksi yang diperiksa petugas ternyata salah (min. 10 diperiksa) → indikasi **model drift**, lakukan retraining.

## Keamanan dan pemeliharaan (bahan Bab 7)

- **API key**: isi `API_KEY` di `.env`; `POST /predict` dan `PATCH .../koreksi` lalu wajib header `X-API-Key`. UI otomatis meminta key.
- **Validasi upload**: tipe MIME, ukuran maksimum, dan verifikasi isi gambar dengan Pillow; foto disimpan ulang sebagai JPEG sehingga **metadata EXIF/GPS terbuang**.
- **Tanpa XSS**: seluruh teks dari server dimasukkan ke halaman lewat `textContent`.
- **Pemantauan**: `log_api` + header `X-Request-ID`; kartu "Kualitas model" di dashboard; label koreksi petugas menjadi bahan retraining.
- **Backup**: `mongodump --uri "$MONGO_URI" --db bank_sampah --out backup/$(date +%F)` terjadwal (cron/Task Scheduler); folder `uploads/` ikut dicadangkan.
- **Retraining**: kumpulkan foto yang dikoreksi petugas, latih ulang di Colab, ganti `model.keras`, restart server.

## Pengujian

```bash
pip install -r requirements-dev.txt
pytest -v
```

`tests/test_logika.py` menguji logika murni. `tests/test_api.py` menguji seluruh endpoint dengan database palsu (`mongomock`).
Catatan: `mongomock` tidak 100% identik dengan MongoDB asli; selalu coba juga `python -m app.seed` dan dashboard di Atlas/lokal.

## Struktur

```
app/
  main.py        FastAPI, middleware (log + batas ukuran), mount web
  routes.py      endpoint REST
  db.py          koneksi, indeks, pipeline agregasi
  ml.py          pembungkus model (keras / dummy)
  services.py    logika murni (mudah diuji)
  seed.py        data dummy
  config.py      konfigurasi dari .env
  static/        index.html, app.js, style.css (tanpa library eksternal)
models/          model.keras + labels.json (dari notebook)
notebooks/       notebook Colab (data, preprocessing, model)
tests/           pytest
docs/            laporan, artikel, slide
```
