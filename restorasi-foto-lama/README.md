# Restorasi Foto Lama

Aplikasi web untuk memperbaiki foto lama yang rusak (noise, goresan, bercak) memakai **median filter + inpainting** (Telea dan Navier-Stokes). Dibuat dengan Python, OpenCV, scikit-image, dan Streamlit sesuai PRD *Restorasi Citra Foto Lama yang Rusak*.

## Fitur
- Unggah JPG/PNG (maks 5 MB) dengan validasi format, ukuran, dan isi file
- Tingkat perbaikan: Ringan, Sedang, Kuat
- Deteksi otomatis area rusak (top-hat/black-hat + threshold + morfologi), plus kuas manual
- Pilihan algoritma inpainting: Telea / Navier-Stokes
- Slider perbandingan sebelum dan sesudah, unduh PNG/JPG
- Mode uji: PSNR dan SSIM terhadap citra referensi, serta perbandingan dengan baseline (rusak, Gaussian saja, median saja)
- Kuesioner kepuasan 1–5 dan rekap hasilnya
- Batch (opsional), keluaran ZIP
- Privasi: foto hanya di memori sesi, tidak ditulis ke disk

## Struktur
```
app.py                  # antarmuka Streamlit
restorasi/
  pipeline.py           # median, deteksi mask, inpainting, pascaproses
  io_utils.py           # validasi dan baca file
  metrics.py            # PSNR, SSIM
  degrade.py            # kerusakan buatan untuk data uji
  evaluate.py           # usulan vs baseline
  survey.py             # kuesioner (CSV)
tests/test_pipeline.py  # uji algoritma dan validasi input
.streamlit/config.toml  # tema
requirements.txt
```

## Menjalankan lokal
```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```
Uji otomatis: `pip install pytest && pytest -q`

## Unggah ke GitHub
```bash
cd restorasi-foto-lama
git init
git add .
git commit -m "Restorasi foto lama: median filter + inpainting"
git branch -M main
git remote add origin https://github.com/USERNAME/NAMA-REPO.git
git push -u origin main
```

## Deploy (Streamlit Community Cloud)
1. Buka https://share.streamlit.io lalu login dengan GitHub.
2. *New app* → pilih repository, branch `main`, file utama `app.py`.
3. Di *Advanced settings* pilih **Python 3.12** (versi pustaka di `requirements.txt` sudah dipin untuk itu), lalu Deploy.

## Catatan
- Versi `streamlit` dan `streamlit-drawable-canvas` dipin karena kuas bergantung pada Streamlit 1.38. Jika kuas gagal dimuat, aplikasi tetap jalan dengan deteksi otomatis.
- Respons kuesioner ditulis ke `responses/kuesioner.csv` (diabaikan git). Di Streamlit Cloud file ini hilang saat app restart, jadi unduh CSV dari tab *Mode uji*.
- Parameter tiap tingkat ada di `LEVELS` dalam `restorasi/pipeline.py`. Nilai ditala pada kerusakan buatan; foto asli dengan goresan kontras rendah mungkin perlu tingkat *Kuat* atau kuas manual.

---

## Versi HTML + Python (Live Server)

Selain Streamlit, tersedia versi **HTML + server Python (Flask)**:

```
frontend/index.html, style.css, app.js   # tampilan (dibuka lewat Live Server)
server.py                                # API Python (memakai paket restorasi/)
requirements-web.txt
.vscode/settings.json                    # pengaturan Live Server (root = frontend)
```

Live Server hanya menyajikan file statis, jadi **server Python harus berjalan bersamaan**.

**Terminal 1 (server Python)**
```bash
python -m venv .venv
.venv\Scripts\activate                    # Mac/Linux: source .venv/bin/activate
python -m pip install -r requirements-web.txt
python server.py                          # http://127.0.0.1:5000
```

**Live Server**: pasang ekstensi *Live Server* (Ritwick Dey) di VS Code, klik kanan `frontend/index.html` → *Open with Live Server* (http://127.0.0.1:5500).

Alternatif tanpa Live Server: buka http://127.0.0.1:5000 (Flask menyajikan frontend yang sama).

Endpoint: `GET /api/health`, `POST /api/restore`, `POST /api/test`, `POST /api/survey`, `GET /api/survey/summary`, `GET /api/survey/csv`.
