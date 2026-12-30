# Bank Sampah Desa – Klasifikasi Jenis Sampah

Aplikasi untuk mengenali foto sampah ke 6 kelas (**plastik, kertas, logam, kaca, organik, residu**), mencatat setoran warga ke MongoDB, dan menampilkan dashboard.

Model: MobileNetV2 (akurasi data uji 91,49%).

```
Web Streamlit (port 8501)  →  API FastAPI (port 8000)  →  Model + MongoDB Atlas
```

Kelompok 11: Marel Dwi Ananta (240030253), Arya Putra Fatmala (240030211), I Putu Rama Wijaya Kusuma Putra (240030202).

---

## Yang perlu disiapkan

| Kebutuhan | Keterangan |
|---|---|
| Python **3.12** | TensorFlow 2.22 belum mendukung Python 3.15 |
| Git | untuk mengambil kode |
| Akun MongoDB Atlas | tier gratis cukup |
| `model.keras` | diunduh terpisah, **tidak ada di GitHub** |
| Internet | untuk instalasi dan MongoDB Atlas |

Perintah di bawah untuk **Windows (terminal PowerShell di VS Code)**.

---

## Langkah 1 – Ambil kode

```powershell
git clone https://github.com/aryafatmala13/Pengolahan-Data-Tidak-Tersetruktur.git
cd Pengolahan-Data-Tidak-Tersetruktur
```

## Langkah 2 – Pasang Python 3.12

```powershell
py install 3.12
py list
```

Kalau `py install` tidak dikenali, unduh installer Python 3.12 dari python.org. Python versi lain tidak perlu dihapus.

## Langkah 3 – Buat lingkungan dan pasang library

```powershell
py -3.12 -m venv .venv312
.\.venv312\Scripts\activate
python --version
pip install -r requirements.txt tensorflow==2.22.0 keras==3.15.1 streamlit requests
```

`python --version` harus menampilkan `3.12.x`.

Kalau muncul error *execution policy*, jalankan ini lalu aktifkan lagi:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
```

## Langkah 4 – Letakkan model

Unduh `model.keras` dan `labels.json` dari Google Drive tim (`bank-sampah/models`), lalu taruh di folder `models/`:

```
models/
 ├─ model.keras
 └─ labels.json
```

## Langkah 5 – Siapkan MongoDB Atlas

1. Buat cluster gratis di mongodb.com/atlas.
2. **Database Access**: buat user dan password (huruf dan angka saja).
3. **Network Access**: tambahkan alamat IP komputermu.
4. **Connect → Drivers**: salin *connection string*.

## Langkah 6 – Buat file `.env`

```powershell
copy .env.example .env
```

Buka `.env`, lalu isi:

```
MONGO_URI=mongodb+srv://USER:PASSWORD@CLUSTER.mongodb.net
DB_NAME=bank_sampah
REQUIRE_MODEL=1
```

`REQUIRE_MODEL=1` membuat server menolak jalan bila model gagal dimuat, sehingga tidak diam-diam menampilkan hasil acak.

> **Jangan pernah commit `.env`.** Isinya password database.

## Langkah 7 – Isi data contoh (sekali saja)

```powershell
python -m app.seed
```

Menambahkan 12 warga dummy dan riwayat contoh. Menjalankannya lagi akan **menambah data dobel**. Bila database dipakai bersama tim, cukup satu orang yang menjalankan.

---

## Langkah 8 – Jalankan aplikasi (dua terminal)

**Terminal 1 – API**

```powershell
.\.venv312\Scripts\activate
uvicorn app.main:app
```

Tunggu sampai muncul `Application startup complete`.

**Terminal 2 – Web** (terminal 1 tetap dibiarkan jalan)

```powershell
.\.venv312\Scripts\activate
streamlit run src/app.py
```

## Langkah 9 – Cek

| Alamat | Isi |
|---|---|
| http://localhost:8000/health | harus tertulis `"mode_model":"keras"` |
| http://localhost:8501 | aplikasi web |
| http://localhost:8000/docs | dokumentasi API |

Untuk mematikan, tekan **Ctrl+C** di kedua terminal.

**Menjalankan lagi di hari lain:** cukup Langkah 8.

---

## Kalau bermasalah

| Gejala | Penyebab dan solusi |
|---|---|
| `"mode_model":"dummy"` atau hasil terasa acak | Cek isi folder `models/`. Matikan server lama: `Get-Process python*, uvicorn*, streamlit* -ErrorAction SilentlyContinue \| Stop-Process -Force` (menutup **semua** proses Python), lalu jalankan ulang |
| Server gagal jalan, "model gagal dimuat" | Nama file salah (mis. `model.keras.keras`) atau venv yang aktif bukan `.venv312` |
| `DNS operation timed out` | Masalah jaringan ke Atlas. Ganti jaringan, atau ubah DNS ke `8.8.8.8`, lalu `ipconfig /flushdns` |
| Web: "Server API tidak terhubung" | Terminal 1 belum jalan |
| Daftar warga kosong | Jalankan Langkah 7 |
| `No module named ...` | Venv belum aktif, atau ulangi Langkah 3 |

---

## Menjalankan tes

```powershell
pip install -r requirements-dev.txt
$env:REQUIRE_MODEL="0"
pytest -v
Remove-Item Env:REQUIRE_MODEL
```

Tes memakai database dan model tiruan. `REQUIRE_MODEL` dimatikan sementara karena tes sengaja tidak memuat model asli.

## Melatih ulang model (Google Colab)

Tidak diperlukan untuk menjalankan aplikasi. Jalankan berurutan dari folder `notebooks/`:

| Notebook | Isi |
|---|---|
| `01` | unduh dan ekstrak dataset |
| `02` | pembersihan, pemetaan 6 kelas, pembagian data |
| `03` | preprocessing dan ekstraksi fitur |
| `04` | pelatihan, evaluasi, ekspor `model.keras` |

Dataset: [TrashNet](https://huggingface.co/datasets/garythung/trashnet) dan Kaggle `mostafaabla/garbage-classification`. Aktifkan GPU T4 untuk notebook 03 dan 04.

## Struktur folder

```
app/          API: endpoint, database, pemuatan model
src/          web Streamlit (app.py, api.py, halaman.py)
models/       model.keras dan labels.json
notebooks/    notebook Colab
tests/        pengujian otomatis
```

## Keterbatasan

- Satu foto dianggap berisi satu jenis sampah.
- Model selalu memilih salah satu dari 6 kelas, termasuk untuk foto yang bukan sampah.
- Harga per kg dan data warga hanya contoh..
