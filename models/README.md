# Folder model

Letakkan hasil pelatihan di sini:

| Berkas | Isi |
|---|---|
| `model.keras` | Model Keras terlatih (CNN atau MobileNetV2) |
| `labels.json` | Urutan kelas = urutan output model, mis. `["plastik","kertas","logam","kaca","organik","residu"]` |

**Syarat model (kontrak dengan API, lihat `app/ml.py`):**
1. Input `224×224×3`, tipe float32, nilai piksel **0–255 mentah**.
2. Normalisasi harus berada **di dalam model** (mis. `layers.Rescaling(1/127.5, offset=-1)` atau `mobilenet_v2.preprocess_input` sebagai layer). Jangan normalisasi di luar model.
3. Output softmax sebanyak jumlah kelas.

Berkas `*.keras` tidak ikut Git (ukurannya besar). Bagikan lewat Google Drive atau Git LFS.
Tanpa kedua berkas ini API berjalan dalam **mode dummy** (hasil acak, ditandai di UI).
