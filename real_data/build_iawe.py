"""Build EcoBill's real-data test set from the iAWE home in Delhi.

iAWE (Indian data for Ambient Water and Electricity sensing) is a real 3-storey home in Delhi
with a whole-home smart meter and plug meters (jPlugs) on single appliances, sampled once a second.
Source: Batra, Gulati, Singh, Srivastava, "It's different: Insights into home energy consumption
in India" (BuildSys 2013), data at https://github.com/nipunbatra/Home_Deployment

The raw files (about 58 MB) are downloaded to real_data/raw/ and are not committed. This script
turns them into three small tables that the tests read:

  real_data/homes.csv       one row per home: metered units per month (the "real bill")
  real_data/appliances.csv  one row per metered appliance: measured watts, hours per day, units
  real_data/switch_tests.csv  measured watts from the logged one-at-a-time switch test

Usage:  python real_data/build_iawe.py
"""
from __future__ import annotations

import urllib.request
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
RAW = HERE / "raw"
SOURCE_COMMIT = "c3d9b4f3dc18246b2b2068152dbe695d25f201f2"  # pinned so the numbers never change
BASE_URL = f"https://raw.githubusercontent.com/nipunbatra/Home_Deployment/{SOURCE_COMMIT}/dataset/"
SOURCE = f"iAWE, Delhi (Batra et al. 2013), github.com/nipunbatra/Home_Deployment@{SOURCE_COMMIT[:7]}"
HOME_ID = "iAWE-Delhi"

# Column names from the project's own loader (software/server/dataset_visualization/visualize.py)
JPLUG_COLS = ["ts", "frequency", "voltage", "real", "energy", "cost", "current",
              "reactive", "apparent", "pf", "phase", "jplug_id"]

# jPlug ID -> (appliance in iAWE, matching EcoBill appliance), from configuration/jplug_appliance.md.
# The fridge and kitchen plugs (C4A0 / C49D) were swapped during the deployment. In this sample C4A0
# draws a steady ~80 W for 40 hours (a fridge) and C49D only short 1.2 kW bursts (a kitchen appliance),
# so C4A0 is the refrigerator here.
PLUGS = {
    "001EC00D7A1C": ("AC-1 (big room)", "Air conditioner (1.5 ton)"),
    "001EC00CC49F": ("AC-2 (small room)", "Air conditioner (1.5 ton)"),
    "001EC00CC4A0": ("Refrigerator", "Refrigerator"),
    "001EC00CC4AD": ("Washing machine", "Washing machine"),
    "001EC00D7A18": ("Laptop", "Laptop / computer"),
    "001EC00CC49C": ("Electric iron", "Electric iron"),
}
ON_WATTS = 10           # above this the appliance counts as switched on
MIN_ON_SECONDS = 600    # appliances seen running for less than 10 minutes are left out (too little data)
PEOPLE = 3              # the iAWE home has 3 occupants (dataset/Readme.md)


# Switch tests: on 4 Aug 2013 the residents switched appliances on and off one at a time and logged the
# times (dataset/Readme.md, "Electrical events annotation"). The jump in whole-home power at each switch
# is that appliance's power. Names in the log -> EcoBill appliance (CFLs, bulbs, mixer etc. have no match).
SWITCH_NAMES = {
    "tubelight": "Tube light", "study table tubelight": "Tube light", "ceiling fan": "Ceiling fan",
    "ceiling": "Ceiling fan", "geyser": "Geyser / water heater", "tv": "Television",
    "microwave": "Microwave / induction", "laptop": "Laptop / computer", "electric iron": "Electric iron",
    "washing machine": "Washing machine", "ac": "Air conditioner (1.5 ton)", "refrigerator": "Refrigerator",
}
MAX_ON_OFF_MISMATCH = 0.6   # keep a switch test only if the on-jump and off-jump agree (ratio 0.6 to 1/0.6)


def download() -> None:
    RAW.mkdir(exist_ok=True)
    for name, target in (("jplug.csv", "jplug.csv"), ("smart_meter.csv", "smart_meter.csv"),
                         ("Readme.md", "annotations.md")):
        path = RAW / target
        if not path.exists():
            print(f"Downloading {name} ...")
            urllib.request.urlretrieve(BASE_URL + name, path)


def _step(power: pd.Series, ts: int, up: bool) -> float | None:
    """Size of the biggest power jump (up or down) within a minute or so of a logged switch time."""
    w = power.loc[ts - 45: ts + 75]
    if len(w) < 60:  # the meter has a gap here
        return None
    change = w.rolling(3, center=True).median().diff(3)
    i = change.idxmax() if up else change.idxmin()
    return float(power.loc[i + 3: i + 15].median() - power.loc[i - 20: i - 4].median())


