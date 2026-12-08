"""Metrik objektif: PSNR dan SSIM (FR-11)."""
from __future__ import annotations

import cv2
import numpy as np
from skimage.metrics import peak_signal_noise_ratio, structural_similarity


def _match(ref: np.ndarray, img: np.ndarray) -> np.ndarray:
    if ref.shape[:2] != img.shape[:2]:
        img = cv2.resize(img, (ref.shape[1], ref.shape[0]), interpolation=cv2.INTER_AREA)
    return img


def psnr(ref: np.ndarray, img: np.ndarray) -> float:
    return float(peak_signal_noise_ratio(ref, _match(ref, img), data_range=255))


def ssim(ref: np.ndarray, img: np.ndarray) -> float:
    return float(structural_similarity(ref, _match(ref, img), channel_axis=2, data_range=255))
