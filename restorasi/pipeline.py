"""Alur pemrosesan citra (PRD bagian 10).

Foto masukan -> praproses -> median filter -> deteksi area rusak (mask)
-> (opsional) mask manual -> inpainting (Telea / Navier-Stokes)
-> pascaproses (kontras ringan) -> hasil.

Semua citra berformat RGB uint8 (H x W x 3).
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import cv2
import numpy as np

MAX_PIXELS = 2_000_000      # ~2 MP, batas target waktu < 10 detik
MAX_COVERAGE = 0.12         # mask > 12% luas citra dianggap terlalu agresif

# Parameter per tingkat perbaikan (FR-03)
LEVELS = {
    "Ringan": {"median": 3, "kernel": 7,  "thresh": 120, "dilate": 1, "radius": 3, "min_area": 12},
    "Sedang": {"median": 3, "kernel": 9,  "thresh": 110, "dilate": 2, "radius": 4, "min_area": 12},
    "Kuat":   {"median": 5, "kernel": 11, "thresh": 100, "dilate": 2, "radius": 5, "min_area": 12},
}

# Algoritma inpainting (FR-08)
METHODS = {
    "Telea": cv2.INPAINT_TELEA,
    "Navier-Stokes": cv2.INPAINT_NS,
}


@dataclass
class RestoreResult:
    median: np.ndarray
    mask: np.ndarray
    result: np.ndarray
    coverage: float
    seconds: float


def limit_size(img: np.ndarray, max_pixels: int = MAX_PIXELS):
    """Praproses: perkecil otomatis bila melebihi ~2 MP. Return (citra, apakah_diubah)."""
    h, w = img.shape[:2]
    if h * w <= max_pixels:
        return img, False
    s = (max_pixels / (h * w)) ** 0.5
    new = cv2.resize(img, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA)
    return new, True


def apply_median(img: np.ndarray, ksize: int) -> np.ndarray:
    """FR-04: median filter untuk mengurangi noise."""
    return cv2.medianBlur(img, ksize)


def detect_damage(img: np.ndarray, level: str):
    """FR-05: deteksi otomatis area rusak (thresholding + morfologi).

    Top-hat menangkap goresan/bercak terang, black-hat menangkap yang gelap.
    Return (mask 0/255, cakupan 0..1).
    """
    p = LEVELS[level]
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    se = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (p["kernel"], p["kernel"]))
    resp = np.maximum(
        cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, se),
        cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, se),
    )
    t = p["thresh"]
    while True:
        m = (resp > t).astype(np.uint8)
        _, labels, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
        keep = stats[:, cv2.CC_STAT_AREA] >= p["min_area"]
        keep[0] = False                      # label 0 = latar
        m = keep[labels].astype(np.uint8) * 255
        if p["dilate"] > 0:
            d = 2 * p["dilate"] + 1
            m = cv2.dilate(m, np.ones((d, d), np.uint8))
        coverage = float(m.mean() / 255.0)
        if coverage <= MAX_COVERAGE or t >= 250:
            break
        t += 10                              # terlalu banyak area terdeteksi -> perketat
    return m, coverage


def inpaint(img: np.ndarray, mask: np.ndarray, method: str, radius: int) -> np.ndarray:
    """FR-07: inpainting pada area mask."""
    if not mask.any():
        return img.copy()
    return cv2.inpaint(img, mask, radius, METHODS[method])


def postprocess(img: np.ndarray, clip: float = 1.5) -> np.ndarray:
    """Penyesuaian kontras ringan (CLAHE pada kanal L)."""
    lab = cv2.cvtColor(img, cv2.COLOR_RGB2LAB)
    l, a, b = cv2.split(lab)
    l = cv2.createCLAHE(clipLimit=clip, tileGridSize=(8, 8)).apply(l)
    return cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2RGB)


def restore(
    img: np.ndarray,
    level: str = "Sedang",
    method: str = "Telea",
    manual_mask: np.ndarray | None = None,
    use_auto: bool = True,
    enhance_contrast: bool = True,
) -> RestoreResult:
    """Jalankan seluruh alur restorasi."""
    t0 = time.perf_counter()
    p = LEVELS[level]
    med = apply_median(img, p["median"])

    mask = np.zeros(img.shape[:2], np.uint8)
    if use_auto:
        mask, _ = detect_damage(med, level)
    if manual_mask is not None:
        mask = cv2.bitwise_or(mask, manual_mask.astype(np.uint8))

    out = inpaint(med, mask, method, p["radius"])
    if enhance_contrast:
        out = postprocess(out)
    return RestoreResult(
        median=med,
        mask=mask,
        result=out,
        coverage=float(mask.mean() / 255.0),
        seconds=time.perf_counter() - t0,
    )
