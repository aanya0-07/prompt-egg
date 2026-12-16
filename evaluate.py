"""Run every prompt version on every test household, score with the rubric, save to results/scores.csv.

Usage:  python evaluate.py
Uses Claude if ANTHROPIC_API_KEY is set, otherwise the free local model through Ollama (see local_llm.py).
Results are saved after every plan, so an interrupted run carries on where it stopped when started again.
"""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd

from advisor import get_plan, judge, make_client, model_name
from eval_data import HOUSEHOLDS, RUBRIC, household_prompt
from local_llm import OllamaClient
from prompts import PROMPT_VERSIONS

SCORES_CSV = Path(__file__).parent / "results" / "scores.csv"
_lock = threading.Lock()


def _run_one(client, version: str, system_prompt: str, h: dict) -> dict:
    text = household_prompt(h)
    row = {"version": version, "household": h["id"], "label": h["label"], "model": model_name(client)}
    try:
        t0 = time.time()
        plan = get_plan(client, system_prompt, text)
        row["plan_seconds"] = round(time.time() - t0, 1)
        t0 = time.time()
        j = judge(client, RUBRIC, text, plan)
        row["judge_seconds"] = round(time.time() - t0, 1)
    except Exception as e:  # keep going; the failure is recorded instead of stopping the whole run
        row["error"] = f"{type(e).__name__}: {e}"[:500]
        return row
    row["plan"] = plan.model_dump_json()
    row["n_tips"] = len(plan.tips)
    row["units_saved"] = round(sum(t.units_saved_per_month for t in plan.tips), 1)
    row["check_note"] = plan.check_note
    clamped = 0
    for c in RUBRIC:
        s = getattr(j, c).score
        row[c] = min(5, max(1, s))  # keep a local model's score on the 1-5 scale
        clamped += int(s != row[c])
        row[f"{c}_reason"] = getattr(j, c).reason
    row["scores_clamped"] = clamped
    row["total"] = sum(row[c] for c in RUBRIC)
    row["error"] = ""
    return row


def _save(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    SCORES_CSV.parent.mkdir(exist_ok=True)
    df.to_csv(SCORES_CSV, index=False)
    return df


def run_evaluation(client, progress=None, max_workers: int | None = None) -> pd.DataFrame:
    if max_workers is None:  # one at a time on a laptop; Claude's API handles four in parallel
        max_workers = 1 if isinstance(client, OllamaClient) else 4
    done: list[dict] = []
    if SCORES_CSV.exists():  # resume: keep finished rows from the same model, redo failed ones
        old = _read(SCORES_CSV)
        if "model" in old and (old["model"] == model_name(client)).all():
            done = [r for r in old.to_dict("records") if not r.get("error")]
    finished = {(r["version"], r["household"]) for r in done}
    jobs = [(v, p, h) for v, p in PROMPT_VERSIONS.items() for h in HOUSEHOLDS if (v, h["id"]) not in finished]
    rows = list(done)
    total = len(PROMPT_VERSIONS) * len(HOUSEHOLDS)
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [pool.submit(_run_one, client, *job) for job in jobs]
        for f in as_completed(futures):
            row = f.result()
            with _lock:
                rows.append(row)
                _save(rows)
            if progress:
                progress(len(rows), total, row)
    order = {v: i for i, v in enumerate(PROMPT_VERSIONS)}
    rows.sort(key=lambda r: (order[r["version"]], r["household"]))
    return _save(rows)


def _read(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    for c in ("error", "check_note", "plan"):
        if c in df:
            df[c] = df[c].fillna("")
    return df


def load_results() -> pd.DataFrame | None:
    if not SCORES_CSV.exists():
        return None
    df = _read(SCORES_CSV)
    return df[df["error"] == ""] if "error" in df else df


def _print_progress(i: int, n: int, row: dict) -> None:
    msg = row["error"] or f"total {row['total']}/25, {row['plan_seconds'] + row['judge_seconds']:.0f} s"
    print(f"[{i:>2}/{n}] {row['version'][:2]} {row['household']}: {msg}", flush=True)


if __name__ == "__main__":
    client = make_client()
    if client is None:
        raise SystemExit("No model available. Set ANTHROPIC_API_KEY, or install Ollama and run:  "
                         f"ollama pull {OllamaClient().model}")
    print(f"Model: {model_name(client)}", flush=True)
    df = run_evaluation(client, progress=_print_progress)
    ok = df[df["error"] == ""]
    if len(ok) < len(df):
        print(f"\n{len(df) - len(ok)} runs failed; run the script again to retry them.")
    print("\n", ok.groupby("version")[list(RUBRIC) + ["total"]].mean().round(2).to_string())
    print(f"\nSaved {SCORES_CSV}")
