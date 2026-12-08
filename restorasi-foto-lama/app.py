"""Restorasi Foto Lama - aplikasi web (Streamlit).

Median filter + inpainting (Telea / Navier-Stokes) sesuai PRD.
Foto hanya disimpan di memori sesi, tidak ditulis ke disk.
"""
from __future__ import annotations

import base64
import io
import zipfile

import cv2
import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from PIL import Image

from restorasi import survey
from restorasi.degrade import add_damage
from restorasi.evaluate import BASELINES, PROPOSED, evaluate
from restorasi.io_utils import InputError, load_image, to_bytes
from restorasi.metrics import psnr, ssim
from restorasi.pipeline import LEVELS, METHODS, limit_size, restore

try:
    from streamlit_drawable_canvas import st_canvas
    CANVAS_OK = True
except Exception:  # pustaka kuas tidak tersedia -> fitur kuas dimatikan
    CANVAS_OK = False

st.set_page_config(page_title="Restorasi Foto Lama", page_icon="🖼️", layout="centered")

LEVEL_HELP = {
    "Ringan": "Noise dan goresan sangat tipis.",
    "Sedang": "Noise, goresan tipis, bercak kecil (disarankan).",
    "Kuat": "Kerusakan lebih banyak; detail halus bisa sedikit berkurang.",
}
ss = st.session_state
for k, v in {"orig": None, "src_id": None, "resized": False, "res": None, "survey_done": False}.items():
    ss.setdefault(k, v)


# ---------- util tampilan ----------
def data_uri(img: np.ndarray, max_w: int = 1000) -> str:
    h, w = img.shape[:2]
    if w > max_w:
        img = cv2.resize(img, (max_w, int(h * max_w / w)), interpolation=cv2.INTER_AREA)
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, "JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


SLIDER_HTML = """
<style>
 body{margin:0}
 #c{position:relative;width:100%;max-width:__CW__px;margin:0 auto;overflow:hidden;touch-action:pan-y;
    cursor:ew-resize;border-radius:8px;user-select:none;-webkit-user-select:none}
 #c img{display:block;width:100%;pointer-events:none;-webkit-user-drag:none}
 #b{position:absolute;top:0;left:0;height:100%;clip-path:inset(0 50% 0 0)}
 #h{position:absolute;top:0;bottom:0;left:50%;width:3px;margin-left:-1px;background:#fff;box-shadow:0 0 4px rgba(0,0,0,.6)}
 #k{position:absolute;top:50%;left:50%;width:34px;height:34px;margin:-17px 0 0 -17px;border-radius:50%;
    background:#fff;box-shadow:0 0 6px rgba(0,0,0,.5);font:16px sans-serif;line-height:34px;text-align:center;color:#333}
 .t{position:absolute;top:8px;padding:2px 8px;background:rgba(0,0,0,.55);color:#fff;font:12px sans-serif;border-radius:4px}
</style>
<div id="c">
 <img src="__AFTER__"><img id="b" src="__BEFORE__">
 <div id="h"><div id="k">&#8596;</div></div>
 <span class="t" style="left:8px">Sebelum</span><span class="t" style="right:8px">Sesudah</span>
</div>
<script>
const c=document.getElementById('c'),b=document.getElementById('b'),h=document.getElementById('h');
function set(x){const r=c.getBoundingClientRect();const p=Math.min(1,Math.max(0,(x-r.left)/r.width))*100;
 b.style.clipPath='inset(0 '+(100-p)+'% 0 0)';h.style.left=p+'%';}
let d=false;
c.addEventListener('pointerdown',e=>{d=true;c.setPointerCapture(e.pointerId);set(e.clientX)});
c.addEventListener('pointermove',e=>{if(d)set(e.clientX)});
c.addEventListener('pointerup',()=>{d=false});
</script>
"""


def comparison_slider(before: np.ndarray, after: np.ndarray) -> None:
    """FR-09: slider sebelum/sesudah."""
    h, w = before.shape[:2]
    ratio = h / w
    cw = int(min(700, 720 / ratio))
    html = (SLIDER_HTML.replace("__CW__", str(cw))
            .replace("__BEFORE__", data_uri(before)).replace("__AFTER__", data_uri(after)))
    components.html(html, height=int(cw * ratio) + 12)


