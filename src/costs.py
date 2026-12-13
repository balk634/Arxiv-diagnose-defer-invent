"""Cost estimates and the spending ledger. Offline; reads no keys.

Ledger: results/spend_ledger.csv, one row per event.
  estimate : written when a batch is submitted (what we expected to pay)
  actual   : written when results are collected (computed from the usage numbers each provider returns)
Spent so far = all actual rows. Pending = estimates for batches whose results are not collected yet.
Every paid script refuses to send if spent + pending + this estimate would pass the per-provider ceiling.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
from pathlib import Path

from providers import CONFIG, MAX_OUT, MODELS, ROOT, request_text

import os
LEDGER = Path(os.environ.get("PIPELINE_TEST_LEDGER") or ROOT / "results" / "spend_ledger.csv")   # override: tests only
FIELDS = ["time", "set", "model", "event", "batch_id", "n_requests", "input_tokens", "output_tokens", "usd"]
CHARS_PER_TOKEN = 3.0        # conservative default (English with many numbers is ~3.5 to 4)
TYPICAL_OUTPUT = CONFIG["budget"]["typical_output_tokens"]
MARGIN = 1.25                # estimate = mean output tokens x 1.25
CAPS = CONFIG["budget"]["cap_per_provider_usd"]


def usd(model: str, input_tokens: float, output_tokens: float, batch: bool) -> float:
    pr = MODELS[model]["price_per_mtok"]
    cost = (input_tokens * pr["input"] + output_tokens * pr["output"]) / 1e6
    return cost * (MODELS[model]["batch_discount"] if batch else 1.0)


def run_stats(model: str) -> dict | None:
    """Mean output tokens and tokens-per-character from this study's collected answers (token counts only, never
    the answers themselves), once they exist."""
    for name in ("study",):
        d = ROOT / "cache" / "raw" / name
        if d.exists() and any(d.glob(f"*__{model}.json")):
            break
    else:
        return None
    recs = [json.loads(p.read_text(encoding="utf-8")) for p in d.glob(f"*__{model}.json")]
    recs = [r for r in recs if r.get("status") == "succeeded"]
    if not recs:
        return None
    out = [r["usage"]["output_tokens"] for r in recs]
    tpc = [r["usage"]["input_tokens"] / r["prompt_chars"] for r in recs if r.get("prompt_chars")]
    return {"run": name, "n": len(recs), "mean_output": sum(out) / len(out), "max_output": max(out),
            "tokens_per_char": (sum(tpc) / len(tpc)) if tpc else None}


def estimate(model: str, requests: list[dict], assume_output: float | None, batch: bool = True) -> dict:
    chars = sum(len(request_text(model, r)) for r in requests)
    ps = run_stats(model)
    tpc = ps["tokens_per_char"] if ps and ps["tokens_per_char"] else 1 / CHARS_PER_TOKEN
    in_tok = chars * tpc
    if assume_output is not None:
        out_each, basis = assume_output, "given on the command line"
    elif ps:
        out_each, basis = ps["mean_output"] * MARGIN, f"study mean {ps['mean_output']:.0f} x {MARGIN}"
    else:
        out_each = TYPICAL_OUTPUT[model] * MARGIN
        basis = f"typical {TYPICAL_OUTPUT[model]} x {MARGIN} (config/models.yaml)"
    n = len(requests)
    from providers import request_max_out
    worst_out = sum(request_max_out(model, r) for r in requests)
    return {"model": model, "n": n, "input_tokens": in_tok, "output_each": out_each, "basis": basis,
            "usd": usd(model, in_tok, out_each * n, batch),
            "worst_usd": usd(model, in_tok, worst_out, batch)}


def read_ledger() -> list[dict]:
    if not LEDGER.exists():
        return []
    with open(LEDGER, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_ledger(row: dict) -> None:
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    new = not LEDGER.exists()
    with open(LEDGER, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow({"time": dt.datetime.now().isoformat(timespec="seconds"), **row})


def provider_totals(provider: str, sets: set | None = None) -> tuple[float, float]:
    """(spent, pending) in USD for one provider, from the ledger; only the given ledger sets if `sets` is given."""
    rows = read_ledger()
    models = {m for m, c in MODELS.items() if c["provider"] == provider}
    rows = [r for r in rows if r["model"] in models and (sets is None or r["set"] in sets)]
    spent = sum(float(r["usd"]) for r in rows if r["event"] == "actual")
    done = {r["batch_id"] for r in rows if r["event"] == "actual"}
    pending = sum(float(r["usd"]) for r in rows if r["event"] == "estimate" and r["batch_id"] not in done)
    return spent, pending


def ceiling_for(provider: str, set_name: str | None = None) -> tuple[float, set | None]:
    """(ceiling, ledger sets it counts): the provider's cap, counting every set in this study's ledger."""
    return float(CAPS[provider]), None


def budget_table(estimates: list[dict], cap: int = MAX_OUT, set_name: str | None = None) -> tuple[str, bool]:
    """Readable cost table and whether every provider stays under its ceiling."""
    lines = [f"{'model':8} {'calls':>5} {'est. input tok':>14} {'output tok/call':>15} {'estimate':>9} "
             f"{'worst case':>10} {'spent':>7} {'pending':>8} {'left after':>10}"]
    ok = True
    for e in estimates:
        ceiling, sets = ceiling_for(MODELS[e["model"]]["provider"], set_name)
        spent, pending = provider_totals(MODELS[e["model"]]["provider"], sets)
        left = ceiling - spent - pending - e["usd"]
        ok &= left >= 0
        lines.append(f"{e['model']:8} {e['n']:>5} {e['input_tokens']:>14,.0f} {e['output_each']:>15,.0f} "
                     f"${e['usd']:>8.3f} ${e['worst_usd']:>9.3f} ${spent:>6.3f} ${pending:>7.3f} ${left:>9.3f}")
        lines.append(f"         output basis: {e['basis']}")
    total = sum(e["usd"] for e in estimates)
    ceil_txt = ", ".join(f"{p} ${v:.2f}" for p, v in CAPS.items())
    lines.append(f"total estimate ${total:.3f}; ceiling {ceil_txt}; "
                 f"worst case = every call uses all {cap:,} output tokens")
    return "\n".join(lines), ok
