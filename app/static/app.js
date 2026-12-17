'use strict';
/* Antarmuka Bank Sampah. Semua teks dari server dimasukkan lewat textContent
   (bukan innerHTML) agar tidak ada celah XSS. */

const KELAS = ['plastik', 'kertas', 'logam', 'kaca', 'organik', 'residu'];
const WARNA = { plastik: '#2563eb', kertas: '#d97706', logam: '#64748b', kaca: '#0d9488', organik: '#16a34a', residu: '#7c3aed' };
const BLN = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des'];
const SVGNS = 'http://www.w3.org/2000/svg';
const state = { health: null, warga: [], namaWarga: {}, previewUrl: null };

const $ = (id) => document.getElementById(id);
const rupiah = (n) => new Intl.NumberFormat('id-ID', { style: 'currency', currency: 'IDR', maximumFractionDigits: 0 }).format(n || 0);
const kg = (n) => new Intl.NumberFormat('id-ID', { maximumFractionDigits: 1 }).format(n || 0) + ' kg';
const pct = (x, d = 0) => (x * 100).toFixed(d).replace('.', ',') + '%';
const bulanPendek = (b) => { const [y, m] = b.split('-'); return `${BLN[+m]} ${y.slice(2)}`; };

function h(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') e.className = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v);
  }
  for (const c of kids.flat()) {
    if (c === null || c === undefined || c === false) continue;
    e.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return e;
}
function sv(tag, attrs = {}, ...kids) {
  const e = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  for (const c of kids) e.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return e;
}

async function api(path, opts = {}) {
  let res;
  try { res = await fetch(path, opts); } catch { throw new Error('Tidak dapat terhubung ke server.'); }
  let body = null;
  try { body = await res.json(); } catch { /* bukan JSON */ }
  if (!res.ok) {
    const d = body && body.detail;
    throw new Error(typeof d === 'string' ? d : Array.isArray(d) ? d.map((x) => x.msg).join('; ') : `Kesalahan server (${res.status}).`);
  }
  return body;
}
const kunciHeader = () => {
  const k = $('in-apikey').value.trim();
  return k ? { 'X-API-Key': k } : {};
};
const badge = (kelas) => h('span', { class: 'badge', style: `background:${WARNA[kelas] || '#444'}` }, kelas);

/* ---------------------------------------------------------------- status & data awal */
async function muatStatus() {
  const pill = $('status');
  try {
    state.health = await api('/health');
    const ok = state.health.status === 'ok';
    pill.textContent = ok ? `Server OK · model: ${state.health.mode_model}` : 'Server aktif, database bermasalah';
    pill.className = 'pill ' + (ok ? 'pill-ok' : 'pill-bad');
    $('banner-dummy').hidden = state.health.mode_model !== 'dummy';
    $('wrap-apikey').hidden = !state.health.api_key_required;
    $('maks-mb').textContent = state.health.maks_upload_mb;
  } catch (e) {
    pill.textContent = 'Server tidak terhubung';
    pill.className = 'pill pill-bad';
  }
}
async function muatWarga() {
  try {
    state.warga = await api('/warga');
    state.namaWarga = Object.fromEntries(state.warga.map((w) => [w.id_warga, w.nama]));
  } catch { state.warga = []; }
  const isi = (sel, semua) => {
    sel.replaceChildren(...(semua ? [h('option', { value: '' }, 'Semua warga')] : []),
      ...state.warga.map((w) => h('option', { value: w.id_warga }, `${w.nama} (${w.id_warga})`)));
  };
  isi($('in-warga'), false);
  isi($('filter-warga'), true);
  if (!state.warga.length) $('in-warga').append(h('option', { value: '' }, 'Belum ada warga – jalankan python -m app.seed'));
}

/* ---------------------------------------------------------------- tab */
const TABS = ['setor', 'riwayat', 'dashboard'];
function tampilTab() {
  const t = TABS.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'setor';
  TABS.forEach((x) => { $('tab-' + x).hidden = x !== t; });
  document.querySelectorAll('.tab').forEach((b) => b.setAttribute('aria-current', String(b.dataset.tab === t)));
  if (t === 'riwayat') muatRiwayat();
  if (t === 'dashboard') muatDashboard();
}

/* ---------------------------------------------------------------- setor */
function setPesan(teks, jenis = '') { const m = $('msg-setor'); m.textContent = teks; m.className = 'msg ' + jenis; }

$('in-foto').addEventListener('change', (e) => {
  const f = e.target.files[0];
  if (state.previewUrl) URL.revokeObjectURL(state.previewUrl);
  const img = $('preview');
  if (!f) { img.hidden = true; return; }
  state.previewUrl = URL.createObjectURL(f);
  img.src = state.previewUrl; img.hidden = false;
});

