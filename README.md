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
The 8 test households above are made up. EcoBill is also tested on **real, metered data from three public datasets**:

| Dataset | What it has | Used for |
|---|---|---|
| [iAWE](https://github.com/nipunbatra/Home_Deployment) (Batra et al. 2013), Delhi, India | 1 home: smart meter + plug meters (1 reading a second) + a logged switch test | wattages, monthly units, bill gap, plan checks |
| [REDD](https://github.com/wychz/nilm_project_redd) (Kolter & Johnson, MIT 2011), Massachusetts, USA | 5 homes with a fridge or microwave circuit: whole-home mains + circuit meters, 4 to 18 days each | wattages, monthly units, bill gap, plan checks |
| [Dinar et al. 2025](https://github.com/fariddinar/nilm-dataset) (Sensors 25, 4601), France | appliance meters over 16 recording sessions | wattages only (sessions are too short for monthly use) |

```bash
python real_data/build_all.py   # downloads the raw files (about 470 MB, not committed) and rebuilds the tables
python real_check.py            # runs the checks; add --ai to also test Claude's plans (5 API calls per home)
```

The raw files are pinned to fixed commits, so rebuilding always gives the same numbers. Only the small derived tables (`homes.csv`, `appliances.csv`, `switch_tests.csv`) are committed. Results go to `results/real_data_*.csv`, and the app shows them in the **Project results** tab.

How the data is matched to EcoBill:
- Only appliances that EcoBill models are compared. US washer-dryers and central AC are different machines from EcoBill's washing machine and 1.5-ton split AC, so they are left out. REDD house 4 has no matching circuit, so it is left out.
- A fridge is measured by its 24-hour average draw, the way EcoBill describes it (60 W, 24 hours a day).
- For other appliances, watts and units count only the time the appliance is running (above 10 W; above 300 W for a microwave, whose circuit also carries a clock and small kitchen loads).
- iAWE switch tests are kept only when the on-jump and the off-jump in whole-home power agree.

### Accuracy on real data

| Measure | Scope | Count | Result |
|---|---|---|---|
| Real homes with a whole-home meter | all | 6 | iAWE (India), REDD (USA) |
| Appliance wattages within 25% of measured | all | 14 / 22 | 64% |
| Wattage, median absolute error | all |  | 21.6% |
| Appliance wattages within 25% of measured | iAWE (India) | 7 / 10 | 70% (median error 13.7%) |
| Appliance wattages within 25% of measured | REDD (USA) | 5 / 8 | 62% (median error 23.6%) |
| Appliance wattages within 25% of measured | Dinar et al. 2025 (France) | 2 / 4 | 50% (median error 28.5%) |
| Monthly units per appliance within 25% of meter | all | 8 / 13 | 62% |
| Monthly units per appliance within 25% of meter | iAWE (India) | 3 / 5 | 60% |
| Monthly units per appliance within 25% of meter | REDD (USA) | 5 / 8 | 62% |
| Monthly units, all metered appliances together | all | 440.7 vs 467.8 | -5.8% (94.2% accurate) |
| Monthly units per home (metered appliances), mean accuracy | all | 6 homes | 86.2% (range 74.6% to 99.8%) |
| Plan checks passed: Demo mode | all | 31 / 42 | 74% |
| Plan checks passed, not counting the bill-gap warning: Demo mode | all | 31 / 36 | 86% |

### Wattage: EcoBill vs measured (22 measurements)

| Dataset | Appliance | Measured by | EcoBill W | Measured W | Error |
|---|---|---|---|---|---|
| Dinar et al. 2025 (France) | Fridge (France, 16 sessions) | appliance meter | 60 | 57 | +5.1% |
| Dinar et al. 2025 (France) | Iron (France, 12 sessions) | appliance meter | 1,000 | 1,313 | -23.9% |
| Dinar et al. 2025 (France) | Electric water heater (France, 14 sessions) | appliance meter | 2,000 | 1,503 | +33.1% |
| Dinar et al. 2025 (France) | Laptop charger (France, 16 sessions) | appliance meter | 60 | 36 | +68.1% |
| REDD (USA) | Refrigerator (REDD house 1) | circuit meter | 60 | 56 | +6.8% |
| REDD (USA) | Refrigerator (REDD house 5) | circuit meter | 60 | 69 | -13.4% |
| REDD (USA) | Microwave (REDD house 1) | circuit meter | 1,200 | 1,518 | -20.9% |
| REDD (USA) | Refrigerator (REDD house 6) | circuit meter | 60 | 77 | -22.3% |
| REDD (USA) | Refrigerator (REDD house 2) | circuit meter | 60 | 80 | -24.8% |
| REDD (USA) | Refrigerator (REDD house 3) | circuit meter | 60 | 47 | +27.1% |
| REDD (USA) | Microwave (REDD house 3) | circuit meter | 1,200 | 1,671 | -28.2% |
| REDD (USA) | Microwave (REDD house 2) | circuit meter | 1,200 | 1,827 | -34.3% |
| iAWE (India) | Microwave / induction | switch test | 1,200 | 1,204 | -0.4% |
| iAWE (India) | Geyser / water heater | switch test | 2,000 | 2,124 | -5.9% |
| iAWE (India) | AC-1 (big room) | plug meter | 1,500 | 1,336 | +12.3% |
| iAWE (India) | Ceiling fan | switch test | 75 | 86 | -13.1% |
| iAWE (India) | AC-2 (small room) | plug meter | 1,500 | 1,734 | -13.5% |
| iAWE (India) | Tube light | switch test | 40 | 46 | -13.8% |
| iAWE (India) | Refrigerator | plug meter | 60 | 70 | -14.8% |
| iAWE (India) | Television | switch test | 100 | 79 | +26.6% |
| iAWE (India) | Laptop | plug meter | 60 | 34 | +74.9% |
| iAWE (India) | Washing machine | plug meter | 500 | 215 | +132.5% |

### Real bills vs the appliances EcoBill was given

| Home | Days metered | Real units/month | Units EcoBill was given | Gap |
|---|---|---|---|---|
| iAWE-Delhi | 1.65 | 515.0 | 208.6 | +60% |
| REDD-house-1 | 18.25 | 275.7 | 52.9 | +81% |
| REDD-house-2 | 13.97 | 165.8 | 46.4 | +72% |
| REDD-house-3 | 17.04 | 320.5 | 46.4 | +86% |
| REDD-house-5 | 3.61 | 461.4 | 43.2 | +91% |
| REDD-house-6 | 18.48 | 342.5 | 43.2 | +87% |

What this shows:
- Big Indian loads are close: both ACs, the Delhi geyser, ceiling fans and tube lights are within 14%, and 6 of 7 fridges are within 25%. Microwaves are mixed (2 of 4 within 25%; US microwaves draw 1.5 to 1.8 kW against EcoBill's 1.2 kW). The biggest misses are small or variable loads (a washing machine without a heater, laptops that are mostly idle) and the French water heater, measured at 1.5 kW against EcoBill's 2 kW.
- Errors on single appliances partly cancel out: across all metered appliances EcoBill's monthly units are within 5.8% of the meters (94.2% accurate).
- Demo-mode plans never claim more saving than an appliance really uses and always list free tips first. They fail two things on real homes: they never warn when the bill is far above the listed appliances, and they cannot give 5 tips when the family lists only one or two appliances.
- Limits: the homes were metered for 1.6 to 18 days, and only some appliances in each home had meters. The saving percentages in the tips (for example 24% for the AC at 26°C) are not measured by these datasets, and Claude's plans need `--ai` and an API key.

**Adding more real homes:** add a row to `real_data/homes.csv` (metered units from a real bill) and one row per appliance to `real_data/appliances.csv`. Leave `metered_units_per_month` empty if the appliance has no meter. `real_check.py` picks them up automatically.

## Run
```bash
pip install -r requirements.txt
streamlit run app.py
```
Without an API key the app runs in demo mode, where the tips come from built-in rules.
For real AI plans, create `.streamlit/secrets.toml` containing `ANTHROPIC_API_KEY = "sk-ant-..."`.
To score all the prompt versions, run `python evaluate.py`. That makes 80 API calls.
