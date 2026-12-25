"""Bank Sampah Desa - Klasifikasi Sampah (6 kelas).

Jalankan dengan:  streamlit run src/app.py
Kebutuhan      :  streamlit (>= 1.39) dan Pillow. Tidak ada library lain.

Halaman ini TIDAK memuat model sendiri. Klasifikasi, penyimpanan ke MongoDB, riwayat, dan statistik
semuanya lewat REST API (jalankan dulu: ``uvicorn app.main:app``).
"""
from __future__ import annotations

import base64
import io
from html import escape
from pathlib import Path

import streamlit as st
from PIL import Image, ImageDraw, ImageOps

import api
import halaman

# =============================================================================================
# 1. DATA KELAS
# =============================================================================================
URUTAN_KELAS = ["plastik", "kertas", "logam", "kaca", "organik", "residu"]
AMBANG_YAKIN = 0.70  # di bawah ini hasil dianggap kurang meyakinkan
MODE_MODEL = "asli"  # diisi otomatis dari GET /health

# Foto slideshow hero (3 gambar). Isi dengan path lokal (mis. "assets/hero1.jpg", relatif terhadap
# folder proyek atau folder src) ATAU URL https. Ganti kapan saja; gambar yang gagal dimuat
# otomatis menampilkan latar gradient hijau. Saran: JPG landscape ~1600x700, di bawah 300 KB per foto.
HERO_FOTO = [
    "assets/hero1.jpg",  # lingkungan bersih
    "assets/hero2.jpg",  # pemilahan / daur ulang
    "assets/hero3.jpg",  # alam asri
]
# Placeholder bila file lokal di atas belum ada (ganti dengan URL tema lingkungan pilihan Anda, mis. Unsplash).
HERO_FOTO_CADANGAN = [
    "https://picsum.photos/seed/bsd-bersih/1600/700",
    "https://picsum.photos/seed/bsd-daur/1600/700",
    "https://picsum.photos/seed/bsd-alam/1600/700",
]
HERO_DETIK_PER_FOTO = 5  # lama tiap foto tampil (detik); geser ke kanan memakan ~0,8 detik

# Harga CONTOH (Rp/kg), sesuaikan dengan harga bank sampah desa setempat.
INFO_KELAS = {
    "plastik": {
        "nama": "Plastik",
        "grup": "Anorganik \u2014 Bernilai Ekonomis",
        "status": "Dapat Disetor",
        "harga": 3000,
        "saran": "Kosongkan dan bilas isinya, lepas tutup serta label bila bisa, lalu pipihkan agar hemat tempat sebelum disetor.",
        "contoh": ["Botol air mineral", "Galon bekas", "Gelas plastik", "Botol sampo"],
    },
    "kertas": {
        "nama": "Kertas",
        "grup": "Anorganik \u2014 Bernilai Ekonomis",
        "status": "Dapat Disetor",
        "harga": 1500,
        "saran": "Simpan di tempat kering, pisahkan dari kertas berminyak atau basah, lalu ikat per jenis (kardus, koran, HVS).",
        "contoh": ["Kardus", "Koran", "Kertas HVS", "Buku bekas"],
    },
    "logam": {
        "nama": "Logam",
        "grup": "Anorganik \u2014 Bernilai Tinggi",
        "status": "Dapat Disetor",
        "harga": 6000,
        "saran": "Bilas sisa isi, pisahkan aluminium dan besi bila memungkinkan, lalu penyokkan agar muat banyak. Hati-hati pada tepi tajam.",
        "contoh": ["Kaleng minuman", "Kaleng susu", "Panci bekas", "Kawat dan paku"],
    },
    "kaca": {
        "nama": "Kaca",
        "grup": "Anorganik \u2014 Perlu Kehati-hatian",
        "status": "Dapat Disetor",
        "harga": 500,
        "saran": "Gunakan sarung tangan. Bungkus pecahan dengan kardus atau koran tebal dan beri tanda agar petugas tidak terluka.",
        "contoh": ["Botol sirup", "Botol kecap", "Toples kaca", "Pecahan gelas"],
    },
    "organik": {
        "nama": "Organik",
        "grup": "Hayati \u2014 Dapat Dikompos",
        "status": "Olah Mandiri",
        "harga": 0,
        "saran": "Olah menjadi kompos atau pakan maggot/ternak. Jangan dicampur plastik agar kualitas kompos tetap baik.",
        "contoh": ["Sisa sayur", "Kulit buah", "Daun kering", "Ampas kopi"],
    },
    "residu": {
        "nama": "Residu",
        "grup": "Sulit Didaur Ulang",
        "status": "Buang ke TPA",
        "harga": 0,
        "saran": "Bungkus rapat dan masukkan ke wadah residu untuk diangkut ke TPA. Kurangi pemakaian barang sekali pakai.",
        "contoh": ["Popok sekali pakai", "Kemasan sachet", "Styrofoam", "Puntung rokok"],
    },
}


def rupiah(angka: int) -> str:
    return "Rp " + f"{angka:,}".replace(",", ".")


def persen(p: float, desimal: int = 1) -> str:
    return f"{p * 100:.{desimal}f}".replace(".", ",") + "%"


def teks_nilai(kelas: str) -> str:
    harga = INFO_KELAS[kelas]["harga"]
    if harga > 0:
        return f"{rupiah(harga)} / kg"
    return "Jadi kompos" if kelas == "organik" else "Tidak bernilai jual"


# =============================================================================================
# 3. IKON SVG (line-icon, tanpa emoji)
# =============================================================================================
_IKON = {
    "brand": '<path d="M5 19c0-8 5-13 14-14 0 9-5 14-13 14"/><path d="M5 19c3-5 6-8 10-10"/>',
    "plastik": '<path d="M10 2h4M10 2v3L8 8v12a2 2 0 0 0 2 2h4a2 2 0 0 0 2-2V8l-2-3V2"/><path d="M8 12h8"/>',
    "kertas": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
    "logam": '<path d="M6 6c0-1.1 2.7-2 6-2s6 .9 6 2-2.7 2-6 2-6-.9-6-2z"/><path d="M6 6v12c0 1.1 2.7 2 6 2s6-.9 6-2V6"/><path d="M6 12c0 1.1 2.7 2 6 2s6-.9 6-2"/>',
    "kaca": '<path d="M7 3h10v5a5 5 0 0 1-10 0z"/><path d="M12 13v7M8 21h8"/>',
    "organik": '<path d="M12 21v-9"/><path d="M12 12c0-4-3-6-7-6 0 4 3 6 7 6z"/><path d="M12 14c0-3 2.5-5 6-5 0 3-2.5 5-6 5z"/>',
    "residu": '<path d="M4 7h16M10 11v6M14 11v6"/><path d="M6 7l1 13h10l1-13M9 7V4h6v3"/>',
    "upload": '<path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
    "image": '<rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="9" cy="9" r="1.8"/><path d="M21 15l-5-5L5 21"/>',
    "scan": '<path d="M4 8V6a2 2 0 0 1 2-2h2M16 4h2a2 2 0 0 1 2 2v2M20 16v2a2 2 0 0 1-2 2h-2M8 20H6a2 2 0 0 1-2-2v-2"/><path d="M4 12h16"/>',
    "check": '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.7 2.7L16 9.5"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
    "tip": '<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>',
    "coin": '<circle cx="12" cy="12" r="9"/><path d="M14.5 9.2c-.6-.8-1.5-1.2-2.5-1.2-1.4 0-2.5.8-2.5 2s1 1.7 2.5 2 2.5.8 2.5 2-1.1 2-2.5 2c-1 0-2-.4-2.5-1.2M12 6.5V8M12 16v1.5"/>',
    "flag": '<path d="M5 21V4M5 4h11l-2 4 2 4H5"/>',
}


