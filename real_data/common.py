"""Shared rules for turning meter readings into EcoBill's terms."""
from __future__ import annotations

import pandas as pd

# EcoBill describes these by their 24-hour average draw, used 24 hours a day (a fridge's compressor
# switches on and off), so they are measured the same way: average power over the whole recording.
ALWAYS_ON = {"Refrigerator", "Wi-Fi router"}
ON_WATTS = 10          # above this an appliance counts as switched on
# A microwave circuit also carries its clock and small kitchen loads; only cooking counts as use.
ON_WATTS_FOR = {"Microwave / induction": 300}
MAX_GAP = 60           # seconds; a longer gap between readings counts as missing data, not use
MIN_ON_SECONDS = 600   # appliances seen running for less than 10 minutes are left out


def measure(ts: pd.Series, watts: pd.Series, appliance: str | None = None) -> dict:
    """Energy and running time from (timestamp in seconds, watts) readings.
    Each reading holds until the next one; gaps over MAX_GAP are skipped."""
    df = pd.DataFrame({"ts": ts.to_numpy(), "w": watts.to_numpy()}).dropna()
    df = df.drop_duplicates("ts").sort_values("ts")
    dt = df["ts"].diff().shift(-1)
    ok = dt <= MAX_GAP
    on = ok & (df["w"] > ON_WATTS_FOR.get(appliance, ON_WATTS))
    return {
        "covered_s": float(dt[ok].sum()),
        "kwh": float((df["w"] * dt)[ok].sum() / 3.6e6),
        "on_s": float(dt[on].sum()),
        "on_kwh": float((df["w"] * dt)[on].sum() / 3.6e6),
    }


def appliance_row(m: dict, appliance: str) -> dict | None:
    """measured_watts, hours_per_day and metered units per 30 days, in EcoBill's terms."""
    if m["on_s"] < MIN_ON_SECONDS or m["covered_s"] <= 0:
        return None
    days = m["covered_s"] / 86400
    if appliance in ALWAYS_ON:
        watts, hours, kwh = m["kwh"] * 3.6e6 / m["covered_s"], 24.0, m["kwh"]
    else:  # only energy while running counts: a circuit can also carry standby and other small loads
        watts, hours, kwh = m["on_kwh"] * 3.6e6 / m["on_s"], m["on_s"] / 3600 / days, m["on_kwh"]
    return {
        "measured_watts": round(watts, 1),
        "hours_per_day": round(hours, 2),
        "metered_units_per_month": round(kwh / days * 30, 1),
        "days_observed": round(days, 2),
    }
