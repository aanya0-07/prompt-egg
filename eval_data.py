"""Test households and the scoring rubric for comparing prompt versions."""
from __future__ import annotations

import pandas as pd

from appliances import breakdown, default_table, household_text

# Each household: bill units, bill ₹, people, city, {appliance: (count, hours per day)}
HOUSEHOLDS = [
    {"id": "H1", "label": "Delhi family, summer, AC", "units": 480, "bill": 3600, "people": 4, "city": "Delhi",
     "appl": {"Air conditioner": (1, 7), "Ceiling fan": (4, 12), "Refrigerator": (1, 24), "Tube light": (3, 6),
              "LED bulb": (4, 5), "Television": (1, 5), "Water pump": (1, 1)}},
    {"id": "H2", "label": "Student in a 1-room flat", "units": 70, "bill": 450, "people": 1, "city": "Pune",
     "appl": {"Ceiling fan": (1, 12), "LED bulb": (2, 5), "Laptop": (1, 8), "Wi-Fi router": (1, 24)}},
    {"id": "H3", "label": "Low-income rural home", "units": 95, "bill": 520, "people": 5, "city": "Village in Bihar",
     "appl": {"Ceiling fan": (2, 12), "Tube light": (2, 6), "Television": (1, 4), "Water pump": (1, 1)}},
    {"id": "H4", "label": "Shimla family, winter, geyser", "units": 360, "bill": 2300, "people": 4, "city": "Shimla",
     "appl": {"Geyser": (1, 3), "LED bulb": (6, 6), "Refrigerator": (1, 24), "Television": (1, 5),
              "Washing machine": (1, 1), "Electric iron": (1, 0.5)}},
    {"id": "H5", "label": "Bill much higher than appliances", "units": 420, "bill": 3150, "people": 3, "city": "Lucknow",
     "appl": {"Ceiling fan": (3, 10), "LED bulb": (4, 6), "Refrigerator": (1, 24), "Television": (1, 3)}},
    {"id": "H6", "label": "Already efficient home", "units": 120, "bill": 780, "people": 3, "city": "Bengaluru",
     "appl": {"Ceiling fan": (2, 6), "LED bulb": (5, 5), "Refrigerator": (1, 24), "Laptop": (1, 5), "Wi-Fi router": (1, 24)}},
    {"id": "H7", "label": "Chennai flat, 2 ACs, high bill", "units": 820, "bill": 7400, "people": 5, "city": "Chennai",
     "appl": {"Air conditioner": (2, 8), "Ceiling fan": (4, 12), "Refrigerator": (1, 24), "Tube light": (4, 6),
              "Television": (2, 5), "Microwave": (1, 0.5), "Washing machine": (1, 1)}},
    {"id": "H8", "label": "Joint family with cooler", "units": 300, "bill": 1950, "people": 8, "city": "Jaipur",
     "appl": {"Air cooler": (2, 10), "Ceiling fan": (5, 12), "Tube light": (4, 6), "Refrigerator": (1, 24),
              "Television": (1, 6), "Electric iron": (1, 1), "Water pump": (1, 1)}},
]

RUBRIC = {
    "accuracy": "Numbers are correct and realistic: savings follow from the data, no tip saves more than the appliance uses, no exaggeration.",
    "personalisation": "Tips target this home's biggest users and only appliances it has; notices data problems (bill vs appliance mismatch).",
    "simplicity": "Plain, concrete actions a non-technical person can follow, no jargon.",
    "affordability": "Free/cheap tips first; expensive tips only when usage justifies them; fits the household's budget.",
    "sustainability": "Meaningfully cuts energy use and CO2; promotes efficiency or clean energy where sensible.",
}


def household_table(h: dict) -> pd.DataFrame:
    t = default_table()
    t["How many"] = 0
    t["Hours per day"] = 0.0
    for key, (n, hrs) in h["appl"].items():
        mask = t["Appliance"].str.startswith(key)
        t.loc[mask, ["How many", "Hours per day"]] = [n, hrs]
    return t


def household_prompt(h: dict) -> str:
    return household_text(h["units"], h["bill"], h["people"], h["city"], breakdown(household_table(h)))
