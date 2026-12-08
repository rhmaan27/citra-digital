"""Evaluasi metode usulan vs baseline (PRD bagian 11 dan 14)."""
from __future__ import annotations

import time

import cv2
import numpy as np

from .metrics import psnr, ssim
from .pipeline import LEVELS, restore

BASELINES = ["Citra rusak (tanpa perbaikan)", "Gaussian filter saja", "Median filter saja"]
PROPOSED = ["Median + Inpainting Telea", "Median + Inpainting Navier-Stokes"]


def evaluate(clean: np.ndarray, damaged: np.ndarray, level: str = "Sedang"):
    """Return (baris_tabel, dict_citra_hasil). Pascaproses kontras dimatikan agar adil."""
    k = LEVELS[level]["median"]
    rows, outs = [], {}

    def run(name, fn):
        t0 = time.perf_counter()
        out = fn()
        dt = time.perf_counter() - t0
        outs[name] = out
        rows.append({"Metode": name, "PSNR (dB)": psnr(clean, out), "SSIM": ssim(clean, out), "Waktu (detik)": dt})

    run(BASELINES[0], lambda: damaged)
    run(BASELINES[1], lambda: cv2.GaussianBlur(damaged, (5, 5), 0))
    run(BASELINES[2], lambda: cv2.medianBlur(damaged, k))
    run(PROPOSED[0], lambda: restore(damaged, level, "Telea", enhance_contrast=False).result)
    run(PROPOSED[1], lambda: restore(damaged, level, "Navier-Stokes", enhance_contrast=False).result)
    return rows, outs
