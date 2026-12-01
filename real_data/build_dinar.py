"""Appliance meters from Dinar, Paris & Busvelle, "Capturing High-Frequency Harmonic Signatures for NILM:
Building a Dataset for Load Disaggregation", Sensors 2025, 25, 4601 (France).

Sensor nodes recorded single appliances in 16 sessions of 5 to 8 hours (May to June). The sessions are
too short to stand for a month of use, so this dataset is used for wattages only. The CSV files are
downloaded from github.com/fariddinar/nilm-dataset, pinned to one commit, into real_data/raw/dinar/.
"""
from __future__ import annotations

import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from common import ALWAYS_ON, measure

HERE = Path(__file__).parent
RAW = HERE / "raw" / "dinar"
DATASET = "Dinar et al. 2025 (France)"
SOURCE_COMMIT = "b013b59a6474164632c90d4f4da31d844d36f2a9"
BASE_URL = f"https://raw.githubusercontent.com/fariddinar/nilm-dataset/{SOURCE_COMMIT}/data/"
SESSIONS = ["05-12 8h", "05-14 8h", "05-15 8h", "05-16 8h", "05-19 8h", "05-20 8h", "05-21 8h", "05-22 8h",
            "05-23 5h", "05-26 5h", "06-02 6h", "06-16 6h", "06-17 6h", "06-18 6h", "06-20 7h", "06-24 8h"]
# File -> (appliance in the dataset, EcoBill appliance). Hair dryer, straightener, screen and lamp have no match.
FILES = {"S1P2": ("Electric water heater", "Geyser / water heater"), "S2P5": ("Fridge", "Refrigerator"),
         "S3P7": ("Iron", "Electric iron"), "S4P10": ("Laptop charger", "Laptop / computer")}
HOME_ID = "Dinar-France"


def _fetch(rel: str) -> None:
    path = RAW / rel
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(BASE_URL + urllib.parse.quote(rel), path)


def download() -> None:
    needed = [f"{s}/{f}.csv" for s in SESSIONS for f in FILES]
    print(f"Dinar: downloading {sum(not (RAW / r).exists() for r in needed)} of {len(needed)} files ...")
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(_fetch, needed))


def build() -> pd.DataFrame:
    rows = []
    for f, (label, appliance) in FILES.items():
        total = {"covered_s": 0.0, "kwh": 0.0, "on_s": 0.0, "on_kwh": 0.0}
        sessions_used = 0
        for s in SESSIONS:
            d = pd.read_csv(RAW / s / f"{f}.csv", usecols=["time", "p_active"])
            m = measure(d["time"], d["p_active"], appliance)
            if m["on_s"] > 0:
                sessions_used += 1
            for k in total:
                total[k] += m[k]
        if total["on_s"] < 600:
            continue
        watts = (total["kwh"] / total["covered_s"] if appliance in ALWAYS_ON
                 else total["on_kwh"] / total["on_s"]) * 3.6e6
        rows.append({"home_id": HOME_ID, "dataset": DATASET, "appliance": appliance,
                     "label": f"{label} (France, {sessions_used} sessions)", "count": 1,
                     "measured_watts": round(watts, 1), "hours_per_day": None, "metered_units_per_month": None})
    return pd.DataFrame(rows)
