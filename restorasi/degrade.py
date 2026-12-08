"""Kerusakan buatan untuk citra uji (PRD bagian 12)."""
from __future__ import annotations

import cv2
import numpy as np

DAMAGE = {
    "Ringan": {"sigma": 6,  "sp": 0.004, "scratches": 6,  "spots": 8},
    "Sedang": {"sigma": 10, "sp": 0.010, "scratches": 14, "spots": 20},
    "Kuat":   {"sigma": 15, "sp": 0.020, "scratches": 28, "spots": 40},
}


def add_damage(img: np.ndarray, level: str = "Sedang", seed: int = 42) -> np.ndarray:
    """Tambah noise, goresan, dan bercak pada citra bersih."""
    cfg = DAMAGE[level]
    rng = np.random.default_rng(seed)
    h, w = img.shape[:2]
    out = np.clip(img.astype(np.float32) + rng.normal(0, cfg["sigma"], img.shape), 0, 255).astype(np.uint8)

    # salt & pepper
    r = rng.random((h, w))
    out[r < cfg["sp"] / 2] = 0
    out[(r >= cfg["sp"] / 2) & (r < cfg["sp"])] = 255

    # goresan: garis tipis agak bergelombang, dominan vertikal
    for _ in range(cfg["scratches"]):
        x, y = int(rng.integers(0, w)), int(rng.integers(0, h))
        length = rng.uniform(0.15, 0.6) * min(h, w)
        ang = np.deg2rad(90 + rng.uniform(-35, 35))
        color = (235, 235, 235) if rng.random() < 0.7 else (25, 25, 25)
        thick = int(rng.integers(1, 3))
        pts = [(x, y)]
        for _ in range(4):
            x += int(np.cos(ang) * length / 4 + rng.normal(0, 2))
            y += int(np.sin(ang) * length / 4)
            pts.append((x, y))
        cv2.polylines(out, [np.array(pts, np.int32)], False, color, thick)

    # bercak kecil
    for _ in range(cfg["spots"]):
        c = (int(rng.integers(0, w)), int(rng.integers(0, h)))
        col = (230, 230, 225) if rng.random() < 0.6 else (40, 35, 30)
        cv2.circle(out, c, int(rng.integers(1, 5)), col, -1)
    return out