def build_switch_tests(power: pd.Series) -> pd.DataFrame:
    """Measured watts per appliance from the logged on/off switch test."""
    events = []
    for line in (RAW / "annotations.md").read_text().splitlines():
        p = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(p) < 8 or not p[0].isdigit() or p[7] not in ("Turned ON", "Turned OFF"):
            continue  # skips the header, the fan-speed rows and one malformed row
        hh, mm, *ss = [int(x) for x in p[1].replace(" ", "").split(":")]
        ist = pd.Timestamp("2013-08-04").timestamp() + hh * 3600 + mm * 60 + (ss[0] if ss else 0)
        events.append({"ts": int(ist - 19800), "floor": p[2], "room": p[3].strip().title(),
                       "name": p[5].strip(), "id": p[6], "on": p[7] == "Turned ON"})
    rows = []
    for i, e in enumerate(events):
        appliance = SWITCH_NAMES.get(e["name"].lower())
        if not e["on"] or appliance is None:
            continue
        off = next((o for o in events[i + 1:] if not o["on"] and
                    (o["floor"], o["room"], o["name"].lower(), o["id"]) ==
                    (e["floor"], e["room"], e["name"].lower(), e["id"])), None)
        up = _step(power, e["ts"], True)
        down = _step(power, off["ts"], False) if off else None
        ok = (up is not None and down is not None and up > 0 and down < 0
              and MAX_ON_OFF_MISMATCH <= up / -down <= 1 / MAX_ON_OFF_MISMATCH)
        rows.append({
            "home_id": HOME_ID, "appliance": appliance,
            "label": f"{e['name']}, {e['room']}, floor {e['floor']}",
            "on_jump_w": None if up is None else round(up),
            "off_jump_w": None if down is None else round(down),
            "measured_watts": round((up - down) / 2, 1) if ok else None,
            "used": ok,
        })
    return pd.DataFrame(rows)


def build() -> tuple[pd.DataFrame, pd.DataFrame]:
    meter = pd.read_csv(RAW / "smart_meter.csv", usecols=["Timestamp", "W", "FwdWh"])
    meter = meter.drop_duplicates("Timestamp").sort_values("Timestamp")
    t0, t1 = int(meter["Timestamp"].min()), int(meter["Timestamp"].max())
    days = (t1 - t0 + 1) / 86400

    # Whole-home units from the smart meter's energy register, checked against the power readings.
    home_kwh = (meter["FwdWh"].iloc[-1] - meter["FwdWh"].iloc[0]) / 1000
    power_kwh = meter["W"].mean() * (t1 - t0) / 3600 / 1000
    assert abs(home_kwh - power_kwh) / home_kwh < 0.05, (home_kwh, power_kwh)

    plugs = pd.read_csv(RAW / "jplug.csv", header=None, names=JPLUG_COLS, low_memory=False)
    plugs["ts"] = pd.to_numeric(plugs["ts"], errors="coerce")
    plugs = plugs[plugs["jplug_id"].isin(PLUGS) & plugs["ts"].between(t0, t1)]
    plugs = plugs.drop_duplicates(["jplug_id", "ts"])

    rows = []
    for plug_id, (label, appliance) in PLUGS.items():
        on = plugs[(plugs["jplug_id"] == plug_id) & (plugs["real"] > ON_WATTS)]
        if len(on) < MIN_ON_SECONDS:
            print(f"Skipping {label}: only {len(on)} seconds of use recorded")
            continue
        # One reading per second, so each reading is one second of use.
        kwh = on["real"].sum() / 3600 / 1000
        rows.append({
            "home_id": HOME_ID,
            "appliance": appliance,
            "label": label,
            "count": 1,
            "measured_watts": round(on["real"].mean(), 1),
            "hours_per_day": round(len(on) / 3600 / days, 2),
            "metered_units_per_month": round(kwh / days * 30, 1),
        })

    home = pd.DataFrame([{
        "home_id": HOME_ID,
        "source": SOURCE,
        "city": "Delhi",
        "people": PEOPLE,
        "metered_units_per_month": round(home_kwh / days * 30, 1),
        "bill_inr": None,
        "days_observed": round(days, 2),
        "notes": (f"Smart meter, {pd.to_datetime(t0 + 19800, unit='s'):%d %b %Y %H:%M} to "
                  f"{pd.to_datetime(t1 + 19800, unit='s'):%d %b %Y %H:%M} IST. Only some appliances have "
                  "plug meters; lights, fans, TV, geyser and water pump are not metered."),
    }])
    switches = build_switch_tests(meter.set_index("Timestamp")["W"])
    return home, pd.DataFrame(rows), switches


if __name__ == "__main__":
    download()
    home, appliances, switches = build()
    home.to_csv(HERE / "homes.csv", index=False)
    appliances.to_csv(HERE / "appliances.csv", index=False)
    switches.to_csv(HERE / "switch_tests.csv", index=False)
    print(home.drop(columns=["notes"]).to_string(index=False))
    print(appliances.to_string(index=False))
    print(switches.to_string(index=False))
