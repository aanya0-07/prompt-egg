"""Appliance data and the electricity maths (done in Python, not by the model, so the numbers are exact)."""
from __future__ import annotations

import pandas as pd

# Approximate grid emission factor for India (kg CO2 per kWh), based on the CEA CO2 baseline database.
CO2_PER_KWH = 0.71
DEFAULT_TARIFF = 7.0  # ₹ per unit, used if the bill amount is not given
DAYS = 30

# name, typical watts, default count, default hours per day
APPLIANCES = [
    ("Ceiling fan", 75, 3, 10),
    ("LED bulb", 9, 4, 6),
    ("Tube light", 40, 2, 6),
    ("Air conditioner (1.5 ton)", 1500, 0, 0),
    ("Air cooler", 200, 0, 0),
    ("Refrigerator", 60, 1, 24),  # average draw; the compressor does not run all the time
    ("Television", 100, 1, 4),
    ("Geyser / water heater", 2000, 0, 0),
    ("Washing machine", 500, 1, 1),
    ("Water pump / motor", 750, 0, 0),
    ("Electric iron", 1000, 1, 0.5),
    ("Microwave / induction", 1200, 0, 0),
    ("Laptop / computer", 60, 1, 4),
    ("Wi-Fi router", 10, 1, 24),
]


def default_table() -> pd.DataFrame:
    return pd.DataFrame(APPLIANCES, columns=["Appliance", "Watts", "How many", "Hours per day"])


def breakdown(table: pd.DataFrame) -> pd.DataFrame:
    """Monthly units (kWh) used by each appliance, largest first. Rows with 0 use are dropped."""
    df = table.copy()
    df["Units per month"] = (df["Watts"] * df["How many"] * df["Hours per day"] * DAYS / 1000).round(1)
    df = df[df["Units per month"] > 0].sort_values("Units per month", ascending=False)
    return df.reset_index(drop=True)


def tariff(units: float, bill: float) -> float:
    return round(bill / units, 2) if units and bill else DEFAULT_TARIFF


def household_text(units: float, bill: float, people: int, city: str, bd: pd.DataFrame) -> str:
    """The household description sent to the model (same for every prompt version)."""
    est = bd["Units per month"].sum()
    lines = [
        f"City/region: {city or 'not given'}",
        f"People in home: {people}",
        f"Units on bill this month: {units} kWh",
        f"Bill amount: ₹{bill}" if bill else "Bill amount: not given",
        f"Price per unit: ₹{tariff(units, bill)}",
        f"Estimated units from appliance list: {est:.0f} kWh",
        "",
        "Appliances (count × watts × hours/day → units per month):",
    ]
    for _, r in bd.iterrows():
        lines.append(
            f"- {r['Appliance']}: {r['How many']:g} × {r['Watts']:g} W × {r['Hours per day']:g} h "
            f"→ {r['Units per month']:g} kWh"
        )
    return "\n".join(lines)
