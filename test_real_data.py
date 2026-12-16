"""Test EcoBill's units estimate against REAL metered data from an Indian home (iAWE dataset).

iAWE: Indian Dataset for Ambient Water and Energy — one home in Delhi, plug-level meters on each
major appliance, May–Aug 2013. Batra et al., BuildSys 2013. Data CC BY 4.0, DOI 10.5281/zenodo.24361973.
Download electricity.tar.gz from https://iawe.github.io/ and extract it.

For each metered appliance and each day it was used, we measure from the real readings
  - the hours it was on (power above an "on" threshold), and
  - the real units (kWh) it used while on.
EcoBill is then given those hours, as a user would type them, and its estimate
(the app's typical watts x hours / 1000) is compared with the real units.
The fridge cycles on and off all day, so it is compared over whole days (>= 20 h of readings).
Some plug meters only logged while the appliance was in use, so per-day on-time is the fair
basis for every appliance.

Usage:  python test_real_data.py /path/to/electricity     (folder with 1.csv ... 12.csv, labels.dat)
Writes results/real_data_test.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from appliances import APPLIANCES, DAYS, breakdown, default_table

MAX_GAP_S = 60  # readings more than 60 s apart are treated as missing data, not as energy

# iAWE channel -> (EcoBill appliance, "on" threshold in watts)
CHANNELS = {
    3: ("Refrigerator", None),            # app models the fridge as an average over 24 h
    4: ("Air conditioner (1.5 ton)", 100),
    5: ("Air conditioner (1.5 ton)", 100),
    6: ("Washing machine", 20),
    7: ("Laptop / computer", 10),
    8: ("Electric iron", 50),
    10: ("Television", 20),
    12: ("Water pump / motor", 100),
}
WATTS = {name: w for name, w, _, _ in APPLIANCES}


def read(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, usecols=["timestamp", "W"], dtype=str)
    df["timestamp"] = pd.to_numeric(df["timestamp"], errors="coerce")
    df["W"] = pd.to_numeric(df["W"], errors="coerce")  # "\\N" = missing
    df = df.dropna().drop_duplicates("timestamp").sort_values("timestamp")
    t, w = df["timestamp"].to_numpy(float), df["W"].to_numpy(float).clip(min=0)
    dt = np.diff(t)
    ok = dt <= MAX_GAP_S
    day = pd.to_datetime(t[:-1][ok], unit="s", utc=True).tz_convert("Asia/Kolkata").date
    return pd.DataFrame({"day": day, "dt": dt[ok], "w": w[:-1][ok]})


def daily(path: Path, appliance: str, threshold: float | None) -> pd.DataFrame:
    d = read(path)
    d["wh"] = d["w"] * d["dt"] / 3600
    if threshold is None:  # fridge: whole days only
        g = d.groupby("day").agg(hours=("dt", lambda x: x.sum() / 3600), real_kwh=("wh", lambda x: x.sum() / 1000))
        g = g[g["hours"] >= 20]
    else:
        on = d[d["w"] > threshold]
        g = on.groupby("day").agg(hours=("dt", lambda x: x.sum() / 3600), real_kwh=("wh", lambda x: x.sum() / 1000))
        g = g[g["hours"] >= 0.1]
    g["app_kwh"] = [app_estimate(appliance, h) / DAYS for h in g["hours"]]
    g["appliance"] = appliance
    return g.reset_index()


def app_estimate(appliance: str, hours: float) -> float:
    """EcoBill's monthly units for one appliance used `hours` a day (through the app's own breakdown())."""
    t = default_table()
    t["How many"] = 0
    t["Hours per day"] = 0.0
    t.loc[t["Appliance"] == appliance, ["How many", "Hours per day"]] = [1, hours]
    t["Hours per day"] = t["Hours per day"].astype(float)
    df = t.copy()
    df["Units per month"] = df["Watts"] * df["How many"] * df["Hours per day"] * DAYS / 1000  # unrounded, same formula
    assert abs(df["Units per month"].sum() - breakdown(t)["Units per month"].sum()) <= 0.05 + 1e-9
    return float(df["Units per month"].sum())


def main(folder: Path):
    days = pd.concat([daily(folder / f"{ch}.csv", app, thr) for ch, (app, thr) in CHANNELS.items()])
    days["err"] = (days["app_kwh"] - days["real_kwh"]) / days["real_kwh"] * 100
    days = days[days["real_kwh"] > 0.005]
    rows = []
    for app, g in days.groupby("appliance", sort=False):
        real, est, hrs = g["real_kwh"].sum(), g["app_kwh"].sum(), g["hours"].sum()
        rows.append({"appliance": app, "days": len(g), "hours": round(hrs, 1),
                     "app_watts": WATTS[app], "real_watts": round(real * 1000 / hrs, 1),
                     "real_kwh": round(real, 1), "app_kwh": round(est, 1),
                     "error_pct": round((est - real) / real * 100, 1),
                     "median_day_abs_err": round(days.loc[days.appliance == app, "err"].abs().median(), 1)})
    for r in rows:
        print(f"{r['appliance']:28s} {r['days']:3d} days {r['hours']:7.1f} h  watts app {r['app_watts']:>5} real {r['real_watts']:7.1f}  "
              f"kWh real {r['real_kwh']:7.1f} app {r['app_kwh']:7.1f}  err {r['error_pct']:+6.1f}%")
    ae = days["err"].abs()
    real_tot, app_tot = days["real_kwh"].sum(), days["app_kwh"].sum()
    summary = {
        "appliance_days": int(len(days)), "appliances": len(rows),
        "readings_hours": round(days["hours"].sum(), 0),
        "within_10": round((ae <= 10).mean() * 100, 1), "within_25": round((ae <= 25).mean() * 100, 1),
        "within_50": round((ae <= 50).mean() * 100, 1),
        "median_abs_err_pct": round(ae.median(), 1),
        "mean_appliance_abs_err_pct": round(float(np.mean([abs(r["error_pct"]) for r in rows])), 1),
        "real_total_kwh": round(real_tot, 1), "app_total_kwh": round(app_tot, 1),
        "total_accuracy_pct": round(100 - abs(app_tot - real_tot) / real_tot * 100, 1),
    }
    print(f"\n{summary['appliance_days']} appliance-days, {summary['readings_hours']:.0f} hours of real use")
    print(f"Days within 10% / 25% / 50% of real: {summary['within_10']}% / {summary['within_25']}% / {summary['within_50']}%")
    print(f"Median daily error: {summary['median_abs_err_pct']}%;  mean error per appliance: {summary['mean_appliance_abs_err_pct']}%")
    print(f"Total energy: real {real_tot:.0f} kWh vs app {app_tot:.0f} kWh -> {summary['total_accuracy_pct']}% accurate")
    out = Path(__file__).parent / "results" / "real_data_test.json"
    out.parent.mkdir(exist_ok=True)
    json.dump({"source": "iAWE (Batra et al., BuildSys 2013), DOI 10.5281/zenodo.24361973",
               "rows": rows, "summary": summary}, open(out, "w"), indent=1, default=str)
    print(f"Saved {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