def read_upload(f):
    """Baca + validasi satu file; tampilkan galat jelas bila gagal. Return (citra | None)."""
    try:
        img = load_image(f.name, f.getvalue())
    except InputError as e:
        st.error(str(e))
        return None
    img, _ = limit_size(img)
    return img


def level_method_widgets(prefix: str, with_options: bool = True):
    level = st.radio("Tingkat perbaikan", list(LEVELS), index=1, horizontal=True, key=f"{prefix}_lvl",
                     help="Memengaruhi ukuran median filter, sensitivitas deteksi, dan radius inpainting.")
    st.caption(LEVEL_HELP[level])
    method = st.radio("Algoritma inpainting", list(METHODS), horizontal=True, key=f"{prefix}_mth")
    return level, method


# ---------- header ----------
st.title("🖼️ Restorasi Foto Lama")
st.write("Perbaiki foto lama yang berbintik, bergores, atau bernoda: **unggah → atur → restorasi → unduh**. "
         "Foto Anda diproses di memori dan tidak disimpan.")

tab_main, tab_batch, tab_test, tab_about = st.tabs(["Restorasi", "Batch", "Mode uji", "Tentang"])

# =====================================================================
# TAB 1: RESTORASI (4 langkah)
# =====================================================================
with tab_main:
    st.subheader("1. Unggah foto")
    up = st.file_uploader("Foto lama (JPG/PNG, maks 5 MB)", type=["jpg", "jpeg", "png"], key="uploader")
    if up is not None:
        sid = (up.name, up.size)
        if ss.src_id != sid:
            raw = None
            try:
                raw = load_image(up.name, up.getvalue())
            except InputError as e:
                st.error(str(e))
            if raw is not None:
                ss.orig, ss.resized = limit_size(raw)
                ss.src_id, ss.res, ss.survey_done = sid, None, False
    else:
        ss.orig, ss.src_id, ss.res = None, None, None

    orig = ss.orig
    if orig is None:
        st.info("Belum ada foto. Unggah JPG atau PNG untuk mulai.")
    else:
        h, w = orig.shape[:2]
        st.image(orig, caption=f"Pratinjau ({w}×{h} px)")
        if ss.resized:
            st.caption("Foto diperkecil otomatis hingga ±2 MP agar proses cepat.")

        st.subheader("2. Atur perbaikan")
        level, method = level_method_widgets("main")
        use_auto = st.checkbox("Deteksi otomatis area rusak", value=True)
        enhance = st.checkbox("Perbaiki kontras ringan", value=True)

        manual_mask = None
        with st.expander("Tandai area rusak dengan kuas (opsional)"):
            if not CANVAS_OK:
                st.warning("Fitur kuas tidak tersedia di lingkungan ini. Deteksi otomatis tetap berjalan.")
            else:
                brush = st.slider("Ukuran kuas", 2, 40, 8)
                dw = min(w, 680)
                dh = int(h * dw / w)
                try:
                    cv = st_canvas(
                        fill_color="rgba(255,0,0,0.0)", stroke_width=brush, stroke_color="#ff0000",
                        background_image=Image.fromarray(orig).resize((dw, dh)),
                        update_streamlit=True, height=dh, width=dw, drawing_mode="freedraw",
                        key=f"canvas_{ss.src_id}_{brush}",
                    )
                    if cv.image_data is not None:
                        px = cv.image_data
                        m = ((px[:, :, 3] > 0) & (px[:, :, 0] > 200) & (px[:, :, 1] < 90) & (px[:, :, 2] < 90))
                        if m.any():
                            manual_mask = cv2.resize(m.astype(np.uint8) * 255, (w, h), interpolation=cv2.INTER_NEAREST)
                            st.caption("Coretan merah akan ikut diperbaiki.")
                except Exception:
                    st.warning("Kuas gagal dimuat di versi Streamlit ini. Deteksi otomatis tetap berjalan.")

        st.subheader("3. Restorasi")
        if st.button("Restorasi", type="primary", use_container_width=True):
            with st.spinner("Memproses…"):
                ss.res = restore(orig, level, method, manual_mask, use_auto, enhance)
                ss.res_cfg = (level, method)
                ss.survey_done = False

        res = ss.res
        if res is not None:
            st.subheader("4. Hasil dan unduh")
            c1, c2, c3 = st.columns(3)
            c1.metric("Waktu proses", f"{res.seconds:.2f} dtk")
            c2.metric("Area diperbaiki", f"{res.coverage * 100:.1f}%")
            c3.metric("Ukuran", f"{w}×{h}")
            if res.seconds >= 10:
                st.warning("Proses lebih dari 10 detik; coba foto lebih kecil.")
            if res.coverage > 0.10:
                st.warning("Area yang diperbaiki cukup luas, detail bisa tampak halus. "
                           "Coba tingkat lebih rendah atau matikan deteksi otomatis lalu gunakan kuas.")

            comparison_slider(orig, res.result)
            with st.expander("Lihat mask area rusak"):
                st.image(res.mask, caption="Putih = area yang diperbaiki")

            d1, d2 = st.columns(2)
            d1.download_button("⬇️ Unduh PNG", to_bytes(res.result, "PNG"), "foto_restorasi.png", "image/png",
                               use_container_width=True)
            d2.download_button("⬇️ Unduh JPG", to_bytes(res.result, "JPG"), "foto_restorasi.jpg", "image/jpeg",
                               use_container_width=True)

            with st.expander("Mode uji: bandingkan dengan citra referensi (PSNR & SSIM)"):
                ref_f = st.file_uploader("Citra referensi (versi bersih)", type=["jpg", "jpeg", "png"], key="ref")
                if ref_f is not None:
                    ref = read_upload(ref_f)
                    if ref is not None:
                        ref = cv2.resize(ref, (w, h), interpolation=cv2.INTER_AREA)
                        st.dataframe(pd.DataFrame({
                            "Citra": ["Sebelum", "Sesudah"],
                            "PSNR (dB)": [psnr(ref, orig), psnr(ref, res.result)],
                            "SSIM": [ssim(ref, orig), ssim(ref, res.result)],
                        }).round(4), hide_index=True, use_container_width=True)

            st.markdown("**Kuesioner kepuasan (1 = sangat buruk, 5 = sangat baik)**")
            if ss.survey_done:
                st.success("Terima kasih atas penilaian Anda!")
            else:
                with st.form("survey"):
                    a = st.slider("Kejelasan hasil", 1, 5, 4)
                    b = st.slider("Kemudahan penggunaan", 1, 5, 4)
                    c = st.slider("Kemiripan dengan foto aslinya", 1, 5, 4)
                    note = st.text_input("Komentar (opsional)", max_chars=200)
                    if st.form_submit_button("Kirim penilaian"):
                        survey.save({"tingkat": ss.res_cfg[0], "algoritma": ss.res_cfg[1],
                                     "kejelasan": a, "kemudahan": b, "kemiripan": c, "komentar": note})
                        ss.survey_done = True
                        st.rerun()

        st.divider()
        if st.button("🗑️ Hapus foto dari sesi"):
            for k in ("orig", "src_id", "res"):
                ss[k] = None
            st.rerun()

