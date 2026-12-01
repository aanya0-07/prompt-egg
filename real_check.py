"""Test EcoBill against real, metered homes (real_data/homes.csv + real_data/appliances.csv).

For every real home this checks:
  0. Wattage: EcoBill's assumed watts against watts measured by plug meters and switch tests.
  1. Appliance maths: EcoBill's assumed watts and estimated units against what the meters measured.
  2. Bill gap: the metered units against EcoBill's appliance estimate (EcoBill should flag gaps over 25%).
  3. The saving plan (demo mode, and Claude's plans with --ai): 5 tips, tips only for owned appliances,
     no tip saving more than the appliance really uses, free tips first, total saving at most 30%
     of the real bill, and a data warning when the bill gap is over 25%.

Usage:  python real_check.py          (maths + demo plan, no API key needed)
        python real_check.py --ai     (also runs every prompt version through Claude)
Add more real homes (for example volunteer families' bills) as rows in the two CSV files.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from advisor import Plan, demo_plan
from appliances import APPLIANCES, breakdown, default_table, household_text

HERE = Path(__file__).parent
DATA = HERE / "real_data"
RESULTS = HERE / "results"

WATTS_TOLERANCE = 0.25    # an assumed wattage within 25% of the measured one counts as a pass
GAP_FLAG = 0.25           # the same 25% rule the V3-V5 prompts use for bill vs appliance gaps
MAX_SAVING_SHARE = 0.30   # the same realism cap the V4-V5 prompts use
KIND_ORDER = {"Free": 0, "Low cost": 1, "Investment": 2}
ASSUMED_WATTS = {name: watts for name, watts, _, _ in APPLIANCES}


def load() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    switches = DATA / "switch_tests.csv"
    homes, appliances = pd.read_csv(DATA / "homes.csv"), pd.read_csv(DATA / "appliances.csv")
    for df in (homes, appliances):  # rows added by hand (e.g. volunteer bills) may leave these out
        if "dataset" not in df:
            df["dataset"] = "Other"
        df["dataset"] = df["dataset"].fillna("Other")
    return (homes, appliances, pd.read_csv(switches) if switches.exists() else
            pd.DataFrame(columns=["home_id", "dataset", "appliance", "measured_watts", "used"]))


METER_KIND = {"iAWE (India)": "plug meter", "REDD (USA)": "circuit meter"}


# ---------------------------------------------------------------- 0. wattage

def wattage_check(appliances: pd.DataFrame, switches: pd.DataFrame) -> pd.DataFrame:
    """EcoBill's assumed watts against measured watts. Plug meters (hours of real use) are used where an
    appliance has one; otherwise the median of the switch tests."""
    rows = []
    metered = appliances.dropna(subset=["measured_watts"])
    for _, a in metered.iterrows():
        rows.append({"dataset": a["dataset"], "home_id": a["home_id"], "appliance": a["label"],
                     "ecobill_name": a["appliance"], "source": METER_KIND.get(a["dataset"], "appliance meter"),
                     "tests": 1, "measured_watts": a["measured_watts"]})
    ok = switches[switches["used"].astype(bool)]
    for (dataset, home, name), g in ok.groupby(["dataset", "home_id", "appliance"]):
        if ((metered["home_id"] == home) & (metered["appliance"] == name)).any():
            continue
        rows.append({"dataset": dataset, "home_id": home, "appliance": name, "ecobill_name": name,
                     "source": "switch test", "tests": len(g), "measured_watts": round(g["measured_watts"].median(), 1)})
    df = pd.DataFrame(rows)
    df.insert(5, "assumed_watts", df["ecobill_name"].map(ASSUMED_WATTS))
    df["error_pct"] = ((df["assumed_watts"] - df["measured_watts"]) / df["measured_watts"] * 100).round(1)
    df["within_25pct"] = df["error_pct"].abs() <= WATTS_TOLERANCE * 100
    return df.drop(columns="ecobill_name")


# ---------------------------------------------------------------- 1. appliance maths

def appliance_check(appliances: pd.DataFrame) -> pd.DataFrame:
    """EcoBill's assumed watts and units for each metered appliance, against the meter."""
    rows = []
    for _, a in appliances.dropna(subset=["metered_units_per_month"]).iterrows():
        assumed = ASSUMED_WATTS[a["appliance"]]
        est_units = assumed * a["count"] * a["hours_per_day"] * 30 / 1000
        metered = a["metered_units_per_month"]
        rows.append({
            "dataset": a["dataset"],
            "home_id": a["home_id"],
            "appliance": a["label"],
            "assumed_watts": assumed,
            "measured_watts": a["measured_watts"],
            "hours_per_day": a["hours_per_day"],
            "ecobill_units": round(est_units, 1),
            "metered_units": metered,
            "error_pct": round((est_units - metered) / metered * 100, 1),
        })
    df = pd.DataFrame(rows)
    df["within_25pct"] = df["error_pct"].abs() <= WATTS_TOLERANCE * 100
    return df