def ikon(nama: str, ukuran: int = 24) -> str:
    return (
        f'<svg class="ic" width="{ukuran}" height="{ukuran}" viewBox="0 0 24 24" fill="none" '
        f'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" '
        f'aria-hidden="true">{_IKON[nama]}</svg>'
    )


def html(teks: str) -> str:
    """Rapatkan HTML (buang indentasi & baris kosong) agar tidak dibaca sebagai blok kode markdown."""
    return "\n".join(b.strip() for b in teks.splitlines() if b.strip())


@st.cache_data(show_spinner=False)
def sumber_foto_hero(urutan: tuple[str, ...], cadangan: tuple[str, ...]) -> list[str]:
    """Ubah daftar path/URL menjadi nilai CSS url(...). File lokal disematkan sebagai data URI."""
    dasar = [Path(__file__).resolve().parent, Path(__file__).resolve().parent.parent, Path.cwd()]
    hasil = []
    for i, ref in enumerate(urutan):
        uri = None
        if ref.startswith(("http://", "https://", "data:")):
            uri = ref
        else:
            for d in dasar:
                f = d / ref
                if f.is_file():
                    mime = "image/png" if f.suffix.lower() == ".png" else "image/jpeg"
                    uri = f"data:{mime};base64," + base64.b64encode(f.read_bytes()).decode()
                    break
        if uri is None:
            uri = cadangan[i % len(cadangan)]
        hasil.append(uri)
    return hasil


def favicon() -> Image.Image:
    """Ikon tab browser dibuat dengan Pillow (tanpa emoji)."""
    s = 128
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=32, fill="#10372b")
    d.polygon([(34, 94), (30, 52), (60, 28), (98, 30), (96, 66), (70, 96)], fill="#ffffff")
    d.line([(34, 94), (80, 48)], fill="#10372b", width=7)
    return im