# =====================================================================
# TAB 2: BATCH (FR-13, prioritas rendah)
# =====================================================================
with tab_batch:
    st.write("Proses beberapa foto sekaligus dengan deteksi otomatis. Hasil diunduh sebagai ZIP (PNG).")
    files = st.file_uploader("Foto (maks 20 file, masing-masing ≤ 5 MB)", type=["jpg", "jpeg", "png"],
                             accept_multiple_files=True, key="batch_up")
    b_level, b_method = level_method_widgets("batch")
    if files and st.button("Proses semua", type="primary"):
        buf, ok, bar = io.BytesIO(), 0, st.progress(0.0)
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for i, f in enumerate(files[:20]):
                img = read_upload(f)
                if img is not None:
                    out = restore(img, b_level, b_method).result
                    z.writestr(f"restorasi_{i + 1:02d}_{f.name.rsplit('.', 1)[0]}.png", to_bytes(out, "PNG"))
                    ok += 1
                bar.progress((i + 1) / min(len(files), 20))
        if len(files) > 20:
            st.warning("Hanya 20 file pertama yang diproses.")
        if ok:
            st.success(f"{ok} foto selesai.")
            st.download_button("⬇️ Unduh ZIP", buf.getvalue(), "restorasi_batch.zip", "application/zip")