# ---------------------------------------------------------------- 2. the home as EcoBill sees it

def home_table(appliances: pd.DataFrame) -> pd.DataFrame:
    """EcoBill's appliance table filled in with the home's measured counts and hours per day."""
    t = default_table()
    t["How many"] = 0
    t["Hours per day"] = 0.0
    for name, g in appliances.groupby("appliance"):
        count = g["count"].sum()
        hours = (g["hours_per_day"] * g["count"]).sum() / count  # average hours per unit
        t.loc[t["Appliance"] == name, ["How many", "Hours per day"]] = [count, round(hours, 2)]
    return t


def home_input(home: pd.Series, appliances: pd.DataFrame) -> dict:
    bd = breakdown(home_table(appliances))
    units = float(home["metered_units_per_month"])
    bill = 0 if pd.isna(home["bill_inr"]) else float(home["bill_inr"])
    estimate = float(bd["Units per month"].sum())
    return {
        "units": units, "bill": bill, "bd": bd, "estimate": estimate,
        "gap": (units - estimate) / units,
        "text": household_text(units, bill, 0 if pd.isna(home["people"]) else int(home["people"]),
                               home["city"], bd).replace("People in home: 0", "People in home: not given"),
        "metered": appliances.dropna(subset=["metered_units_per_month"])
                             .groupby("appliance")["metered_units_per_month"].sum().to_dict(),
    }


# ---------------------------------------------------------------- 3. plan checks

# Words a plan might use for each EcoBill appliance.
SYNONYMS = {
    "Ceiling fan": ["fan"], "LED bulb": ["led", "bulb"], "Tube light": ["tube"],
    "Air conditioner (1.5 ton)": ["air condition", "ac"], "Air cooler": ["cooler"],
    "Refrigerator": ["fridge", "refrigerator"], "Television": ["tv", "television"],
    "Geyser / water heater": ["geyser", "water heater"], "Washing machine": ["washing"],
    "Water pump / motor": ["pump", "motor"], "Electric iron": ["iron"],
    "Microwave / induction": ["microwave", "induction"], "Laptop / computer": ["laptop", "computer"],
    "Wi-Fi router": ["router", "wi-fi", "wifi"],
}


def _match(tip_appliance: str, names) -> str | None:
    """Which of the home's appliances a tip is about (plans may word appliance names freely)."""
    words = tip_appliance.lower().replace("(", " ").replace(")", " ").replace("/", " ").split()
    text = " ".join(words)
    for n in names:
        for key in SYNONYMS.get(n, [n.lower()]):
            short = len(key) <= 3  # "ac", "tv", "fan": whole words only (plural allowed)
            if any(w in (key, key + "s") for w in words) if short else key in text:
                return n
    return None


