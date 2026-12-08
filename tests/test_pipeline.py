"""Uji algoritma: metode usulan harus mengungguli semua baseline (PRD 21 butir 2)."""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from restorasi.degrade import add_damage
from restorasi.evaluate import BASELINES, PROPOSED, evaluate
from restorasi.io_utils import InputError, load_image
from restorasi.pipeline import limit_size, restore


def _clean():
    skdata = pytest.importorskip("skimage.data")
    import cv2
    return cv2.resize(skdata.astronaut(), (384, 384), interpolation=cv2.INTER_AREA)


@pytest.mark.parametrize("level", ["Ringan", "Sedang", "Kuat"])
def test_proposed_beats_baselines(level):
    clean = _clean()
    rows, _ = evaluate(clean, add_damage(clean, level), level)
    by = {r["Metode"]: r for r in rows}
    best_psnr = max(by[m]["PSNR (dB)"] for m in PROPOSED)
    best_ssim = max(by[m]["SSIM"] for m in PROPOSED)
    for b in BASELINES:
        assert best_psnr > by[b]["PSNR (dB)"], (level, b)
        assert best_ssim > by[b]["SSIM"], (level, b)


def test_restore_shape_and_time():
    img = np.random.default_rng(0).integers(0, 255, (1200, 1600, 3), dtype=np.uint8)
    img, _ = limit_size(img)
    res = restore(img, "Sedang", "Telea")
    assert res.result.shape == img.shape
    assert img.shape[0] * img.shape[1] <= 2_000_000


def test_invalid_inputs_rejected():
    with pytest.raises(InputError):
        load_image("a.gif", b"GIF89a")
    with pytest.raises(InputError):
        load_image("a.png", b"bukan gambar")
    with pytest.raises(InputError):
        load_image("a.png", b"0" * (5 * 1024 * 1024 + 1))
