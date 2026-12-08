"""Kuesioner kepuasan (FR-12). Hanya skor yang disimpan, bukan foto."""
from __future__ import annotations

import csv
import os
from datetime import datetime

import pandas as pd

PATH = os.path.join("responses", "kuesioner.csv")
FIELDS = ["waktu", "tingkat", "algoritma", "kejelasan", "kemudahan", "kemiripan", "komentar"]


def save(row: dict) -> None:
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    new = not os.path.exists(PATH)
    with open(PATH, "a", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            wr.writeheader()
        wr.writerow({"waktu": datetime.now().isoformat(timespec="seconds"), **row})


def load() -> pd.DataFrame | None:
    if not os.path.exists(PATH):
        return None
    return pd.read_csv(PATH)
