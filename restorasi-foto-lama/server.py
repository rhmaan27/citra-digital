"""Server Python (Flask) untuk Restorasi Foto Lama.

Menyediakan API yang dipanggil frontend HTML (frontend/index.html):
  GET  /api/health
  POST /api/restore          foto (+ mask kuas, + referensi) -> hasil restorasi
  POST /api/test             citra bersih -> perbandingan PSNR/SSIM vs baseline
  POST /api/survey           kuesioner kepuasan
  GET  /api/survey/summary   rekap kuesioner
  GET  /api/survey/csv       unduh respons

Jalankan:  python server.py   ->  http://127.0.0.1:5000
Foto hanya diproses di memori; tidak ditulis ke disk.
"""
from __future__ import annotations

import base64
import io

import cv2
import numpy as np
from flask import Flask, Response, jsonify, request
from PIL import Image
from werkzeug.exceptions import HTTPException

from restorasi import survey
from restorasi.degrade import add_damage
from restorasi.evaluate import BASELINES, PROPOSED, evaluate
from restorasi.io_utils import InputError, load_image, to_bytes
from restorasi.metrics import psnr, ssim
from restorasi.pipeline import LEVELS, METHODS, limit_size, restore

app = Flask(__name__, static_folder="frontend", static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = 60 * 1024 * 1024


# ---------- CORS (agar frontend di Live Server :5500 boleh memanggil :5000) ----------
@app.after_request
def add_cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return resp


@app.errorhandler(InputError)
def handle_input_error(e):
    return jsonify(error=str(e)), 400


@app.errorhandler(Exception)
def handle_any(e):
    if isinstance(e, HTTPException):
        msg = "Ukuran unggahan terlalu besar." if e.code == 413 else e.description
        return jsonify(error=msg), e.code
    app.logger.exception("Galat tak terduga")
    return jsonify(error="Terjadi kesalahan pada server saat memproses foto."), 500


# ---------- util ----------
def png_uri(img: np.ndarray) -> str:
    return "data:image/png;base64," + base64.b64encode(to_bytes(img, "PNG")).decode()


def jpeg_uri(img: np.ndarray) -> str:
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, "JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def read_file(field: str) -> np.ndarray:
    f = request.files.get(field)
    if f is None or not f.filename:
        raise InputError("Foto belum dipilih.")
    return load_image(f.filename, f.read())


def read_mask(shape) -> np.ndarray | None:
    f = request.files.get("mask")
    if f is None:
        return None
    try:
        m = np.array(Image.open(f.stream).convert("L"))
    except Exception:
        raise InputError("Mask kuas tidak valid.")
    m = cv2.resize(m, (shape[1], shape[0]), interpolation=cv2.INTER_NEAREST)
    return ((m > 127).astype(np.uint8)) * 255


def choice(name: str, options, default: str) -> str:
    v = request.form.get(name, default)
    if v not in options:
        raise InputError(f"Nilai '{name}' tidak valid.")
    return v


# ---------- rute ----------
@app.get("/")
def index():
    return app.send_static_file("index.html")


@app.get("/api/health")
def health():
    return jsonify(ok=True, levels=list(LEVELS), methods=list(METHODS))


@app.post("/api/restore")
def api_restore():
    img, resized = limit_size(read_file("image"))
    level = choice("level", LEVELS, "Sedang")
    method = choice("method", METHODS, "Telea")
    use_auto = request.form.get("auto", "1") == "1"
    enhance = request.form.get("contrast", "1") == "1"
    res = restore(img, level, method, read_mask(img.shape), use_auto, enhance)
    h, w = img.shape[:2]
    out = {
        "width": w, "height": h, "resized": resized,
        "seconds": round(res.seconds, 3), "coverage": round(res.coverage, 4),
        "before": jpeg_uri(img), "result": png_uri(res.result), "mask": png_uri(res.mask),
    }
    if request.files.get("reference"):
        ref = cv2.resize(read_file("reference"), (w, h), interpolation=cv2.INTER_AREA)
        out["metrics"] = {
            "before": {"psnr": psnr(ref, img), "ssim": ssim(ref, img)},
            "after": {"psnr": psnr(ref, res.result), "ssim": ssim(ref, res.result)},
        }
    return jsonify(out)


@app.post("/api/test")
def api_test():
    files = request.files.getlist("images")[:10]
    if not files:
        raise InputError("Belum ada citra bersih yang dipilih.")
    level = choice("level", LEVELS, "Sedang")
    try:
        seed = int(request.form.get("seed", 42))
    except ValueError:
        raise InputError("Seed harus angka.")
    rows, errors, sample = [], [], None
    for f in files:
        try:
            clean = limit_size(load_image(f.filename or "", f.read()), 1_000_000)[0]
        except InputError as e:
            errors.append(str(e))
            continue
        dmg = add_damage(clean, level, seed)
        r, outs = evaluate(clean, dmg, level)
        rows += [{"image": f.filename, **x} for x in r]
        if sample is None:
            sample = {"name": f.filename, "before": jpeg_uri(dmg), "after": jpeg_uri(outs[PROPOSED[0]])}
    if not rows:
        raise InputError(errors[0] if errors else "Tidak ada citra valid.")
    avg = []
    for m in BASELINES + PROPOSED:
        mine = [r for r in rows if r["Metode"] == m]
        avg.append({
            "metode": m,
            "psnr": float(np.mean([r["PSNR (dB)"] for r in mine])),
            "ssim": float(np.mean([r["SSIM"] for r in mine])),
            "waktu": float(np.mean([r["Waktu (detik)"] for r in mine])),
        })
    base_p = max(a["psnr"] for a in avg if a["metode"] in BASELINES)
    base_s = max(a["ssim"] for a in avg if a["metode"] in BASELINES)
    best_p = max(a["psnr"] for a in avg if a["metode"] in PROPOSED)
    best_s = max(a["ssim"] for a in avg if a["metode"] in PROPOSED)
    return jsonify(avg=avg, rows=rows, errors=errors, sample=sample, count=len(rows) // 5,
                   beats_all=bool(best_p > base_p and best_s > base_s))


@app.post("/api/survey")
def api_survey():
    d = request.get_json(silent=True) or {}
    try:
        scores = {k: int(d[k]) for k in ("kejelasan", "kemudahan", "kemiripan")}
    except (KeyError, TypeError, ValueError):
        raise InputError("Isi semua nilai kuesioner (1 sampai 5).")
    if any(not 1 <= v <= 5 for v in scores.values()):
        raise InputError("Nilai kuesioner harus 1 sampai 5.")
    survey.save({
        "tingkat": str(d.get("level", ""))[:20], "algoritma": str(d.get("method", ""))[:20],
        **scores, "komentar": str(d.get("komentar", ""))[:200].replace("\n", " "),
    })
    return jsonify(ok=True)


@app.get("/api/survey/summary")
def survey_summary():
    df = survey.load()
    if df is None or df.empty:
        return jsonify(count=0)
    m = df[["kejelasan", "kemudahan", "kemiripan"]].mean()
    return jsonify(count=int(len(df)), kejelasan=float(m["kejelasan"]), kemudahan=float(m["kemudahan"]),
                   kemiripan=float(m["kemiripan"]), mean=float(m.mean()))


@app.get("/api/survey/csv")
def survey_csv():
    df = survey.load()
    body = "" if df is None else df.to_csv(index=False)
    return Response(body, mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=kuesioner.csv"})


if __name__ == "__main__":
    print("Server Python aktif di http://127.0.0.1:5000  (Ctrl+C untuk berhenti)")
    app.run(host="127.0.0.1", port=5000, debug=False)
