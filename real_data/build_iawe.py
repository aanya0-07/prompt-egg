"""Build EcoBill's real-data test set from the iAWE home in Delhi.

iAWE (Indian data for Ambient Water and Electricity sensing) is a real 3-storey home in Delhi
with a whole-home smart meter and plug meters (jPlugs) on single appliances, sampled once a second.
Source: Batra, Gulati, Singh, Srivastava, "It's different: Insights into home energy consumption
in India" (BuildSys 2013), data at https://github.com/nipunbatra/Home_Deployment

The raw files (about 58 MB) are downloaded to real_data/raw/ and are not committed. This script
turns them into two small tables that the tests read:

  real_data/homes.csv       one row per home: metered units per month (the "real bill")
  real_data/appliances.csv  one row per metered appliance: measured watts, hours per day, units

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


def download() -> None:
    RAW.mkdir(exist_ok=True)
    for name in ("jplug.csv", "smart_meter.csv"):
        path = RAW / name
        if not path.exists():
            print(f"Downloading {name} ...")
            urllib.request.urlretrieve(BASE_URL + name, path)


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
    return home, pd.DataFrame(rows)


if __name__ == "__main__":
    download()
    home, appliances = build()
    home.to_csv(HERE / "homes.csv", index=False)
    appliances.to_csv(HERE / "appliances.csv", index=False)
    print(home.drop(columns=["notes"]).to_string(index=False))
    print(appliances.to_string(index=False))
