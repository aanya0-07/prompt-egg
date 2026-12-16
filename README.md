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

## Run
```bash
pip install -r requirements.txt
streamlit run app.py
```
The app picks its model in this order:
1. **Claude**, if `ANTHROPIC_API_KEY` is set (environment variable or `.streamlit/secrets.toml`).
2. **A free local model through [Ollama](https://ollama.com)**, if Ollama is running. No API key or payment is needed:
   install Ollama, open it, then run `ollama pull qwen2.5:7b`. Use another model with `ECOBILL_MODEL=llama3.2:3b`.
3. **Demo mode**, where the tips come from built-in rules.

To score all the prompt versions, run `python evaluate.py`. That makes 80 model calls (about an hour with a local model).
Results are saved to `results/scores.csv` after every plan; if the run stops, start it again and it carries on.

## Checks
- `python test_math.py` recomputes every number the app produces on 1,014 households.
- `python test_real_data.py <iAWE electricity folder>` compares the appliance estimates with real metered data.
