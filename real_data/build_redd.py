"""REDD: 6 real homes in Massachusetts, USA (Kolter & Johnson, MIT, 2011).

Each home has a whole-home meter (two mains legs, 1 reading a second) and meters on single circuits
(1 reading every 3 seconds). The raw low-frequency files are downloaded from a GitHub mirror, pinned to
one commit, into real_data/raw/redd/ (not committed).

Only circuits that match an EcoBill appliance are used: the refrigerator and the microwave. US
washer-dryers (with an electric dryer) and central AC are different machines from the washing machine
and 1.5-ton split AC that EcoBill models, so they are left out rather than counted as EcoBill errors.
"""
from __future__ import annotations

import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from common import appliance_row, measure

HERE = Path(__file__).parent
RAW = HERE / "raw" / "redd"
DATASET = "REDD (USA)"
SOURCE_COMMIT = "61a704e1aad10a46d506505dcb22259c9f77fbec"
BASE_URL = (f"https://raw.githubusercontent.com/wychz/nilm_project_redd/{SOURCE_COMMIT}"
            "/data_process/redd/raw_dataset/low_freq/")
SOURCE = (f"REDD, Massachusetts USA (Kolter & Johnson 2011), raw low_freq files via "
          f"github.com/wychz/nilm_project_redd@{SOURCE_COMMIT[:7]}")
HOUSES = range(1, 7)
MATCH = {"refrigerator": "Refrigerator", "microwave": "Microwave / induction"}


def _labels(house: int) -> dict[int, str]:
    path = RAW / f"house_{house}" / "labels.dat"
    return {int(c): name for c, name in (line.split() for line in path.read_text().splitlines() if line.strip())}


def _fetch(rel: str) -> None:
    path = RAW / rel
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(BASE_URL + rel, path)


def download() -> None:
    for h in HOUSES:
        _fetch(f"house_{h}/labels.dat")
    needed = [f"house_{h}/channel_{c}.dat" for h in HOUSES
              for c, name in _labels(h).items() if name == "mains" or name in MATCH]
    print(f"REDD: downloading {sum(not (RAW / r).exists() for r in needed)} of {len(needed)} files ...")
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(_fetch, needed))


def _read(house: int, channel: int) -> pd.DataFrame:
    return pd.read_csv(RAW / f"house_{house}" / f"channel_{channel}.dat", sep=" ", header=None, names=["ts", "w"])


def build() -> tuple[pd.DataFrame, pd.DataFrame]:
    homes, rows = [], []
    for h in HOUSES:
        labels = _labels(h)
        home_id = f"REDD-house-{h}"
        legs = [measure(pd.Series(d["ts"]), pd.Series(d["w"])) for d in
                (_read(h, c) for c, n in labels.items() if n == "mains")]
        covered = min(m["covered_s"] for m in legs)
        units = sum(m["kwh"] / (m["covered_s"] / 86400) * 30 for m in legs)
        home = {
            "home_id": home_id, "dataset": DATASET, "source": SOURCE, "city": "Massachusetts, USA",
            "people": None, "metered_units_per_month": round(units, 1), "bill_inr": None,
            "days_observed": round(covered / 86400, 2),
            "notes": "Whole-home mains (two legs). Only the fridge and microwave circuits match EcoBill's "
                     "appliance list; lighting, heating, washer-dryer, AC, stove and outlets are not included.",
        }
        for c, name in labels.items():
            if name not in MATCH:
                continue
            d = _read(h, c)
            row = appliance_row(measure(d["ts"], d["w"], MATCH[name]), MATCH[name])
            if row is None:
                print(f"Skipping {home_id} {name}: too little use recorded")
                continue
            rows.append({"home_id": home_id, "dataset": DATASET, "appliance": MATCH[name],
                         "label": f"{name.capitalize()} (REDD house {h})", "count": 1,
                         **{k: row[k] for k in ("measured_watts", "hours_per_day", "metered_units_per_month")}})
        if any(r["home_id"] == home_id for r in rows):
            homes.append(home)
        else:
            print(f"Leaving out {home_id}: no circuit matches an EcoBill appliance")
    return pd.DataFrame(homes), pd.DataFrame(rows)