# =====================================================================
# TAB 3: MODE UJI (PSNR/SSIM vs baseline)
# =====================================================================
with tab_test:
    st.write("Unggah **citra bersih**. Aplikasi menambah kerusakan buatan (noise, goresan, bercak), lalu "
             "membandingkan metode usulan dengan baseline memakai PSNR dan SSIM.")
    tfiles = st.file_uploader("Citra bersih (maks 10 file)", type=["jpg", "jpeg", "png"],
                              accept_multiple_files=True, key="test_up")
    t_level = st.radio("Tingkat kerusakan & perbaikan", list(LEVELS), index=1, horizontal=True, key="t_lvl")
    seed = st.number_input("Seed acak", 0, 9999, 42)
    if tfiles and st.button("Jalankan uji", type="primary"):
        all_rows, first = [], None
        for f in tfiles[:10]:
            clean = read_upload(f)
            if clean is None:
                continue
            clean = limit_size(clean, 1_000_000)[0]
            dmg = add_damage(clean, t_level, int(seed))
            rows, outs = evaluate(clean, dmg, t_level)
            for r in rows:
                all_rows.append({"Citra": f.name, **r})
            if first is None:
                first = (dmg, outs[PROPOSED[0]], f.name)
        if all_rows:
            df = pd.DataFrame(all_rows)
            avg = df.groupby("Metode", sort=False)[["PSNR (dB)", "SSIM", "Waktu (detik)"]].mean()
            st.markdown("**Rata-rata seluruh citra**")
            st.dataframe(avg.round(4).style.highlight_max(subset=["PSNR (dB)", "SSIM"], color="#cfe8c4"),
                         use_container_width=True)
            base_p, base_s = avg.loc[BASELINES, "PSNR (dB)"].max(), avg.loc[BASELINES, "SSIM"].max()
            best_p, best_s = avg.loc[PROPOSED, "PSNR (dB)"].max(), avg.loc[PROPOSED, "SSIM"].max()
            if best_p > base_p and best_s > base_s:
                st.success("Metode gabungan mengungguli semua baseline pada PSNR dan SSIM.")
            else:
                st.warning("Metode gabungan belum mengungguli semua baseline pada kedua metrik untuk data ini.")
            with st.expander("Hasil per citra"):
                st.dataframe(df.round(4), hide_index=True, use_container_width=True)
            st.download_button("⬇️ Unduh CSV", df.round(4).to_csv(index=False).encode(), "hasil_uji.csv", "text/csv")
            if first:
                st.markdown(f"**Contoh: {first[2]}** (rusak → Median + Telea)")
                comparison_slider(first[0], first[1])

    st.divider()
    st.markdown("**Rekap kuesioner kepuasan**")
    sv = survey.load()
    if sv is None or sv.empty:
        st.caption("Belum ada respons.")
    else:
        m = sv[["kejelasan", "kemudahan", "kemiripan"]].mean()
        st.metric("Rata-rata kepuasan (target ≥ 4)", f"{m.mean():.2f} / 5", f"{len(sv)} responden")
        st.dataframe(m.round(2).rename("rata-rata").to_frame(), use_container_width=True)
        st.download_button("⬇️ Unduh respons (CSV)", sv.to_csv(index=False).encode(), "kuesioner.csv", "text/csv")
        st.caption("Catatan: di Streamlit Cloud penyimpanan bersifat sementara; unduh CSV secara berkala.")

# =====================================================================
# TAB 4: TENTANG
# =====================================================================
with tab_about:
    st.markdown("""
**Alur pemrosesan**

`Foto → praproses (≤ 2 MP) → median filter → deteksi area rusak (top-hat/black-hat + threshold + morfologi) → mask (+ kuas manual) → inpainting (Telea / Navier-Stokes) → kontras ringan → hasil`

**Tingkat perbaikan**

| Tingkat | Median | Sensitivitas deteksi | Radius inpainting |
|---|---|---|---|
| Ringan | 3×3 | rendah | 3 |
| Sedang | 3×3 | sedang | 4 |
| Kuat | 5×5 | tinggi | 5 |

**Batasan**
- Cocok untuk kerusakan ringan–sedang (noise, goresan tipis, bercak kecil).
- Area rusak yang luas bisa tampak buram; gunakan kuas dan tingkat yang sesuai.
- Tidak ada kolorisasi, super-resolution, atau restorasi wajah berbasis deep learning.

**Privasi**: foto hanya ada di memori sesi dan hilang saat sesi berakhir atau tombol *Hapus foto* ditekan.
""")