$('form-setor').addEventListener('submit', async (e) => {
  e.preventDefault();
  const f = $('in-foto').files[0];
  const batas = (state.health?.maks_upload_mb ?? 5) * 1024 * 1024;
  if (!f) return setPesan('Pilih foto terlebih dahulu.', 'err');
  if (f.size > batas) return setPesan(`Ukuran foto melebihi ${state.health?.maks_upload_mb ?? 5} MB.`, 'err');
  const fd = new FormData();
  fd.append('id_warga', $('in-warga').value);
  fd.append('berat_kg', $('in-berat').value);
  fd.append('file', f);
  $('btn-kirim').disabled = true;
  setPesan('Memproses…');
  try {
    const d = await api('/predict', { method: 'POST', body: fd, headers: kunciHeader() });
    renderHasil(d);
    setPesan('Setoran tersimpan.', 'ok');
    $('in-foto').value = ''; $('preview').hidden = true;
  } catch (err) {
    setPesan(err.message, 'err');
  } finally {
    $('btn-kirim').disabled = false;
  }
});

function renderHasil(d, pesan = '') {
  const ambang = state.health?.ambang_confidence ?? 0.7;
  const top = Object.entries(d.probabilitas).sort((a, b) => b[1] - a[1]).slice(0, 3);
  const sel = h('select', { id: 'sel-koreksi', 'aria-label': 'Kelas yang benar' },
    KELAS.map((k) => h('option', { value: k, selected: k === d.kelas_final ? '' : null }, k)));
  const msg = h('span', { class: 'msg', role: 'status' }, pesan);
  const simpan = h('button', { class: 'btn', type: 'button', onclick: async () => {
    simpan.disabled = true;
    try {
      const baru = await api(`/setoran/${encodeURIComponent(d.id)}/koreksi`, {
        method: 'PATCH', headers: { 'Content-Type': 'application/json', ...kunciHeader() },
        body: JSON.stringify({ kelas_benar: sel.value }) });
      renderHasil(baru, 'Label tersimpan.');
    } catch (err) { msg.textContent = err.message; msg.className = 'msg err'; simpan.disabled = false; }
  } }, 'Simpan label');

  $('hasil').replaceChildren(h('div', { class: 'card hasil' },
    d.foto ? h('img', { src: '/' + d.foto, alt: 'Foto yang diunggah' }) : h('div'),
    h('div', {},
      h('h3', {}, 'Hasil klasifikasi ', badge(d.kelas_final)),
      d.mode_model === 'dummy' && h('p', { class: 'msg err' }, 'Hasil ini acak (mode demo).'),
      h('div', { class: 'row' }, h('span', {}, 'Confidence'), h('b', {}, pct(d.confidence, 1))),
      h('div', { class: 'bar' }, h('span', { style: `width:${d.confidence * 100}%;background:${WARNA[d.kelas] || '#444'}` })),
      d.confidence < ambang && h('p', { class: 'msg err' }, 'Keyakinan model rendah. Mohon periksa jenis sampah secara manual.'),
      h('div', { class: 'row' }, h('span', {}, 'Kemungkinan lain'),
        h('span', {}, top.slice(1).map(([k, p]) => `${k} ${pct(p)}`).join(' · '))),
      h('div', { class: 'row' }, h('span', {}, 'Berat'), h('b', {}, kg(d.berat_kg))),
      h('div', { class: 'row' }, h('span', {}, d.harga_per_kg === 0 ? 'Jenis ini tidak bernilai jual' : `Harga ${rupiah(d.harga_per_kg)}/kg`), h('b', {}, 'Estimasi ' + rupiah(d.nilai_estimasi))),
      h('div', { class: 'actions', style: 'margin-top:.8rem' },
        h('label', {}, 'Label benar menurut petugas', sel), simpan, msg))));
}

