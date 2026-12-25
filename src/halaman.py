"""Tab Riwayat dan Dashboard. Data diambil dari REST API.

Hanya tampilan yang dirapikan: pemanggilan API, kolom, dan perhitungan sama seperti sebelumnya.
Gaya CSS (kelas ``bar-info``, ``tbl``, ``rek`` dst.) didefinisikan di ``app.py``.
"""
from html import escape

import pandas as pd
import streamlit as st

import api

# Warna per kelas: (latar badge, teks badge, warna grafik). Nuansa hijau, teal, biru lembut,
# amber hangat, dan abu-abu untuk residu agar selaras dengan tema Bank Sampah.
KELAS_WARNA = {
    "plastik": ("#e4f0fb", "#1c5d99", "#5aa0de"),
    "kertas": ("#fdf0d2", "#8a5600", "#e8b04a"),
    "logam": ("#e7ebf0", "#3c4b5c", "#7d8fa6"),
    "kaca": ("#d9f2ef", "#0d6b63", "#35b3a6"),
    "organik": ("#e0f3d9", "#276a2a", "#5fb760"),
    "residu": ("#ececea", "#55605b", "#a3aca7"),
}
_WARNA_LAIN = ("#eef1ef", "#44514a", "#b7c2bc")

_IKON_REK = {
    "peringatan": '<path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18h.01"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
}


def _svg(nama: str, ukuran: int = 20) -> str:
    return (f'<svg class="ic" width="{ukuran}" height="{ukuran}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{_IKON_REK[nama]}</svg>')


def _judul(teks: str) -> None:
    st.markdown(f'<div class="sec-h">{escape(teks)}</div>', unsafe_allow_html=True)


def _badge_kelas(kelas: str) -> str:
    bg, fg, titik = KELAS_WARNA.get(kelas, _WARNA_LAIN)
    return (f'<span class="kb" style="background:{bg};color:{fg}">'
            f'<i style="background:{titik}"></i>{escape(str(kelas)).capitalize()}</span>')


def _badge_data(jenis: str) -> str:
    return f'<span class="db {"contoh" if jenis == "contoh" else "asli"}">{escape(jenis)}</span>'


_IKON_FS = ('<svg class="ic fs-buka" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>'
            '<svg class="ic fs-tutup" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5"/></svg>')


def _tabel(kolom: list, baris: list, rata_kanan: tuple = (), kosong: str = "Belum ada data.",
           layar_penuh: str = "", judul: str = "") -> str:
    """Tabel HTML rapi. Setiap sel di ``baris`` adalah teks yang sudah aman (di-escape) untuk HTML.

    ``layar_penuh`` = id unik (mis. "riwayat") untuk menampilkan tombol maximize satu layar (murni CSS,
    tanpa JavaScript). Kosongkan bila tidak diperlukan.
    """
    if not baris:
        return f'<div class="tbl-card"><div class="tbl-kosong">{escape(kosong)}</div></div>'
    kepala = "".join(f'<th class="{"num" if k in rata_kanan else ""}">{escape(k)}</th>' for k in kolom)
    isi = "".join(
        "<tr>" + "".join(f'<td class="{"num" if k in rata_kanan else ""}">{sel}</td>' for k, sel in zip(kolom, b)) + "</tr>"
        for b in baris
    )
    bar = ""
    if layar_penuh:
        uid = "tfs-" + escape(layar_penuh)
        bar = (f'<input type="checkbox" id="{uid}" class="tfs-cb">'
               f'<div class="tbl-bar"><span>{escape(judul)}</span>'
               f'<label for="{uid}" class="tfs-btn" title="Perbesar / kecilkan tabel">{_IKON_FS}'
               f'<b class="fs-buka">Layar penuh</b><b class="fs-tutup">Tutup</b></label></div>')
    return (f'<div class="tbl-card">{bar}<div class="tbl-scroll"><table class="tbl"><thead><tr>{kepala}</tr></thead>'
            f'<tbody>{isi}</tbody></table></div></div>')


