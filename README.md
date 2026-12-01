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

It checks three things and saves them to `results/real_data_*.csv`. The app shows them in the **Project results** tab.
1. **Appliance maths:** EcoBill's assumed watts and estimated units against the plug meters.
2. **Bill gap:** the metered whole-home units against EcoBill's appliance estimate (it should warn above 25%).
3. **Saving plan:** 5 tips, tips only for appliances the home has, no tip saving more than the appliance really uses, free tips first, total saving at most 30% of the real bill, and a warning when the gap is over 25%.

Results on the iAWE home (515 units a month):

| Appliance | EcoBill watts | Measured watts | Units error |
|---|---|---|---|
| AC-1 | 1,500 | 1,336 | +12% |
| AC-2 | 1,500 | 1,734 | −13% |
| Refrigerator | 60 | 83 | −27% |
| Washing machine | 500 | 215 | +129% |
| Laptop | 60 | 34 | +75% |

- Single appliances can be far off, but the errors cancel out: for all five metered appliances together EcoBill estimates 202 units against 209 measured (−3%).
- The demo plan passes 6 of 7 plan checks. It fails only the bill-gap warning (the real bill is 61% above the metered appliances, because lights, fans, TV, geyser and pump were not metered), the same weakness the synthetic test found.
- Limits: this is one home over 1.6 days in August 2013, so hours per day are a short sample. Saving percentages (for example, 24% for the AC at 26°C) are not measured by this data.

**Adding more real homes:** add a row to `real_data/homes.csv` (metered units from a real bill) and one row per appliance to `real_data/appliances.csv`. Leave `metered_units_per_month` empty if the appliance has no plug meter. `real_check.py` picks them up automatically.

## Run
```bash
pip install -r requirements.txt
streamlit run app.py
```
Without an API key the app runs in demo mode, where the tips come from built-in rules.
For real AI plans, create `.streamlit/secrets.toml` containing `ANTHROPIC_API_KEY = "sk-ant-..."`.
To score all the prompt versions, run `python evaluate.py`. That makes 80 API calls.