def plan_checks(h: dict, plan: Plan) -> list[dict]:
    owned = list(h["bd"]["Appliance"])
    # Real use per appliance: the meter where there is one, otherwise EcoBill's own estimate.
    real_use = {n: h["metered"].get(n, u) for n, u in zip(h["bd"]["Appliance"], h["bd"]["Units per month"])}
    matched = [_match(t.appliance, owned) for t in plan.tips]
    total = sum(t.units_saved_per_month for t in plan.tips)

    over = [t.title for t, m in zip(plan.tips, matched) if m and t.units_saved_per_month > real_use[m] + 0.05]
    combined = {}
    for t, m in zip(plan.tips, matched):
        if m:
            combined[m] = combined.get(m, 0) + t.units_saved_per_month
    over_combined = [m for m, s in combined.items() if s > real_use[m] + 0.05]
    kinds = [KIND_ORDER[t.kind] for t in plan.tips]
    needs_flag = abs(h["gap"]) > GAP_FLAG

    def row(check, passed, detail):
        return {"check": check, "passed": bool(passed), "detail": detail}

    return [
        row("Exactly 5 tips", len(plan.tips) == 5, f"{len(plan.tips)} tips"),
        row("Tips only for appliances the home has", all(matched),
            "all matched" if all(matched) else "unmatched: " + ", ".join(
                t.appliance for t, m in zip(plan.tips, matched) if not m)),
        row("No tip saves more than the appliance really uses", not over,
            "ok" if not over else "too high: " + ", ".join(over)),
        row("Tips for one appliance together stay within its real use", not over_combined,
            "ok" if not over_combined else "too high: " + ", ".join(over_combined)),
        row("Free tips listed first", kinds == sorted(kinds), "ok" if kinds == sorted(kinds) else "out of order"),
        row("Total saving at most 30% of the real bill", total <= MAX_SAVING_SHARE * h["units"] + 0.05,
            f"{total:.1f} of {h['units']:.0f} units = {total / h['units']:.0%}"),
        row("Warns about the bill vs appliance gap" if needs_flag else "No false data warning",
            bool(plan.check_note.strip()) == needs_flag,
            f"gap {h['gap']:+.0%}; note: {plan.check_note.strip()[:80] or '(none)'}"),
    ]


# ---------------------------------------------------------------- run

def run(client=None, versions: dict[str, str] | None = None) -> dict[str, pd.DataFrame]:
    homes, appliances, switches = load()
    watts = wattage_check(appliances, switches)
    appl = appliance_check(appliances)
    summary, checks = [], []
    for _, home in homes.iterrows():
        h = home_input(home, appliances[appliances["home_id"] == home["home_id"]])
        summary.append({
            "dataset": home["dataset"], "home_id": home["home_id"], "source": home["source"],
            "days_observed": home["days_observed"], "metered_units": h["units"],
            "ecobill_estimate": round(h["estimate"], 1),
            "gap_pct": round(h["gap"] * 100, 1), "should_flag": abs(h["gap"]) > GAP_FLAG,
        })
        plans = {"Demo mode": demo_plan(h["bd"])}
        if client is not None:
            from advisor import get_plan  # imported here so the maths check needs no API setup
            for v, prompt in (versions or {}).items():
                plans[v] = get_plan(client, prompt, h["text"])
        for name, plan in plans.items():
            for c in plan_checks(h, plan):
                checks.append({"dataset": home["dataset"], "home_id": home["home_id"], "plan": name, **c})
    out = {"wattage": watts, "appliances": appl, "homes": pd.DataFrame(summary), "checks": pd.DataFrame(checks)}
    out["accuracy"] = accuracy(out)
    return out


def _share(mask: pd.Series) -> tuple[str, str]:
    return f"{int(mask.sum())} / {len(mask)}", f"{mask.mean():.0%}"


