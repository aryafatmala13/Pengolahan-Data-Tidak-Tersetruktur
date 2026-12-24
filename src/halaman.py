"""Tab Riwayat dan Dashboard. Data diambil dari REST API."""
import pandas as pd
import streamlit as st

import api


def riwayat(nama_warga: dict, rupiah) -> None:
    pilih = st.selectbox("Filter warga", [""] + list(nama_warga), key="filter_warga",
                         format_func=lambda i: nama_warga.get(i, "Semua warga"))
    try:
        if pilih:
            r = api.riwayat_warga(pilih)
            st.caption(f"{r['total_setoran']} setoran · {r['total_berat']:g} kg · {rupiah(r['total_nilai'])}")
        else:
            r = api.setoran()
            st.caption(f"Menampilkan {len(r['items'])} dari {r['total']} setoran terbaru")
    except api.GalatAPI as e:
        st.error(str(e))
        return
    baris = [{"Waktu": d["waktu"][:16].replace("T", " "), "Warga": nama_warga.get(d["id_warga"], d["id_warga"]),
              "Kelas": d["kelas_final"], "Confidence": f"{d['confidence']:.0%}", "Berat (kg)": d["berat_kg"],
              "Nilai": rupiah(d["nilai_estimasi"]),
              "Data": "contoh" if d["mode_model"] == "seed" else "asli"} for d in r["items"]]
    st.dataframe(pd.DataFrame(baris), hide_index=True)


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
    a, b, c, d = st.columns(4)
    a.metric(f"Berat {kini['label']}", f"{kini['total_berat']:g} kg")
    b.metric("Estimasi nilai", rupiah(kini["total_nilai"]))
    c.metric("Jumlah setoran", kini["total_setoran"])
    d.metric("Rata-rata confidence", f"{q['rata_confidence']:.0%}" if q["rata_confidence"] is not None else "-")
    st.subheader("Berat sampah per bulan (kg)")
    st.bar_chart(pd.DataFrame([m["berat"] for m in s["per_bulan"]], index=[m["bulan"] for m in s["per_bulan"]]))
    st.caption("Bulan berjalan belum lengkap. Data bertanda contoh ikut dihitung.")
    st.subheader("Rekomendasi")
    for r in s["rekomendasi"]:
        (st.warning if r["tingkat"] == "peringatan" else st.info)(r["pesan"])
    st.subheader("Warga teraktif")
    st.dataframe(pd.DataFrame([{"Warga": w["nama"], "Berat (kg)": w["berat"], "Nilai": rupiah(w["nilai"]),
                                "Setoran": w["setoran"]} for w in s["top_warga"]]), hide_index=True)
