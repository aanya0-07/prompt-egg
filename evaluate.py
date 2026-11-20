"""Run every prompt version on every test household, score with the rubric, save to results/scores.csv.

Usage:  python evaluate.py      (needs ANTHROPIC_API_KEY)
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from advisor import get_plan, judge, make_client
from eval_data import HOUSEHOLDS, RUBRIC, household_prompt
from prompts import PROMPT_VERSIONS

SCORES_CSV = Path(__file__).parent / "results" / "scores.csv"


def _run_one(client, version: str, system_prompt: str, h: dict) -> dict:
    text = household_prompt(h)
    plan = get_plan(client, system_prompt, text)
    j = judge(client, RUBRIC, text, plan)
    row = {"version": version, "household": h["id"], "label": h["label"], "plan": plan.model_dump_json()}
    for c in RUBRIC:
        row[c] = getattr(j, c).score
        row[f"{c}_reason"] = getattr(j, c).reason
    row["total"] = sum(row[c] for c in RUBRIC)
    return row


def run_evaluation(client, progress=None, max_workers: int = 4) -> pd.DataFrame:
    jobs = [(v, p, h) for v, p in PROMPT_VERSIONS.items() for h in HOUSEHOLDS]
    rows = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [pool.submit(_run_one, client, *job) for job in jobs]
        for i, f in enumerate(futures, 1):
            rows.append(f.result())
            if progress:
                progress(i, len(jobs))
    df = pd.DataFrame(rows)
    SCORES_CSV.parent.mkdir(exist_ok=True)
    df.to_csv(SCORES_CSV, index=False)
    return df


def load_results() -> pd.DataFrame | None:
    return pd.read_csv(SCORES_CSV) if SCORES_CSV.exists() else None


if __name__ == "__main__":
    client = make_client()
    if client is None:
        raise SystemExit("Set ANTHROPIC_API_KEY first.")
    df = run_evaluation(client, progress=lambda i, n: print(f"\r{i}/{n}", end="", flush=True))
    print("\n", df.groupby("version")[list(RUBRIC) + ["total"]].mean().round(2).to_string())
    print(f"\nSaved {SCORES_CSV}")