/* ---------------------------------------------------------------- riwayat */
function statusBaris(d) {
  const dummy = d.mode_model === 'seed' ? ' (data dummy)' : '';
  if (d.kelas_koreksi === null || d.kelas_koreksi === undefined) return 'Belum diperiksa' + dummy;
  return (d.kelas_koreksi === d.kelas ? 'Dikonfirmasi' : `Dikoreksi dari ${d.kelas}`) + dummy;
}
async function muatRiwayat() {
  const id = $('filter-warga').value;
  const tbody = document.querySelector('#tabel-riwayat tbody');
  const ring = $('ringkas-riwayat');
  try {
    let items;
    if (id) {
      const r = await api(`/warga/${encodeURIComponent(id)}/riwayat`);
      items = r.items;
      ring.textContent = `${r.total_setoran} setoran · ${kg(r.total_berat)} · ${rupiah(r.total_nilai)}`;
    } else {
      const r = await api('/setoran?limit=50');
      items = r.items;
      ring.textContent = `Menampilkan ${items.length} dari ${r.total} setoran terbaru`;
    }
    tbody.replaceChildren(...(items.length ? items.map((d) => h('tr', {},
      h('td', {}, new Date(d.waktu).toLocaleString('id-ID', { dateStyle: 'medium', timeStyle: 'short' })),
      h('td', {}, d.foto ? h('img', { src: '/' + d.foto, alt: 'Foto setoran', loading: 'lazy' }) : '–'),
      h('td', {}, state.namaWarga[d.id_warga] || d.id_warga),
      h('td', {}, badge(d.kelas_final)),
      h('td', {}, pct(d.confidence)),
      h('td', {}, kg(d.berat_kg)),
      h('td', {}, rupiah(d.nilai_estimasi)),
      h('td', {}, statusBaris(d)))) : [h('tr', {}, h('td', { colspan: 8 }, 'Belum ada setoran.'))]));
  } catch (err) {
    tbody.replaceChildren(h('tr', {}, h('td', { colspan: 8, class: 'msg err' }, err.message)));
  }
}
$('filter-warga').addEventListener('change', muatRiwayat);

/* ---------------------------------------------------------------- grafik SVG */
function skalaBagus(maks) {
  if (maks <= 0) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(maks)));
  for (const f of [1, 2, 2.5, 5, 10]) if (f * p >= maks) return f * p;
  return 10 * p;
}
function legenda(items) {
  return h('div', { class: 'legend' }, items.map(([k, teks]) =>
    h('span', {}, h('i', { style: `background:${WARNA[k]}` }), teks)));
}
function grafikBatang(el, perBulan) {
  const penuh = (m) => { const [y, mo] = m.bulan.split('-').map(Number); return (m.hari || 0) >= new Date(y, mo, 0).getDate(); };
  const berjalan = perBulan.filter((m) => !penuh(m)).pop();
  const W = Math.max(300, Math.min(640, el.clientWidth || 640)), H = W < 480 ? 250 : 300, ml = 40, mr = 8, mt = 12, mb = 30;
  const maks = skalaBagus(Math.max(...perBulan.map((m) => m.total_berat)));
  const pw = W - ml - mr, ph = H - mt - mb;
  const y = (v) => mt + ph - (v / maks) * ph;
  const lebar = pw / perBulan.length;
  const bw = Math.min(64, lebar * 0.62);
  const svg = sv('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img',
    'aria-label': 'Grafik batang bertumpuk berat sampah per bulan menurut jenis' });
  for (let i = 0; i <= 5; i++) {
    const v = (maks / 5) * i;
    svg.append(sv('line', { x1: ml, x2: W - mr, y1: y(v), y2: y(v), stroke: 'currentColor', 'stroke-opacity': 0.12 }),
      sv('text', { x: ml - 6, y: y(v) + 4, 'text-anchor': 'end' }, Math.round(v * 10) / 10));
  }
  perBulan.forEach((m, i) => {
    const x = ml + i * lebar + (lebar - bw) / 2;
    let acc = 0;
    for (const k of KELAS) {
      const v = m.berat[k] || 0;
      if (v <= 0) continue;
      const r = sv('rect', { x, y: y(acc + v), width: bw, height: y(acc) - y(acc + v), fill: WARNA[k] });
      r.append(sv('title', {}, `${bulanPendek(m.bulan)} – ${k}: ${kg(v)}`));
      svg.append(r); acc += v;
    }
    svg.append(sv('text', { x: x + bw / 2, y: H - 10, 'text-anchor': 'middle' }, bulanPendek(m.bulan) + (penuh(m) ? '' : '*')));
  });
  el.replaceChildren(svg, legenda(KELAS.map((k) => [k, k])),
    berjalan && h('p', { class: 'muted' }, `* Bulan berjalan: data baru sampai tanggal ${berjalan.hari}.`));
}
function grafikDonat(el, m) {
  const cx = 110, cy = 110, R = 95, r = 58;
  const total = KELAS.reduce((a, k) => a + (m.berat[k] || 0), 0);
  const svg = sv('svg', { viewBox: '0 0 220 220', role: 'img', 'aria-label': 'Grafik donat komposisi sampah bulan terbaru', style: 'max-width:260px;margin:0 auto' });
  if (total <= 0) { el.replaceChildren(h('p', { class: 'muted' }, 'Belum ada data bulan ini.')); return; }
  let sudut = -Math.PI / 2;
  const titik = (rad, a) => [cx + rad * Math.cos(a), cy + rad * Math.sin(a)];
  const aktif = KELAS.filter((k) => (m.berat[k] || 0) > 0);
  for (const k of aktif) {
    const frac = m.berat[k] / total;
    const judul = sv('title', {}, `${k}: ${kg(m.berat[k])} (${pct(frac)})`);
    if (frac > 0.9999) {
      const c = sv('circle', { cx, cy, r: (R + r) / 2, fill: 'none', stroke: WARNA[k], 'stroke-width': R - r }); c.append(judul); svg.append(c);
    } else {
      const a2 = sudut + frac * 2 * Math.PI, besar = frac > 0.5 ? 1 : 0;
      const [x1, y1] = titik(R, sudut), [x2, y2] = titik(R, a2), [x3, y3] = titik(r, a2), [x4, y4] = titik(r, sudut);
      const p = sv('path', { fill: WARNA[k],
        d: `M${x1},${y1} A${R},${R} 0 ${besar} 1 ${x2},${y2} L${x3},${y3} A${r},${r} 0 ${besar} 0 ${x4},${y4} Z` });
      p.append(judul); svg.append(p); sudut = a2;
    }
  }
  svg.append(sv('text', { x: cx, y: cy - 2, 'text-anchor': 'middle', style: 'font-size:20px;font-weight:700;fill:currentColor' }, kg(total)),
    sv('text', { x: cx, y: cy + 16, 'text-anchor': 'middle' }, 'total'));
  el.replaceChildren(svg, legenda(KELAS.filter((k) => (m.berat[k] || 0) > 0)
    .map((k) => [k, `${k} ${kg(m.berat[k])} (${pct(m.berat[k] / total)})`])));
}

