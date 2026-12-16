"""LLM calls (saving plan + LLM judge) and a rule-based demo plan.

The LLM is Claude when ANTHROPIC_API_KEY is set, otherwise a free local model through Ollama (see local_llm.py).
"""
from __future__ import annotations

import os
from typing import Literal

import anthropic
import pandas as pd
from pydantic import BaseModel, Field

from local_llm import OllamaClient

MODEL = "claude-opus-5-5"
BETAS = ["server-side-fallback-2026-07-01"]  # refusal fallback (beta)


def make_client(api_key: str | None = None) -> anthropic.Anthropic | OllamaClient | None:
    """Claude if an API key is set, else the local Ollama model if it is running, else None (demo mode)."""
    key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    if key:
        return anthropic.Anthropic(api_key=key)
    local = OllamaClient()
    return local if local.available() else None


def model_name(client) -> str:
    return client.name if isinstance(client, OllamaClient) else MODEL


# ---------------------------------------------------------------- saving plan

class Tip(BaseModel):
    title: str = Field(description="Short action, e.g. 'Set the AC to 26°C'")
    how_to: str = Field(description="One or two simple sentences on how to do it")
    appliance: str
    kind: Literal["Free", "Low cost", "Investment"]
    upfront_cost_inr: int = Field(description="Approximate one-time cost in rupees, 0 if free")
    units_saved_per_month: float = Field(description="Estimated kWh saved per month")
    calculation: str = Field(description="The short calculation behind units_saved_per_month")


class Plan(BaseModel):
    summary: str = Field(description="One or two plain sentences about this home's electricity use")
    biggest_users: list[str] = Field(description="Top 3 appliances by use, with a short note each")
    tips: list[Tip] = Field(description="Exactly 5 tips")
    check_note: str = Field(description="Any problem with the data, or an empty string")


TASK = "Here is my household's electricity data. Give me a plan with 5 tips to cut my electricity use.\n\n"


def get_plan(client, system_prompt: str, household: str) -> Plan:
    if isinstance(client, OllamaClient):
        return client.parse(system_prompt, TASK + household, Plan)
    kwargs = dict(
        model=MODEL,
        max_tokens=8000,
        betas=BETAS,
        fallbacks="default",
        output_config={"effort": "medium"},
        messages=[{"role": "user", "content": TASK + household}],
        output_format=Plan,
    )
    if system_prompt:
        kwargs["system"] = system_prompt
    resp = client.beta.messages.parse(**kwargs)
    if resp.parsed_output is None:
        raise RuntimeError(f"No plan returned (stop_reason={resp.stop_reason})")
    return resp.parsed_output


# ---------------------------------------------------------------- judge

class Score(BaseModel):
    score: int = Field(description="1 (very poor) to 5 (excellent)")
    reason: str


class Judgement(BaseModel):
    accuracy: Score
    personalisation: Score
    simplicity: Score
    affordability: Score
    sustainability: Score


def judge(client, rubric: dict[str, str], household: str, plan: Plan) -> Judgement:
    system = (
        "You are a strict home-energy expert grading an AI electricity-saving plan for an Indian household. "
        "Check the arithmetic yourself. Penalise exaggerated savings, tips for appliances the family does not have, "
        "expensive advice for low-income homes, and jargon. Score each criterion 1-5.\n\nRubric:\n"
        + "\n".join(f"- {k}: {v}" for k, v in rubric.items())
    )
    content = f"<household>\n{household}\n</household>\n\n<plan>\n{plan.model_dump_json(indent=1)}\n</plan>"
    if isinstance(client, OllamaClient):
        return client.parse(system, content, Judgement)
    resp = client.beta.messages.parse(
        model=MODEL,
        max_tokens=8000,
        betas=BETAS,
        fallbacks="default",
        output_config={"effort": "medium"},
        system=system,
        messages=[{"role": "user", "content": content}],
        output_format=Judgement,
    )
    if resp.parsed_output is None:
        raise RuntimeError(f"No judgement returned (stop_reason={resp.stop_reason})")
    return resp.parsed_output


# ---------------------------------------------------------------- demo plan (no API key)

# (keyword, title, how_to, kind, cost per unit of appliance, fraction of that appliance's units saved)
RULES = [
    ("Air conditioner", "Set the AC to 26°C", "Use 26°C with the fan on instead of 22°C. You will feel almost no difference.", "Free", 0, 0.24),
    ("Air conditioner", "Clean the AC filter", "Wash the filter every 2 weeks in summer.", "Free", 0, 0.05),
    ("Geyser", "Use the geyser for 15 minutes only", "Switch it on 15 minutes before bathing and off right after, or fit a timer.", "Free", 0, 0.35),
    ("Tube light", "Change tube lights to LED tubes", "A 20 W LED tube gives the same light as a 40 W tube light.", "Low cost", 200, 0.5),
    ("Ceiling fan", "Buy BLDC fans when replacing", "BLDC fans use about 30 W instead of 75 W.", "Investment", 3000, 0.58),
    ("Refrigerator", "Give the fridge some space", "Keep it 10 cm from the wall and close the door quickly.", "Free", 0, 0.07),
    ("Television", "Switch off at the plug", "Turn off the TV and set-top box at the switch, not the remote.", "Free", 0, 0.08),
    ("Laptop", "Switch off at the plug", "Shut down the computer and switch off the plug at night.", "Free", 0, 0.08),
    ("Water pump", "Run the pump only when needed", "Fix leaking taps and fill the tank once a day.", "Free", 0, 0.15),
    ("Washing machine", "Wash full loads in cold water", "Wait for a full load and skip the hot-water setting.", "Free", 0, 0.2),
    ("Electric iron", "Iron clothes in one batch", "Iron once or twice a week instead of daily.", "Free", 0, 0.2),
    ("Air cooler", "Keep the cooler near a window", "Fresh air makes it cool better, so you can use a lower speed.", "Free", 0, 0.1),
    ("Microwave", "Cover pots while cooking", "Covered cooking on induction uses less power.", "Free", 0, 0.1),
]


def demo_plan(bd: pd.DataFrame) -> Plan:
    tips = []
    for _, r in bd.iterrows():
        for key, title, how, kind, cost, frac in RULES:
            if r["Appliance"].startswith(key):
                saved = round(r["Units per month"] * frac, 1)
                tips.append(Tip(
                    title=title, how_to=how, appliance=r["Appliance"], kind=kind,
                    upfront_cost_inr=int(cost * r["How many"]), units_saved_per_month=saved,
                    calculation=f"{round(frac * 100)}% of {r['Units per month']:g} units",
                ))
    order = {"Free": 0, "Low cost": 1, "Investment": 2}
    tips = sorted(tips, key=lambda t: -t.units_saved_per_month)[:5]
    tips.sort(key=lambda t: (order[t.kind], -t.units_saved_per_month))
    top = bd.head(3)
    return Plan(
        summary=f"Your {top.iloc[0]['Appliance'].lower()} uses the most electricity in your home." if len(bd) else "Add your appliances to see a plan.",
        biggest_users=[f"{r['Appliance']} – {r['Units per month']:g} units" for _, r in top.iterrows()],
        tips=tips,
        check_note="",
    )