def riwayat(nama_warga: dict, rupiah) -> None:
    with st.container(key="bar_filter"):
        kiri, kanan = st.columns([1, 2])
        with kiri:
            pilih = st.selectbox("Filter warga", [""] + list(nama_warga), key="filter_warga",
                                 format_func=lambda i: nama_warga.get(i, "Semua warga"))
        try:
            if pilih:
                r = api.riwayat_warga(pilih)
                info = [f"{r['total_setoran']} setoran", f"{r['total_berat']:g} kg", rupiah(r["total_nilai"])]
            else:
                r = api.setoran()
                info = [f"Menampilkan {len(r['items'])} dari {r['total']} setoran terbaru"]
        except api.GalatAPI as e:
            st.error(str(e))
            return
        with kanan:
            st.markdown('<div class="bar-info">' + "".join(f"<span>{escape(t)}</span>" for t in info) + "</div>",
                        unsafe_allow_html=True)

    kolom = ["Waktu", "Warga", "Kelas", "Confidence", "Berat (kg)", "Nilai", "Data"]
    baris = []
    for d in r["items"]:
        baris.append([
            escape(d["waktu"][:16].replace("T", " ")),
            escape(str(nama_warga.get(d["id_warga"], d["id_warga"]))),
            _badge_kelas(d["kelas_final"]),
            escape(f"{d['confidence']:.0%}"),
            escape(f"{d['berat_kg']:g}") if isinstance(d["berat_kg"], (int, float)) else escape(str(d["berat_kg"])),
            escape(rupiah(d["nilai_estimasi"])),
            _badge_data("contoh" if d["mode_model"] == "seed" else "asli"),
        ])
    st.markdown(_tabel(kolom, baris, rata_kanan=("Confidence", "Berat (kg)", "Nilai"),
                       kosong="Belum ada setoran untuk ditampilkan.",
                       layar_penuh="riwayat", judul=f"{len(baris)} baris"), unsafe_allow_html=True)


def dashboard(rupiah) -> None:
    try:
        s = api.statistik()
    except api.GalatAPI as e:
        st.error(str(e))
        return
    if not s["per_bulan"]:
        st.info("Belum ada data setoran.")
        return
    kini = s["per_bulan"][-1]
    q = s["kualitas_model"]

    with st.container(key="grid_metrik"):
        a, b, c, d = st.columns(4)
        a.metric(f"Berat {kini['label']}", f"{kini['total_berat']:g} kg")
        b.metric("Estimasi nilai", rupiah(kini["total_nilai"]))
        c.metric("Jumlah setoran", kini["total_setoran"])
        d.metric("Rata-rata confidence", f"{q['rata_confidence']:.0%}" if q["rata_confidence"] is not None else "-")

    with st.container(key="kartu_grafik"):
        _judul("Berat sampah per bulan (kg)")
        df = pd.DataFrame([m["berat"] for m in s["per_bulan"]], index=[m["bulan"] for m in s["per_bulan"]])
        st.bar_chart(df, color=[KELAS_WARNA.get(k, _WARNA_LAIN)[2] for k in df.columns], height=320)
        st.caption("Bulan berjalan belum lengkap. Data bertanda contoh ikut dihitung.")

    _judul("Rekomendasi")
    kartu = "".join(
        f'<div class="rek {"peringatan" if r["tingkat"] == "peringatan" else "info"}">'
        f'{_svg("peringatan" if r["tingkat"] == "peringatan" else "info")}<div>{escape(str(r["pesan"]))}</div></div>'
        for r in s["rekomendasi"]
    )
    st.markdown(f'<div class="rek-list">{kartu}</div>' if kartu else
                '<div class="tbl-card"><div class="tbl-kosong">Belum ada rekomendasi.</div></div>',
                unsafe_allow_html=True)

    _judul("Warga teraktif")
    baris = [[f'<b>{escape(str(w["nama"]))}</b>', escape(f"{w['berat']:g}") if isinstance(w["berat"], (int, float))
              else escape(str(w["berat"])), escape(rupiah(w["nilai"])), escape(str(w["setoran"]))]
             for w in s["top_warga"]]
    st.markdown(_tabel(["Warga", "Berat (kg)", "Nilai", "Setoran"], baris,
                       rata_kanan=("Berat (kg)", "Nilai", "Setoran"), kosong="Belum ada data warga."),
                unsafe_allow_html=True)