# =============================================================================================
# 4. CSS
# =============================================================================================
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');
:root{
  --forest:#10372b; --forest2:#165440; --mint:#e6f4ee; --mint2:#eef7f3; --line:#d3e8de;
  --ink:#10251d; --muted:#5d7a6d; --white:#ffffff; --accent:#2fd18a; --warn:#b4570a; --warnbg:#fff4e5;
}
html,body,.stApp,[class*="css"]{font-family:'Plus Jakarta Sans',system-ui,-apple-system,'Segoe UI',sans-serif;}
html,body{overflow-x:hidden;}
.stApp{color:var(--ink);overflow-x:hidden;isolation:isolate;
  background:linear-gradient(160deg,#ffffff 0%,#f4faf2 55%,#eef8ea 100%);}
[data-testid="stElementContainer"]:has(.bg-blobs){position:absolute;height:0;margin:0;padding:0;}

/* Latar blob organik: 4 lapisan blur, tiap lapisan beda arah, durasi (13/17/23/29 dtk, tidak berkelipatan) dan lintasan */
.bg-blobs{position:fixed;inset:0;z-index:-1;pointer-events:none;overflow:hidden;}
.bg-blobs i{position:absolute;display:block;border-radius:50%;filter:blur(100px);will-change:transform;}
.bg-blobs .b1{width:74vmax;height:74vmax;left:-20vmax;top:-12vmax;
  background:radial-gradient(circle at 50% 50%,#99d68b 0%,rgba(153,214,139,.82) 40%,rgba(153,214,139,0) 72%);
  animation:blob-1 17s ease-in-out infinite alternate;}
.bg-blobs .b2{width:62vmax;height:62vmax;right:-18vmax;top:-4vmax;
  background:radial-gradient(circle at 50% 50%,#bfe6b3 0%,rgba(191,230,179,.85) 42%,rgba(191,230,179,0) 72%);
  animation:blob-2 23s ease-in-out infinite alternate-reverse;}
.bg-blobs .b3{width:58vmax;height:58vmax;left:8vw;bottom:-20vmax;
  background:radial-gradient(circle at 50% 50%,#b2e0a5 0%,rgba(178,224,165,.8) 42%,rgba(178,224,165,0) 72%);
  animation:blob-3 13s ease-in-out infinite alternate;}
.bg-blobs .b4{width:44vmax;height:44vmax;right:4vw;bottom:-14vmax;
  background:radial-gradient(circle at 50% 50%,rgba(220,242,212,1) 0%,rgba(220,242,212,.6) 42%,rgba(220,242,212,0) 72%);
  animation:blob-4 29s ease-in-out infinite alternate;}
@keyframes blob-1{
  0%{transform:translate3d(0,0,0) scale(1);}
  50%{transform:translate3d(14vw,10vh,0) scale(1.12);}
  100%{transform:translate3d(30vw,26vh,0) scale(.94);}}
@keyframes blob-2{
  0%{transform:translate3d(0,0,0) rotate(0deg) scale(1);}
  33%{transform:translate3d(-12vw,14vh,0) rotate(30deg) scale(1.1);}
  66%{transform:translate3d(-6vw,34vh,0) rotate(70deg) scale(.92);}
  100%{transform:translate3d(-22vw,22vh,0) rotate(120deg) scale(1.06);}}
@keyframes blob-3{
  0%{transform:translate3d(-8vw,4vh,0) scale(1);}
  40%{transform:translate3d(14vw,-8vh,0) scale(1.08);}
  100%{transform:translate3d(30vw,-22vh,0) scale(.96);}}
@keyframes blob-4{
  0%{transform:translate3d(0,0,0) scale(1) rotate(0deg);}
  50%{transform:translate3d(-26vw,-14vh,0) scale(1.14) rotate(-40deg);}
  100%{transform:translate3d(-40vw,-4vh,0) scale(.9) rotate(-90deg);}}
@media (max-width:600px){.bg-blobs i{filter:blur(70px);}}
@media (prefers-reduced-motion:reduce){.bg-blobs i{animation:none;}}
#MainMenu,footer,[data-testid="stToolbar"],[data-testid="stDecoration"],[data-testid="stStatusWidget"]{display:none!important;visibility:hidden!important;}
header[data-testid="stHeader"],[data-testid="stHeader"]{background:transparent!important;height:0;}
.block-container{max-width:1180px;padding:1.4rem 1.6rem 3rem;}
.ic{display:block;flex:none;}

/* Topbar */
.topbar{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:18px;}
.brand{display:flex;align-items:center;gap:12px;font-weight:800;font-size:1.12rem;color:var(--forest);letter-spacing:-.01em;}
.brand-mark{width:42px;height:42px;border-radius:14px;background:var(--forest);color:#fff;display:flex;align-items:center;justify-content:center;}
.brand small{display:block;font-weight:500;font-size:.74rem;color:var(--muted);letter-spacing:0;margin-top:1px;}
.chip{display:inline-flex;align-items:center;gap:8px;background:var(--white);border:1px solid var(--line);color:var(--forest);padding:8px 14px;border-radius:999px;font-size:.8rem;font-weight:700;white-space:nowrap;}
.chip .dot{width:8px;height:8px;border-radius:50%;background:var(--accent);box-shadow:0 0 0 4px rgba(47,209,138,.2);}
.chip.demo .dot{background:#f2a33a;box-shadow:0 0 0 4px rgba(242,163,58,.22);}

/* Hero */
.hero{position:relative;overflow:hidden;border-radius:32px;padding:38px 42px;color:#fff;
  background:radial-gradient(120% 140% at 100% 0%,#1f7a59 0%,rgba(31,122,89,0) 55%),linear-gradient(135deg,#10372b 0%,#165440 100%);
  display:grid;grid-template-columns:1.25fr .75fr;align-items:center;gap:24px;margin-bottom:20px;box-shadow:0 18px 40px -22px rgba(16,55,43,.7);}
.hero h1{margin:0 0 10px;font-size:2.35rem;line-height:1.1;font-weight:800;letter-spacing:-.025em;color:#fff;padding:0;}
.hero p{margin:0 0 20px;font-size:1rem;line-height:1.6;color:rgba(255,255,255,.82);max-width:520px;}
.pills{display:flex;flex-wrap:wrap;gap:8px;}
.pill{display:inline-flex;align-items:center;gap:8px;background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.22);padding:8px 14px;border-radius:999px;font-size:.8rem;font-weight:600;color:#fff;}
.pill .ic{color:var(--accent);}
.hero-art{position:relative;height:190px;display:flex;align-items:center;justify-content:center;}
.hero-art .ripple{position:relative;width:88px;height:88px;overflow:visible;}
.hero-art .ring{position:absolute;inset:0;border-radius:50%;border:1px solid rgba(255,255,255,.45);opacity:0;pointer-events:none;
  animation:riak 3.6s ease-out infinite;will-change:transform,opacity;}
.hero-art .r2{animation-delay:1.2s;} .hero-art .r3{animation-delay:2.4s;}
.hero-art .core{position:relative;z-index:2;width:100%;height:100%;border-radius:30px;background:#fff;color:var(--forest);display:flex;align-items:center;justify-content:center;
  box-shadow:0 14px 30px -10px rgba(0,0,0,.45),0 0 0 0 rgba(255,255,255,.0);transform:rotate(-6deg);animation:denyut 3.2s ease-in-out infinite;will-change:transform;}
@keyframes riak{
  0%{transform:scale(.75);opacity:.7;}
  100%{transform:scale(2.1);opacity:0;}}
@keyframes denyut{
  0%,100%{transform:rotate(-6deg) scale(1);box-shadow:0 14px 30px -10px rgba(0,0,0,.45),0 0 0 0 rgba(255,255,255,0);}
  50%{transform:rotate(-6deg) scale(1.06);box-shadow:0 20px 38px -10px rgba(0,0,0,.35),0 0 0 10px rgba(255,255,255,.14);}}
@media (prefers-reduced-motion:reduce){.hero-art .ring{animation:none;opacity:.25;transform:scale(1.5);}.hero-art .core{animation:none;}}

/* Slideshow latar hero (murni CSS) */
.hero-bg{position:absolute;inset:0;z-index:0;overflow:hidden;border-radius:inherit;}
.hero-track{display:flex;width:400%;height:100%;will-change:transform;transform:translate3d(-75%,0,0);
  animation:hero-geser calc(var(--hero-detik,5s) * 3) infinite;}
.hero-slide{flex:0 0 25%;height:100%;background-color:#165440;background-size:cover;background-position:center;}
.hero-overlay{position:absolute;inset:0;z-index:1;border-radius:inherit;
  background:linear-gradient(90deg,rgba(13,51,39,.90) 0%,rgba(22,89,67,.72) 55%,rgba(16,55,43,.45) 100%);}
.hero>.hero-copy,.hero>.hero-art{position:relative;z-index:2;}
@keyframes hero-geser{
  0%,27%{transform:translate3d(-75%,0,0);animation-timing-function:cubic-bezier(.65,0,.35,1);}
  33.33%,60.66%{transform:translate3d(-50%,0,0);animation-timing-function:cubic-bezier(.65,0,.35,1);}
  66.66%,94%{transform:translate3d(-25%,0,0);animation-timing-function:cubic-bezier(.65,0,.35,1);}
  100%{transform:translate3d(0,0,0);}
}
@media (prefers-reduced-motion:reduce){.hero-track{animation:none;}}

/* Kategori */
.section-title{font-weight:800;font-size:1.05rem;color:var(--forest);margin:6px 2px 12px;letter-spacing:-.01em;display:flex;align-items:baseline;justify-content:space-between;gap:10px;}
.section-title span{font-size:.78rem;font-weight:700;color:#3b5a4c;}
.cats{display:grid;grid-template-columns:repeat(6,1fr);gap:12px;margin-bottom:22px;}
.cat{background:var(--white);border:1px solid var(--line);border-radius:22px;padding:16px 8px 14px;text-align:center;color:var(--forest);transition:all .2s ease;}
.cat .ico{width:46px;height:46px;margin:0 auto 9px;border-radius:16px;background:var(--mint);display:flex;align-items:center;justify-content:center;}
.cat b{display:block;font-size:.86rem;font-weight:700;}
.cat small{display:block;margin-top:2px;font-size:.68rem;color:var(--muted);font-weight:500;}
.cat.active{background:var(--forest);border-color:var(--forest);color:#fff;box-shadow:0 14px 26px -14px rgba(16,55,43,.9);transform:translateY(-2px);}
.cat.active .ico{background:rgba(255,255,255,.14);color:var(--accent);}
.cat.active small{color:rgba(255,255,255,.7);}

/* Kartu workspace */
.st-key-card_kiri{background:var(--white);border-radius:28px;padding:24px 24px 22px;border:1px solid var(--line);box-shadow:0 16px 34px -26px rgba(16,55,43,.5);}
.card{background:var(--white);border-radius:28px;padding:24px;border:1px solid var(--line);box-shadow:0 16px 34px -26px rgba(16,55,43,.5);}
.card-head{display:flex;align-items:center;gap:10px;font-weight:800;font-size:1.02rem;color:var(--forest);margin-bottom:14px;}
.card-head .ic{color:var(--forest2);}
.preview{width:100%;max-height:340px;object-fit:cover;border-radius:22px;display:block;margin:6px 0 16px;background:var(--mint);}
.fname{font-size:.78rem;color:var(--muted);margin:-8px 2px 14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.hint{font-size:.78rem;color:var(--muted);margin-top:10px;line-height:1.5;}

/* Uploader & tombol */
[data-testid="stFileUploader"] label{display:none;}
[data-testid="stFileUploaderDropzone"]{border:2px dashed #9fd2bb!important;border-radius:22px!important;background:var(--mint2)!important;padding:22px!important;}
[data-testid="stFileUploaderDropzone"]:hover{border-color:var(--forest2)!important;background:#e9f6f0!important;}
[data-testid="stFileUploaderDropzone"] button{border-radius:999px!important;border:1.5px solid var(--forest)!important;color:var(--forest)!important;font-weight:700!important;background:#fff!important;}
[data-testid="stFileUploaderFile"]{display:none;}
.stButton,[data-testid="stButton"],.st-key-card_kiri [data-testid="stElementContainer"]{width:100%!important;}
.st-key-card_kiri .stButton{margin-top:14px;}
.stButton button,[data-testid="stBaseButton-primary"]{width:100%!important;}
.stButton>button,[data-testid="stBaseButton-primary"],[data-testid="stBaseButton-secondary"]{width:100%;border-radius:999px;font-weight:700;font-family:inherit;padding:.8rem 1.2rem;border:none;}
.stButton>button[kind="primary"],[data-testid="stBaseButton-primary"]{background:var(--forest)!important;color:#fff!important;box-shadow:0 12px 22px -12px rgba(16,55,43,.9);}
.stButton>button[kind="primary"]:hover,[data-testid="stBaseButton-primary"]:hover{background:var(--forest2)!important;}
.stButton>button:disabled,[data-testid="stBaseButton-primary"]:disabled{background:#c9ddd3!important;color:#6f8b7e!important;box-shadow:none;}
.stButton>button p{font-weight:700;}

/* Hasil */
.res-top{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:16px;}
.res-name{display:flex;align-items:center;gap:14px;min-width:0;}
.res-ico{width:58px;height:58px;border-radius:20px;background:var(--forest);color:var(--accent);display:flex;align-items:center;justify-content:center;}
.res-name small{display:block;font-size:.72rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);}
.res-name h2{margin:0;padding:0;font-size:1.7rem;line-height:1.15;font-weight:800;color:var(--forest);letter-spacing:-.02em;}
.res-name em{display:block;font-style:normal;font-size:.8rem;color:var(--muted);font-weight:500;margin-top:2px;}
.badge{background:var(--mint);color:var(--forest);border-radius:999px;padding:9px 16px;font-weight:800;font-size:.9rem;display:inline-flex;align-items:center;gap:8px;border:1px solid var(--line);}
.badge .ic{color:var(--forest2);}
.warn{display:flex;gap:10px;align-items:flex-start;background:var(--warnbg);color:var(--warn);border-radius:16px;padding:12px 14px;font-size:.82rem;line-height:1.5;font-weight:600;margin-bottom:14px;}
.meta{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:14px;}
.meta div{background:var(--mint);border-radius:18px;padding:14px 16px;}
.meta small{display:flex;align-items:center;gap:6px;font-size:.72rem;font-weight:700;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);}
.meta b{display:block;margin-top:5px;font-size:1.02rem;color:var(--forest);font-weight:800;}
.tipbox{background:var(--mint2);border:1px solid var(--line);border-radius:18px;padding:16px;margin-bottom:18px;}
.tiph{display:flex;align-items:center;gap:8px;margin:0 0 6px;font-size:.9rem;font-weight:800;color:var(--forest);}
.tiph .ic{color:var(--forest2);}
.tipbox p{margin:0 0 12px;font-size:.88rem;line-height:1.6;color:#2c4a3d;}
.tipsub{margin:0 0 8px;font-size:.72rem;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);font-weight:700;}
.tags{display:flex;flex-wrap:wrap;gap:7px;}
.tags span{background:#fff;border:1px solid var(--line);color:var(--forest);padding:5px 12px;border-radius:999px;font-size:.78rem;font-weight:600;}
.prob-title{font-weight:800;font-size:.92rem;color:var(--forest);margin:0 0 12px;}
.prob{display:grid;grid-template-columns:86px 1fr 56px;align-items:center;gap:12px;margin-bottom:10px;font-size:.82rem;font-weight:600;color:#2c4a3d;}
.prob .bar{height:10px;border-radius:999px;background:var(--mint);overflow:hidden;}
.prob .bar i{display:block;height:100%;border-radius:999px;background:#a9d9c3;}
.prob.top{color:var(--forest);font-weight:800;}
.prob.top .bar i{background:linear-gradient(90deg,var(--forest),#1f7a59);}
.prob span:last-child{text-align:right;font-variant-numeric:tabular-nums;}
.demo-note{margin-top:14px;font-size:.74rem;color:var(--muted);line-height:1.5;display:flex;gap:8px;align-items:flex-start;}

/* State kosong */
.empty{text-align:center;padding:34px 10px 26px;}
.empty .ei{width:78px;height:78px;margin:0 auto 16px;border-radius:26px;background:var(--mint);color:var(--forest2);display:flex;align-items:center;justify-content:center;}
.empty h3{margin:0 0 6px;padding:0;font-size:1.15rem;font-weight:800;color:var(--forest);}
.empty p{margin:0 auto 18px;max-width:340px;font-size:.88rem;line-height:1.6;color:var(--muted);}
.steps{display:grid;gap:10px;max-width:360px;margin:0 auto;text-align:left;}
.steps div{display:flex;align-items:center;gap:12px;background:var(--mint2);border:1px solid var(--line);border-radius:16px;padding:11px 14px;font-size:.84rem;font-weight:600;color:var(--forest);}
.steps b{flex:none;width:26px;height:26px;border-radius:50%;background:var(--forest);color:#fff;font-size:.78rem;display:flex;align-items:center;justify-content:center;}
.err{background:#fdecec;color:#a12b2b;border-radius:16px;padding:12px 14px;font-size:.84rem;font-weight:600;margin-top:10px;}
.foot{text-align:center;color:#3b5a4c;font-size:.76rem;margin-top:26px;}

/* Tablet */
@media (max-width:900px){
  .block-container{padding:1rem 1.1rem 2.5rem;}
  .hero{grid-template-columns:1fr;padding:30px 28px;gap:6px;}
  .hero h1{font-size:2rem;}
  .hero-art{height:130px;order:-1;justify-content:flex-start;}
  .hero-art .ripple{width:62px;height:62px;margin-left:16px;}
  .hero-art .core{border-radius:21px;}
  .hero-art .core .ic{width:30px;height:30px;}
  .cats{grid-template-columns:repeat(3,1fr);}
  .hero-overlay{background:linear-gradient(135deg,rgba(13,51,39,.92) 0%,rgba(22,89,67,.80) 60%,rgba(16,55,43,.62) 100%);}
}
/* Mobile */
@media (max-width:700px){
  [data-testid="stHorizontalBlock"]{flex-direction:column!important;gap:16px!important;}
  [data-testid="stColumn"],[data-testid="column"]{width:100%!important;min-width:100%!important;flex:1 1 100%!important;}
}
@media (max-width:600px){
  .block-container{padding:.7rem .75rem 2rem;}
  .topbar{margin-bottom:12px;}
  .brand{font-size:1rem;} .brand small{display:none;} .brand-mark{width:38px;height:38px;border-radius:13px;}
  .chip{padding:7px 11px;font-size:.74rem;}
  .hero{padding:22px 20px;border-radius:26px;} .hero h1{font-size:1.6rem;} .hero p{font-size:.9rem;margin-bottom:16px;}
  .hero-art{height:92px;}
  .hero-art .ripple{width:48px;height:48px;margin-left:12px;}
  .hero-art .core{border-radius:16px;} .hero-art .core .ic{width:24px;height:24px;}
  .cats{grid-template-columns:repeat(2,1fr);gap:10px;}
  .cat{padding:14px 8px 12px;border-radius:20px;}
  .st-key-card_kiri,.card{padding:18px 16px;border-radius:24px;}
  .res-name h2{font-size:1.4rem;} .res-ico{width:50px;height:50px;border-radius:17px;}
  .meta{grid-template-columns:1fr;}
  .prob{grid-template-columns:70px 1fr 50px;gap:9px;}
  .preview{max-height:260px;}
}
/* ===== Tab, form, tabel, dashboard (konsisten di semua tab) ===== */
.stTabs [data-baseweb="tab-list"]{gap:6px;border-bottom:1px solid var(--line);padding:0 2px;background:transparent;}
.stTabs [data-baseweb="tab"]{height:auto;padding:12px 18px;border-radius:12px 12px 0 0;background:transparent!important;
  border:none!important;outline:none!important;box-shadow:none!important;color:var(--muted);transition:background .18s ease,color .18s ease;}
.stTabs [data-baseweb="tab"] p,.stTabs [data-baseweb="tab"] [data-testid="stMarkdownContainer"] p{font-size:.95rem!important;font-weight:700!important;color:inherit!important;}
.stTabs [data-baseweb="tab"]:hover{background:rgba(16,55,43,.07)!important;color:var(--forest);}
.stTabs [data-baseweb="tab"][aria-selected="true"]{color:var(--forest);}
.stTabs [data-baseweb="tab"]:focus,.stTabs [data-baseweb="tab"]:active{outline:none!important;box-shadow:none!important;border:none!important;}
.stTabs [data-baseweb="tab"]:focus-visible{background:rgba(16,55,43,.1)!important;}
.stTabs [data-baseweb="tab-highlight"]{background-color:var(--forest)!important;height:3px!important;border-radius:3px 3px 0 0;}
.stTabs [data-baseweb="tab-border"]{display:none!important;}
.stTabs [data-baseweb="tab-panel"]{padding-top:20px;}

[data-testid="stWidgetLabel"] p{font-weight:700;font-size:.82rem;color:var(--forest);}
[data-testid="stSelectbox"] [data-baseweb="select"]>div,[data-baseweb="select"]>div{background-color:#fff!important;border-radius:14px!important;border:1px solid var(--line)!important;background:#fff!important;min-height:46px;}
[data-testid="stNumberInput"] [data-baseweb="input"]{border-radius:14px!important;border:1px solid var(--line)!important;background:#fff!important;overflow:hidden;}
[data-testid="stNumberInput"] [data-baseweb="input"]>div{background:#fff!important;}
[data-testid="stBaseButton-secondary"]{background:#fff!important;color:var(--forest)!important;border:1.5px solid var(--forest)!important;}
[data-testid="stBaseButton-secondary"]:hover{background:var(--mint)!important;}
.st-key-card_koreksi{background:var(--white);border-radius:24px;padding:18px 20px;border:1px solid var(--line);margin-top:14px;box-shadow:0 16px 34px -26px rgba(16,55,43,.5);}
.st-key-card_koreksi [data-testid="stElementContainer"]{width:100%!important;}

.st-key-bar_filter{background:var(--white);border:1px solid var(--line);border-radius:18px;padding:14px 18px;margin-bottom:16px;box-shadow:0 14px 30px -26px rgba(16,55,43,.55);}
.bar-info{display:flex;flex-wrap:wrap;gap:8px;align-items:center;min-height:40px;margin:28px 0 0;}  /* 28px = tinggi label dropdown, agar sejajar kotaknya */
.bar-info span{background:var(--mint);color:var(--forest);border-radius:999px;padding:7px 14px;font-size:.82rem;font-weight:700;}

.sec-h{font-weight:800;font-size:1.02rem;color:var(--forest);margin:22px 2px 12px;letter-spacing:-.01em;}
.st-key-kartu_grafik .sec-h{margin-top:0;}
.st-key-kartu_grafik{background:var(--white);border:1px solid var(--line);border-radius:18px;padding:18px 20px 12px;margin-top:16px;box-shadow:0 14px 30px -26px rgba(16,55,43,.55);}
.st-key-kartu_grafik [data-testid="stElementContainer"]{width:100%!important;}
.st-key-kartu_grafik [data-testid="stCaptionContainer"]{color:var(--muted);}

[data-testid="stMetric"]{background:var(--white);border:1px solid var(--line);border-radius:12px;padding:16px 18px;box-shadow:0 10px 24px -20px rgba(16,55,43,.6);}
[data-testid="stMetricLabel"] p{color:var(--muted);font-weight:700;font-size:.8rem;}
[data-testid="stMetricValue"]{color:var(--forest);font-weight:800;font-size:clamp(1.3rem,2.4vw,1.8rem);line-height:1.2;}
[data-testid="stMetricValue"] div{white-space:normal;overflow:visible;text-overflow:clip;}

.rek-list{display:grid;gap:12px;}
.rek{display:flex;gap:12px;align-items:flex-start;background:var(--white);border:1px solid var(--line);border-left:4px solid var(--forest2);border-radius:14px;padding:14px 16px;font-size:.9rem;line-height:1.55;color:#2c4a3d;}
.rek .ic{margin-top:2px;}
.rek.peringatan{background:#fff8ea;border-color:#f3dcae;border-left-color:#e8a33a;color:#6b4300;}
.rek.peringatan .ic{color:#c57f0e;}
.rek.info{background:#eaf7f5;border-color:#c8e8e3;border-left-color:#2f9e8f;color:#134e46;}
.rek.info .ic{color:#2f9e8f;}

.tbl-card{background:var(--white);border:1px solid var(--line);border-radius:18px;overflow:hidden;box-shadow:0 14px 30px -26px rgba(16,55,43,.55);}
.tbl-scroll{overflow:auto;max-height:540px;}
.tbl{width:100%;border-collapse:separate;border-spacing:0;font-size:.86rem;}
.tbl th{position:sticky;top:0;z-index:1;background:var(--mint2);color:#3b5a4c;font-size:.7rem;text-transform:uppercase;letter-spacing:.05em;font-weight:800;text-align:left;padding:13px 16px;border-bottom:1px solid var(--line);white-space:nowrap;}
.tbl td{padding:12px 16px;border-bottom:1px solid #edf5f0;color:var(--ink);white-space:nowrap;}
.tbl tbody tr:last-child td{border-bottom:none;}
.tbl tbody tr:hover td{background:#f5fbf8;}
.tbl .num{text-align:right;font-variant-numeric:tabular-nums;}
.tbl-kosong{padding:28px 16px;text-align:center;color:var(--muted);font-size:.88rem;font-weight:600;}
.kb{display:inline-flex;align-items:center;gap:7px;padding:4px 12px 4px 10px;border-radius:999px;font-weight:700;font-size:.78rem;}
.kb i{width:7px;height:7px;border-radius:50%;display:block;}
.db{display:inline-block;padding:3px 10px;border-radius:999px;font-size:.72rem;font-weight:700;}
.db.asli{background:#e3f4e8;color:#1f6a3a;}
.db.contoh{background:transparent;color:#7a6a45;border:1px dashed #cdb98a;}

/* Streamlit versi baru (komponen react-aria): selector setara untuk tab dan input */
[role="tablist"]{gap:6px;border-bottom:1px solid var(--line);}
[data-testid="stTab"]{height:auto;padding:12px 18px;border-radius:12px 12px 0 0;background:transparent!important;border:none!important;
  outline:none!important;box-shadow:none!important;color:var(--muted);transition:background .18s ease,color .18s ease;cursor:pointer;}
[data-testid="stTab"] p{font-size:.95rem!important;font-weight:700!important;color:inherit!important;}
[data-testid="stTab"]:hover{background:rgba(16,55,43,.07)!important;color:var(--forest);}
[data-testid="stTab"][aria-selected="true"]{color:var(--forest);}
[data-testid="stTab"]:focus,[data-testid="stTab"]:focus-visible,[data-testid="stTab"][data-focus-visible]{outline:none!important;box-shadow:none!important;}
[data-testid="stTab"]:focus-visible{background:rgba(16,55,43,.1)!important;}
[data-testid="stTab"]>div[data-rac]:not([data-testid]){background:var(--forest)!important;height:3px!important;border-radius:3px 3px 0 0;}
[data-testid="stSelectbox"] [role="group"],[data-testid="stNumberInputContainer"]{background:#fff!important;border:1px solid var(--line)!important;border-radius:14px!important;box-shadow:none!important;}
[data-testid="stSelectbox"] input,[data-testid="stNumberInputField"]{background:transparent!important;}
@media (max-width:600px){[data-testid="stTab"]{padding:10px 12px;}}

/* Tombol layar penuh untuk tabel (murni CSS) */
.tfs-cb{position:absolute;opacity:0;pointer-events:none;width:0;height:0;}
.tbl-bar{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:10px 14px 10px 18px;border-bottom:1px solid var(--line);background:#fff;font-size:.8rem;font-weight:700;color:#3b5a4c;}
.tfs-btn{display:inline-flex;align-items:center;gap:8px;cursor:pointer;user-select:none;background:var(--mint);color:var(--forest);border:1px solid var(--line);border-radius:999px;padding:6px 14px;font-size:.78rem;font-weight:700;transition:background .15s ease;}
.tfs-btn:hover{background:#d8eee4;}
.tfs-btn b{font-weight:700;}
.tfs-btn .fs-tutup,.tfs-btn b.fs-tutup{display:none;}
.tbl-card:has(.tfs-cb:checked){position:fixed;inset:14px;z-index:999990;display:flex;flex-direction:column;border-radius:20px;
  box-shadow:0 0 0 100vmax rgba(10,30,22,.6),0 30px 60px -20px rgba(0,0,0,.5);}
.tbl-card:has(.tfs-cb:checked) .tbl-scroll{max-height:none;flex:1;}
.tbl-card:has(.tfs-cb:checked) .fs-buka,.tbl-card:has(.tfs-cb:checked) b.fs-buka{display:none;}
.tbl-card:has(.tfs-cb:checked) .fs-tutup{display:block;}
.tbl-card:has(.tfs-cb:checked) b.fs-tutup{display:inline;}
.tfs-cb:focus-visible~.tbl-bar .tfs-btn{outline:2px solid var(--forest);outline-offset:2px;}

@media (min-width:701px) and (max-width:900px){
  .st-key-grid_metrik [data-testid="stHorizontalBlock"]{flex-wrap:wrap!important;gap:12px!important;}
  .st-key-grid_metrik [data-testid="stColumn"]{flex:1 1 calc(50% - 12px)!important;min-width:calc(50% - 12px)!important;}
}
@media (max-width:700px){.bar-info{margin-top:2px;}}
@media (max-width:600px){
  .stTabs [data-baseweb="tab"]{padding:10px 12px;}
  .st-key-bar_filter{padding:12px 14px;}
  .tbl th,.tbl td{padding:10px 12px;}
  .st-key-kartu_grafik{padding:14px 12px 10px;}
}
</style>
"""


# =============================================================================================
# 5. KOMPONEN TAMPILAN
# =============================================================================================
def tampil_topbar() -> str:
    status = "Mode Demo" if MODE_MODEL == "dummy" else "Model Aktif"
    kelas_chip = "chip demo" if MODE_MODEL == "dummy" else "chip"
    return html(f"""
    <div class="topbar">
      <div class="brand"><div class="brand-mark">{ikon('brand', 24)}</div>
        <div>Bank Sampah Desa<small>Klasifikasi sampah dengan foto</small></div></div>
      <div class="{kelas_chip}"><span class="dot"></span>{status}</div>
    </div>""")


def tampil_hero() -> str:
    foto = sumber_foto_hero(tuple(HERO_FOTO), tuple(HERO_FOTO_CADANGAN))
    # Urutan track [1,3,2,1]: bergeser ke kanan, foto ke-1 diulang di ujung agar loop mulus tanpa lompatan.
    urutan = [foto[0], foto[2], foto[1], foto[0]]
    slide = "".join(f'<div class="hero-slide" style="background-image:url(&quot;{escape(u)}&quot;)"></div>' for u in urutan)
    return html(f"""
    <div class="hero" style="--hero-detik:{HERO_DETIK_PER_FOTO}s">
      <div class="hero-bg"><div class="hero-track">{slide}</div></div>
      <div class="hero-overlay"></div>
      <div class="hero-copy">
        <h1>Pilah sampah,<br>ubah jadi nilai.</h1>
        <p>Unggah satu foto sampah dan kenali jenisnya dalam sekejap, agar setoran ke Bank Sampah Desa lebih cepat dan tepat.</p>
        <div class="pills">
          <span class="pill">{ikon('check', 16)}6 kelas sampah</span>
          <span class="pill">{ikon('image', 16)}Cukup satu foto</span>
          <span class="pill">{ikon('coin', 16)}Estimasi nilai setoran</span>
        </div>
      </div>
      <div class="hero-art"><div class="ripple"><div class="ring r1"></div><div class="ring r2"></div><div class="ring r3"></div>
        <div class="core">{ikon('brand', 44)}</div></div></div>
    </div>""")


def tampil_kategori(aktif: str | None) -> str:
    kartu = []
    for k in URUTAN_KELAS:
        info = INFO_KELAS[k]
        sub = info["grup"].split("\u2014")[0].strip()
        kelas_css = "cat active" if k == aktif else "cat"
        kartu.append(
            f'<div class="{kelas_css}"><div class="ico">{ikon(k, 24)}</div>'
            f'<b>{info["nama"]}</b><small>{escape(sub)}</small></div>'
        )
    return html(f"""
    <div class="section-title">Kategori Sampah<span>6 kelas</span></div>
    <div class="cats">{''.join(kartu)}</div>""")


def tampil_kosong(ada_foto: bool) -> str:
    if ada_foto:
        return html(f"""
        <div class="card"><div class="empty">
          <div class="ei">{ikon('scan', 38)}</div>
          <h3>Foto siap diklasifikasi</h3>
          <p>Tekan tombol <b>Klasifikasi Sampah</b> di sebelah kiri untuk melihat jenis sampah, saran penanganan, dan estimasi nilainya.</p>
        </div></div>""")
    return html(f"""
    <div class="card"><div class="empty">
      <div class="ei">{ikon('image', 38)}</div>
      <h3>Belum ada hasil</h3>
      <p>Hasil klasifikasi akan muncul di sini setelah Anda mengunggah foto dan menekan tombol klasifikasi.</p>
      <div class="steps">
        <div><b>1</b>Unggah foto sampah (JPG atau PNG)</div>
        <div><b>2</b>Tekan Klasifikasi Sampah</div>
        <div><b>3</b>Lihat jenis, saran, dan estimasi nilai</div>
      </div>
    </div></div>""")


def tampil_hasil(hasil: dict) -> str:
    label, conf, probs = hasil["label"], hasil["conf"], hasil["probs"]
    info = INFO_KELAS[label]

    dikoreksi = hasil.get("dikoreksi", False)
    lencana = "Dikoreksi petugas" if dikoreksi else f"{persen(conf)} yakin"
    nilai = teks_nilai(label)
    if hasil["harga"] > 0:
        nilai = f"{rupiah(hasil['nilai'])} ({hasil['berat']:g} kg)"

    peringatan = ""
    if conf < AMBANG_YAKIN and not dikoreksi:
        peringatan = html(f"""
        <div class="warn">{ikon('info', 20)}<div>Tingkat keyakinan di bawah {persen(AMBANG_YAKIN, 0)}.
        Coba foto ulang dengan cahaya lebih terang, satu jenis sampah saja, dan objek berada di tengah.</div></div>""")

    contoh = "".join(f"<span>{escape(c)}</span>" for c in info["contoh"])
    urut = sorted(probs.items(), key=lambda kv: kv[1], reverse=True)
    baris = []
    for i, (k, p) in enumerate(urut):
        lebar = max(p * 100, 1.5)
        top = " top" if i == 0 else ""
        baris.append(
            f'<div class="prob{top}"><span>{INFO_KELAS[k]["nama"]}</span>'
            f'<div class="bar"><i style="width:{lebar:.1f}%"></i></div><span>{persen(p)}</span></div>'
        )

    catatan = ""
    if MODE_MODEL == "dummy":
        catatan = html(f"""
        <div class="demo-note">{ikon('info', 16)}<div>Mode demo: hasil ini dibuat secara acak dan belum berasal dari model
        yang sudah dilatih.</div></div>""")

    return html(f"""
    <div class="card">
      <div class="card-head">{ikon('scan', 22)}Hasil Klasifikasi</div>
      <div class="res-top">
        <div class="res-name"><div class="res-ico">{ikon(label, 30)}</div>
          <div><small>Jenis sampah</small><h2>{info['nama']}</h2><em>{escape(info['grup'])}</em></div></div>
        <div class="badge">{ikon('check', 18)}{lencana}</div>
      </div>
      {peringatan}
      <div class="meta">
        <div><small>{ikon('flag', 14)}Status</small><b>{info['status']}</b></div>
        <div><small>{ikon('coin', 14)}Estimasi Nilai</small><b>{nilai}</b></div>
      </div>
      <div class="tipbox">
        <div class="tiph">{ikon('tip', 18)}Saran Penanganan</div>
        <p>{escape(info['saran'])}</p>
        <div class="tipsub">Contoh sampah</div>
        <div class="tags">{contoh}</div>
      </div>
      <div class="prob-title">Distribusi Probabilitas</div>
      {''.join(baris)}
      {catatan}
    </div>""")


# =============================================================================================
# 6. LOGIKA APLIKASI
# =============================================================================================
def muat_gambar(berkas) -> Image.Image:
    """UploadedFile -> PIL RGB. Melempar ValueError dengan pesan siap tampil."""
    try:
        img = Image.open(io.BytesIO(berkas.getvalue()))
        img.load()
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Exception:
        raise ValueError("File tidak dapat dibaca sebagai gambar. Gunakan foto JPG atau PNG yang utuh.")
    if max(img.size) > 12000:
        raise ValueError("Resolusi foto terlalu besar. Perkecil foto lalu coba lagi.")
    return img


def ke_data_uri(img: Image.Image, sisi: int = 900) -> str:
    kecil = img.copy()
    kecil.thumbnail((sisi, sisi))
    buf = io.BytesIO()
    kecil.save(buf, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def tanda_berkas(berkas) -> tuple | None:
    return None if berkas is None else (berkas.name, berkas.size)


def simpan_hasil(r: dict, tanda) -> None:
    st.session_state.hasil = {
        "id": r["id"], "label": r["kelas_final"], "conf": r["confidence"], "probs": r["probabilitas"],
        "berat": r["berat_kg"], "harga": r["harga_per_kg"], "nilai": r["nilai_estimasi"],
        "dikoreksi": r.get("kelas_koreksi") is not None, "tanda": tanda,
    }


def klasifikasi() -> None:
    """Callback tombol: kirim foto ke POST /predict (hasil otomatis tersimpan di MongoDB)."""
    berkas = st.session_state.get("uploader")
    st.session_state.galat = None
    if berkas is None:
        return
    try:
        muat_gambar(berkas)
        r = api.klasifikasi(st.session_state.id_warga, st.session_state.berat,
                            berkas.name, berkas.getvalue(), berkas.type)
    except (ValueError, api.GalatAPI) as e:
        st.session_state.hasil = None
        st.session_state.galat = str(e)
        return
    simpan_hasil(r, tanda_berkas(berkas))


def koreksi() -> None:
    hasil = st.session_state.hasil
    try:
        simpan_hasil(api.koreksi(hasil["id"], st.session_state.label_benar), hasil["tanda"])
        st.session_state.galat = None
    except api.GalatAPI as e:
        st.session_state.galat = str(e)


def main() -> None:
    global MODE_MODEL
    st.set_page_config(page_title="Bank Sampah Desa", page_icon=favicon(), layout="wide")
    st.markdown(CSS + '<div class="bg-blobs"><i class="b1"></i><i class="b2"></i><i class="b3"></i><i class="b4"></i></div>',
                unsafe_allow_html=True)

    st.session_state.setdefault("hasil", None)
    st.session_state.setdefault("galat", None)

    try:
        status = api.status()
        warga = api.daftar_warga()
        for h in api.harga():
            INFO_KELAS[h["kelas"]]["harga"] = h["harga_per_kg"]
    except api.GalatAPI as e:
        st.error(str(e))
        st.stop()
    MODE_MODEL = "dummy" if status["mode_model"] == "dummy" else "asli"
    nama_warga = {w["id_warga"]: w["nama"] for w in warga}

    # Hasil lama dibuang bila foto diganti atau dihapus
    berkas = st.session_state.get("uploader")
    hasil = st.session_state.hasil
    if hasil is not None and hasil["tanda"] != tanda_berkas(berkas):
        st.session_state.hasil = hasil = None
        st.session_state.galat = None

    st.markdown(tampil_topbar(), unsafe_allow_html=True)
    tab_setor, tab_riwayat, tab_dashboard = st.tabs(["Setor Sampah", "Riwayat", "Dashboard"])
    with tab_setor:
        st.markdown(tampil_hero(), unsafe_allow_html=True)
        st.markdown(tampil_kategori(hasil["label"] if hasil else None), unsafe_allow_html=True)

        kiri, kanan = st.columns([1, 1.1], gap="large")

        with kiri:
            with st.container(key="card_kiri"):
                st.markdown(html(f'<div class="card-head">{ikon("upload", 22)}Unggah Foto Sampah</div>'),
                            unsafe_allow_html=True)
                st.file_uploader("Foto sampah", type=["jpg", "jpeg", "png"], key="uploader",
                                 label_visibility="collapsed")
                berkas = st.session_state.get("uploader")

                if berkas is not None:
                    try:
                        img = muat_gambar(berkas)
                        st.markdown(html(f"""
                        <img class="preview" src="{ke_data_uri(img)}" alt="Pratinjau foto sampah">
                        <div class="fname">{escape(berkas.name)} \u00b7 {img.width}\u00d7{img.height} px</div>"""),
                                    unsafe_allow_html=True)
                    except ValueError as e:
                        st.markdown(f'<div class="err">{escape(str(e))}</div>', unsafe_allow_html=True)
                        berkas = None
                else:
                    st.markdown(
                        '<div class="hint">Format JPG, JPEG, atau PNG. Foto satu jenis sampah dengan cahaya cukup dan '
                        'latar polos memberi hasil terbaik.</div>', unsafe_allow_html=True)

                st.selectbox("Warga penyetor", list(nama_warga), key="id_warga",
                             format_func=lambda i: f"{nama_warga[i]} ({i})")
                st.number_input("Berat (kg)", min_value=0.1, max_value=500.0, value=1.0, step=0.1, key="berat")
                st.button("Klasifikasi Sampah", type="primary", on_click=klasifikasi,
                          disabled=berkas is None or not warga)
                if not warga:
                    st.info("Belum ada data warga. Jalankan: python -m app.seed")
                if st.session_state.galat:
                    st.markdown(f'<div class="err">{escape(st.session_state.galat)}</div>', unsafe_allow_html=True)

        with kanan:
            if st.session_state.hasil:
                st.markdown(tampil_hasil(st.session_state.hasil), unsafe_allow_html=True)
                with st.container(key="card_koreksi"):
                    st.selectbox("Label benar menurut petugas", URUTAN_KELAS, key="label_benar",
                                 index=URUTAN_KELAS.index(st.session_state.hasil["label"]),
                                 format_func=lambda k: INFO_KELAS[k]["nama"])
                    st.button("Simpan label", on_click=koreksi)
            else:
                st.markdown(tampil_kosong(berkas is not None), unsafe_allow_html=True)
    with tab_riwayat:
        halaman.riwayat(nama_warga, rupiah)
    with tab_dashboard:
        halaman.dashboard(rupiah)

    st.markdown('<div class="foot">Bank Sampah Desa \u00b7 Klasifikasi 6 kelas sampah</div>', unsafe_allow_html=True)


main()