/* ---------------------------------------------------------------- dashboard */
async function muatDashboard() {
  let st;
  try { st = await api('/statistik'); }
  catch (err) { $('dash-kosong').textContent = err.message; $('dash-kosong').hidden = false; $('dash-isi').hidden = true; return; }
  const kosong = !st.per_bulan.length;
  $('dash-kosong').hidden = !kosong; $('dash-isi').hidden = kosong;
  if (kosong) return;

  const cur = st.per_bulan[st.per_bulan.length - 1];
  const prev = st.per_bulan.length > 1 ? st.per_bulan[st.per_bulan.length - 2] : null;
  // bandingkan laju per hari: bulan berjalan belum lengkap
  const laju = (m) => m.total_berat / (m.hari || 30);
  const delta = prev && prev.total_berat > 0 ? (laju(cur) - laju(prev)) / laju(prev) : null;
  const q = st.kualitas_model;
  const kartu = (label, nilai, sub) => h('div', { class: 'card' }, h('div', { class: 'k-label' }, label), h('div', { class: 'k-val' }, nilai), sub && h('div', { class: 'muted' }, sub));
  $('kartu').replaceChildren(
    kartu(`Berat ${cur.label}`, kg(cur.total_berat), delta === null ? '' : `${delta >= 0 ? '▲' : '▼'} ${pct(Math.abs(delta))} per hari vs bulan lalu · data s.d. tgl ${cur.hari}`),
    kartu('Estimasi nilai', rupiah(cur.total_nilai), cur.label),
    kartu('Jumlah setoran', cur.total_setoran, cur.label),
    kartu('Rata-rata confidence', q.rata_confidence === null ? '–' : pct(q.rata_confidence), `${q.total} prediksi`));

  grafikBatang($('chart-bulan'), st.per_bulan);
  $('judul-donat').textContent = `Komposisi ${cur.label}`;
  grafikDonat($('chart-donat'), cur);

  $('rekomendasi').replaceChildren(...st.rekomendasi.map((r) =>
    h('li', { class: r.tingkat }, h('b', {}, r.tingkat === 'peringatan' ? 'Perhatian' : 'Info'), r.pesan)));
  $('top-warga').replaceChildren(...(st.top_warga.length ? st.top_warga.map((w) =>
    h('li', {}, `${w.nama} – ${kg(w.berat)} · ${rupiah(w.nilai)} (${w.setoran}×)`)) : [h('li', {}, 'Belum ada data.')]));
  const baris = [
    ['Total prediksi', q.total],
    ['Confidence rata-rata', q.rata_confidence === null ? '–' : pct(q.rata_confidence, 1)],
    [`Ragu-ragu (< ${pct(st.ambang_confidence)})`, q.persen_ragu === null ? '–' : pct(q.persen_ragu, 1)],
    ['Sudah diperiksa petugas', q.diperiksa],
    ['Salah dari yang diperiksa', q.persen_koreksi === null ? 'data belum cukup (min. 10)' : pct(q.persen_koreksi, 1)],
  ];
  $('kualitas').replaceChildren(...baris.flatMap(([a, b]) => [h('dt', {}, a), h('dd', {}, b)]));
}

/* ---------------------------------------------------------------- mulai */
document.querySelectorAll('.tab').forEach((b) => b.addEventListener('click', () => { location.hash = b.dataset.tab; }));
window.addEventListener('hashchange', tampilTab);
(async () => { await Promise.all([muatStatus(), muatWarga()]); tampilTab(); })();