def accuracy(out: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """The headline accuracy figures: all datasets together, then each dataset."""
    w, a, c, h = out["wattage"], out["appliances"], out["checks"], out["homes"]
    rows = []

    def add(measure, scope, count, result):
        rows.append({"measure": measure, "scope": scope, "count": count, "result": result})

    add("Real homes with a whole-home meter", "all", str(len(h)), ", ".join(h["dataset"].unique()))
    add("Appliance wattages within 25% of measured", "all", *_share(w["within_25pct"]))
    add("Wattage, median absolute error", "all", "", f"{w['error_pct'].abs().median():.1f}%")
    for d, g in w.groupby("dataset", sort=False):
        count, share = _share(g["within_25pct"])
        add("Appliance wattages within 25% of measured", d, count,
            f"{share} (median error {g['error_pct'].abs().median():.1f}%)")
    add("Monthly units per appliance within 25% of meter", "all", *_share(a["within_25pct"]))
    for d, g in a.groupby("dataset", sort=False):
        add("Monthly units per appliance within 25% of meter", d, *_share(g["within_25pct"]))
    est, met = a["ecobill_units"].sum(), a["metered_units"].sum()
    err = (est - met) / met * 100
    add("Monthly units, all metered appliances together", "all", f"{est:.1f} vs {met:.1f}",
        f"{err:+.1f}% ({100 - abs(err):.1f}% accurate)")
    per_home = a.groupby("home_id").apply(
        lambda g: abs(g["ecobill_units"].sum() - g["metered_units"].sum()) / g["metered_units"].sum() * 100,
        include_groups=False)
    add("Monthly units per home (metered appliances), mean accuracy", "all", f"{len(per_home)} homes",
        f"{100 - per_home.mean():.1f}% (range {100 - per_home.max():.1f}% to {100 - per_home.min():.1f}%)")
    for plan, g in c.groupby("plan", sort=False):
        add(f"Plan checks passed: {plan}", "all", *_share(g["passed"]))
        rules = g[~g["check"].str.contains("warning|gap", case=False)]
        add(f"Plan checks passed, not counting the bill-gap warning: {plan}", "all", *_share(rules["passed"]))
    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ai", action="store_true", help="also test Claude's plans (needs ANTHROPIC_API_KEY)")
    args = parser.parse_args()

    client = versions = None
    if args.ai:
        from advisor import make_client
        from prompts import PROMPT_VERSIONS
        client, versions = make_client(), PROMPT_VERSIONS
        if client is None:
            raise SystemExit("Set ANTHROPIC_API_KEY first, or run without --ai.")

    out = run(client, versions)
    pd.set_option("display.width", 200, "display.max_colwidth", 70)
    print("ACCURACY ON REAL DATA\n")
    print(out["accuracy"].to_string(index=False), "\n")
    print("0. Wattage: EcoBill's assumed watts against measured watts\n")
    print(out["wattage"].drop(columns="home_id").to_string(index=False), "\n")
    print("1. Monthly units: EcoBill against the meters\n")
    print(out["appliances"].drop(columns="home_id").to_string(index=False))
    a = out["appliances"]
    print(f"\n   {a['within_25pct'].sum()}/{len(a)} appliances within 25%. "
          f"Mean absolute error {a['error_pct'].abs().mean():.1f}%.")
    est, met = a["ecobill_units"].sum(), a["metered_units"].sum()
    print(f"   All metered appliances together: EcoBill {est:.1f} vs metered {met:.1f} units "
          f"({(est - met) / met:+.1%}).\n")
    print("2. Real bill against EcoBill's appliance estimate\n")
    print(out["homes"].drop(columns="source").to_string(index=False), "\n")
    print("3. Saving plan checks on the real home(s)\n")
    c = out["checks"]
    print(c.assign(result=c["passed"].map({True: "PASS", False: "FAIL"}))
          [["home_id", "plan", "check", "result", "detail"]].to_string(index=False))
    print("\n   Passed per plan:")
    print(c.groupby(["dataset", "plan"], sort=False)["passed"].agg(["sum", "count"]).rename(
        columns={"sum": "passed", "count": "checks"}).to_string())

    RESULTS.mkdir(exist_ok=True)
    for name, df in out.items():
        df.to_csv(RESULTS / f"real_data_{name}.csv", index=False)
    print(f"\nSaved results/real_data_*.csv ({', '.join(out)})")


if __name__ == "__main__":
    main()
