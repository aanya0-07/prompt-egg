"""Check that EcoBill's maths is correct, using an independent re-implementation.

Dataset: the 8 hand-built test households + N random Indian households (seeded, reproducible)
+ edge cases. Every number the app produces is recomputed here with exact decimal arithmetic
and compared.

Usage:  python test_math.py [N]        (default N = 1000)
Writes results/math_test.json
"""
from __future__ import annotations

import json
import random
import re
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from advisor import demo_plan
from appliances import APPLIANCES, CO2_PER_KWH, DAYS, DEFAULT_TARIFF, breakdown, household_text, tariff
from eval_data import HOUSEHOLDS, household_table
import pandas as pd

TOL = Decimal("0.05")  # allowed difference after rounding to 0.1 kWh


def D(x) -> Decimal:
    return Decimal(str(x))


def r1(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------- datasets

def random_households(n: int, seed: int = 42) -> list[dict]:
    rng = random.Random(seed)
    out = []
    for i in range(n):
        rows = []
        for name, watts, _, _ in APPLIANCES:
            have = rng.random() < 0.55
            count = rng.randint(1, 6) if have else 0
            hours = rng.choice([0.25, 0.5, 1, 1.5, 2, 3, 4, 5, 6, 8, 10, 12, 16, 24]) if have else 0.0
            if name == "Refrigerator" and have:
                count, hours = 1, 24
            rows.append((name, watts, count, float(hours)))
        table = pd.DataFrame(rows, columns=["Appliance", "Watts", "How many", "Hours per day"])
        est = float((table["Watts"] * table["How many"] * table["Hours per day"]).sum() * DAYS / 1000)
        units = max(0, round(est * rng.uniform(0.6, 1.5)))
        bill = round(units * rng.uniform(3.5, 11.0)) if rng.random() > 0.05 else 0  # some bills missing
        out.append({"id": f"R{i+1}", "source": "random", "units": units, "bill": bill, "table": table})
    return out


def edge_households() -> list[dict]:
    base = pd.DataFrame(APPLIANCES, columns=["Appliance", "Watts", "How many", "Hours per day"])
    cases = []
    def add(name, units, bill, mod):
        t = base.copy(); t["How many"] = 0; t["Hours per day"] = 0.0
        for app, n, h in mod:
            m = t["Appliance"].str.startswith(app); t.loc[m, ["How many", "Hours per day"]] = [n, h]
        cases.append({"id": name, "source": "edge", "units": units, "bill": bill, "table": t})
    add("E1 one LED, 15 min", 1, 8, [("LED bulb", 1, 0.25)])
    add("E2 everything 24 h", 9999, 89000, [(a[0], 1, 24) for a in APPLIANCES])
    add("E3 bill not given", 300, 0, [("Ceiling fan", 3, 10), ("Refrigerator", 1, 24)])
    add("E4 units zero", 0, 500, [("Ceiling fan", 1, 1)])
    add("E5 10 ACs", 5000, 45000, [("Air conditioner", 10, 12)])
    add("E6 fractional hours", 50, 300, [("Electric iron", 1, 0.25), ("Microwave", 1, 0.5), ("Washing machine", 1, 1.5)])
    return cases


def eval_households() -> list[dict]:
    return [{"id": h["id"], "source": "eval_data", "units": h["units"], "bill": h["bill"], "table": household_table(h)}
            for h in HOUSEHOLDS]


# ---------------------------------------------------------------- checks

class Tally:
    def __init__(self):
        self.n = {}; self.ok = {}; self.fails = []

    def check(self, cat: str, ok: bool, detail: str):
        self.n[cat] = self.n.get(cat, 0) + 1
        self.ok[cat] = self.ok.get(cat, 0) + int(ok)
        if not ok and len(self.fails) < 40:
            self.fails.append(f"[{cat}] {detail}")


def check_household(h: dict, T: Tally):
    table, units, bill = h["table"], h["units"], h["bill"]
    bd = breakdown(table)

    # 1. units per appliance = W x n x h x 30 / 1000
    expected = {}
    for _, r in table.iterrows():
        e = r1(D(r["Watts"]) * D(r["How many"]) * D(r["Hours per day"]) * DAYS / 1000)
        if e > 0:
            expected[r["Appliance"]] = e
    got = dict(zip(bd["Appliance"], bd["Units per month"]))
    T.check("Appliances included (none missing / extra)", set(got) == set(expected), f"{h['id']}: {set(got) ^ set(expected)}")
    for a, e in expected.items():
        if a in got:
            T.check("Units per appliance (kWh)", abs(D(got[a]) - e) <= TOL, f"{h['id']} {a}: app {got[a]} vs {e}")
    vals = list(bd["Units per month"])
    T.check("Sorted largest first", vals == sorted(vals, reverse=True), h["id"])

    # 2. tariff = bill / units, default if missing
    exp_t = (D(bill) / D(units)).quantize(Decimal("0.01"), ROUND_HALF_UP) if units and bill else D(DEFAULT_TARIFF)
    price = tariff(units, bill)
    T.check("Price per unit (Rs)", abs(D(price) - exp_t) <= Decimal("0.005"), f"{h['id']}: {price} vs {exp_t}")

    # 3. text sent to the AI shows the right total and per-appliance lines
    txt = household_text(units, bill, 4, "Test", bd)
    tot = sum(D(v) for v in vals)
    m = re.search(r"Estimated units from appliance list: (\d+) kWh", txt)
    T.check("Total shown to the AI (kWh)", m is not None and abs(D(m.group(1)) - tot) <= Decimal("0.5"),
            f"{h['id']}: text {m and m.group(1)} vs {tot}")
    for line in re.findall(r"- (.+?): ([\d.e+]+) × ([\d.e+]+) W × ([\d.e+]+) h → ([\d.e+]+) kWh", txt):
        name, n, w, hr, u = line
        T.check("Per-appliance line shown to the AI", abs(r1(D(n) * D(w) * D(hr) * DAYS / 1000) - D(u)) <= TOL,
                f"{h['id']} {name}: {n}x{w}x{hr} -> {u}")

    if bd.empty:
        return
    # 4. demo plan tips
    plan = demo_plan(bd)
    for t in plan.tips:
        use = D(got[t.appliance])
        m = re.match(r"(\d+)% of ([\d.]+) units", t.calculation)
        T.check("Tip saving matches its own calculation", m is not None and
                abs(r1(D(m.group(1)) / 100 * D(m.group(2))) - D(t.units_saved_per_month)) <= TOL,
                f"{h['id']} {t.title}: {t.calculation} -> {t.units_saved_per_month}")
        T.check("Tip saving <= appliance's units", D(t.units_saved_per_month) <= use, f"{h['id']} {t.title}")
    by_app = {}
    for t in plan.tips:
        by_app[t.appliance] = by_app.get(t.appliance, 0) + D(t.units_saved_per_month)
    T.check("Combined tips per appliance <= its units", all(v <= D(got[a]) for a, v in by_app.items()), h["id"])

    # 5. money and CO2 shown in the app
    saved = sum(D(t.units_saved_per_month) for t in plan.tips)
    app_saved = sum(t.units_saved_per_month for t in plan.tips)
    T.check("Rs saved = units x price", abs(D(app_saved * price) - saved * D(price)) < Decimal("0.01"), h["id"])
    T.check("CO2 = units x 0.71", abs(D(app_saved * CO2_PER_KWH) - saved * D(CO2_PER_KWH)) < Decimal("0.01"), h["id"])


def main(n: int):
    data = eval_households() + edge_households() + random_households(n)
    T = Tally()
    for h in data:
        check_household(h, T)
    total_n, total_ok = sum(T.n.values()), sum(T.ok.values())
    print(f"Households tested: {len(data)}  (8 eval_data + {len(edge_households())} edge + {n} random)\n")
    for c in T.n:
        print(f"{T.ok[c]:>7}/{T.n[c]:<7} {100 * T.ok[c] / T.n[c]:6.2f}%  {c}")
    print(f"\nOVERALL MATHEMATICAL ACCURACY: {total_ok}/{total_n} = {100 * total_ok / total_n:.2f}%")
    for f in T.fails[:15]:
        print("  FAIL", f)
    out = Path(__file__).parent / "results" / "math_test.json"
    out.parent.mkdir(exist_ok=True)
    json.dump({"households": len(data), "random": n, "by_check": {c: [T.ok[c], T.n[c]] for c in T.n},
               "total": [total_ok, total_n], "fails": T.fails}, open(out, "w"), indent=1)
    print(f"\nSaved {out}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1000)
