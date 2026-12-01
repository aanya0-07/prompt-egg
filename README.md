# ⚡ EcoBill – Electricity Bill Saver for Indian Homes

## Problem statement
Many Indian households can't tell what is driving their electricity bill. They don't know which appliances use the most power, so they waste energy and money and add to CO₂ emissions (India's grid emits about 0.7 kg CO₂ per unit).
General AI answers to "how do I save electricity?" tend to be generic, use jargon or exaggerate the savings.
This project designs and tests prompts so the AI gives **personalised, accurate, affordable and simple** saving plans.
It supports SDG 7 (Affordable and Clean Energy), SDG 12 (Responsible Consumption) and SDG 13 (Climate Action).

## How it works
1. The user enters their bill (units, ₹, people) and adjusts a ready-made appliance table.
2. Python calculates exactly how many units each appliance uses. The AI does not do this part.
3. Claude, using the best prompt, returns a structured plan with 5 tips. Each tip has a kind (Free, Low cost or Investment), a cost, the units saved and the calculation behind it.
4. The app works out the ₹ saved and CO₂ avoided from those units and shows everything as simple cards.

## Prompt versions (`prompts.py`)
| Version | Technique added |
|---|---|
| V1 | Baseline (no instructions) |
| V2 | Role prompting: certified home energy auditor |
| V3 | Grounding in the given data and step-by-step calculation of savings; checks the data for mismatches |
| V4 | Realistic reference figures, free tips first, advice that fits the family's budget, plain language |
| V5 | A few-shot example with one fully worked household |

## Evaluation (`eval_data.py`, `evaluate.py`)
There are 8 test households, including a student flat, a low-income rural home, an AC family in Delhi, a home that uses a geyser in winter, a bill that doesn't match the appliance list, and a home that is already efficient.
Claude acts as the judge and scores each plan from 1 to 5 on accuracy, personalisation, simplicity, affordability and sustainability.

## Real-data test (`real_data/`, `real_check.py`)
The 8 test households above are made up. To check EcoBill against reality, it is also tested on a **real, metered home**: the iAWE home in Delhi ([Batra et al. 2013](https://github.com/nipunbatra/Home_Deployment)), where a smart meter and plug meters on single appliances recorded every second.

```bash
python real_data/build_iawe.py   # downloads the raw iAWE files (58 MB, not committed) and rebuilds the tables
python real_check.py             # runs the checks; add --ai to also test Claude's plans (5 API calls per home)
```

It checks four things and saves them to `results/real_data_*.csv`. The app shows them in the **Project results** tab.
1. **Wattage:** EcoBill's assumed watts against watts measured in the home, from plug meters (hours of real use) and from a logged switch test, where each appliance was switched on and off alone and the jump in whole-home power was measured. A switch test is kept only if its on-jump and off-jump agree.
2. **Monthly units:** EcoBill's units estimate against the plug meters.
3. **Bill gap:** the metered whole-home units against EcoBill's appliance estimate (it should warn above 25%).
4. **Saving plan:** 5 tips, tips only for appliances the home has, no tip saving more than the appliance really uses, free tips first, total saving at most 30% of the real bill, and a warning when the gap is over 25%.

### Accuracy on real data (iAWE home, 515 units a month)

| Measure | Result |
|---|---|
| Appliance wattages within 25% of measured | 6 / 10 (60%) |
| Wattage error (median / mean) | 13.7% / 32.0% |
| Monthly units per appliance within 25% of the meter | 2 / 5 (40%), mean error 51.4% |
| Monthly units, all metered appliances together | 202.3 vs 209.0 units: −3.2% (96.8% accurate) |
| Saving plan checks passed (demo mode) | 6 / 7 (86%) |

| Appliance | Measured by | EcoBill watts | Measured watts | Error |
|---|---|---|---|---|
| Microwave / induction | switch test | 1,200 | 1,205 | −0.4% |
| Geyser | switch test (2) | 2,000 | 2,124 | −5.9% |
| AC-1 | plug meter | 1,500 | 1,336 | +12.3% |
| Ceiling fan | switch test (4) | 75 | 86 | −13.1% |
| AC-2 | plug meter | 1,500 | 1,734 | −13.5% |
| Tube light | switch test (8) | 40 | 46 | −13.8% |
| Television | switch test | 100 | 79 | +26.6% |
| Refrigerator | plug meter | 60 | 83 | −27.3% |
| Laptop | plug meter | 60 | 34 | +74.9% |
| Washing machine | plug meter | 500 | 215 | +132.5% |

What this shows:
- The big loads that drive bills (AC, geyser, microwave, fans, tube lights) are within 14%. The misses are small or variable loads: a washing machine without a heater, a laptop that is mostly idle, an older TV, and a fridge in a Delhi August.
- Errors on single appliances partly cancel out, so the total for the metered appliances is within 3.2%.
- The demo plan fails only the bill-gap warning: the real bill is 61% above the metered appliances (lights, fans, TV, geyser and pump had no plug meters), the same weakness the synthetic test found.
- Limits: this is one home, measured over 1.6 days in August 2013, so hours per day are a short sample. The saving percentages in the tips (for example 24% for the AC at 26°C) are not measured by this data, and Claude's plans need `--ai` and an API key.

**Adding more real homes:** add a row to `real_data/homes.csv` (metered units from a real bill) and one row per appliance to `real_data/appliances.csv`. Leave `metered_units_per_month` empty if the appliance has no plug meter. `real_check.py` picks them up automatically.

## Run
```bash
pip install -r requirements.txt
streamlit run app.py
```
Without an API key the app runs in demo mode, where the tips come from built-in rules.
For real AI plans, create `.streamlit/secrets.toml` containing `ANTHROPIC_API_KEY = "sk-ant-..."`.
To score all the prompt versions, run `python evaluate.py`. That makes 80 API calls.
