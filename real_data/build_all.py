"""Download every real dataset and build the tables real_check.py reads.

  homes.csv         one row per real home: metered whole-home units per month (the "real bill")
  appliances.csv    one row per metered appliance: measured watts, hours per day, units per month
  switch_tests.csv  watts from iAWE's logged switch test

Datasets (raw files go to real_data/raw/, which is not committed):
  iAWE   1 home, Delhi, India           whole home + plug meters + switch test
  REDD   6 homes, Massachusetts, USA    whole home + fridge and microwave circuits
  Dinar  appliance meters, France       wattages only

Usage:  python real_data/build_all.py
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

import build_dinar
import build_iawe
import build_redd

HERE = Path(__file__).parent


def main() -> None:
    for mod in (build_iawe, build_redd, build_dinar):
        mod.download()
    iawe_home, iawe_appl, switches = build_iawe.build()
    redd_homes, redd_appl = build_redd.build()
    dinar_appl = build_dinar.build()

    homes = pd.concat([iawe_home, redd_homes], ignore_index=True)
    appliances = pd.concat([iawe_appl, redd_appl, dinar_appl], ignore_index=True)
    homes.to_csv(HERE / "homes.csv", index=False)
    appliances.to_csv(HERE / "appliances.csv", index=False)
    switches.to_csv(HERE / "switch_tests.csv", index=False)

    pd.set_option("display.width", 200)
    print(homes.drop(columns=["source", "notes"]).to_string(index=False), "\n")
    print(appliances.to_string(index=False), "\n")
    print(f"Switch tests: {switches['used'].sum()} of {len(switches)} usable")


if __name__ == "__main__":
    main()
