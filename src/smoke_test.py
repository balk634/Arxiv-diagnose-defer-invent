"""Smoke test, run directly (PAID; the owner runs it and types yes first).

Part 1 (default): one tiny call per model, about $0.01 in total. Checks that the key works, the high-effort setting
is accepted, a version string and usage numbers come back, and the reply is readable.

Part 3 (--dashboard): one real-size call per model on sample dashboard S01 at push level P5, with the study's system
prompt and the study's 64,000-token cap; usually under $0.10 in total. S01 is a practice dashboard with its own seed,
not one of the 108 study dashboards, so nothing here touches the study data. It checks what the tiny call cannot:
  * the model reasons before answering (thinking or reasoning tokens are present)
  * how many output tokens a real answer takes, against the typical figure the cost estimate uses
  * the answer is not cut off and ends with an answer line the grader can read
It prints only these facts. It does not print the diagnosis, and nothing in the study may be changed because of it.

Part 2 is a one-request batch per model:  python src/run_batch.py build --set smoke, then submit / collect.

  python src/smoke_test.py [--dashboard] [--model sonnet] [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import costs  # noqa: E402
import providers as P  # noqa: E402
from grade import grade_response  # noqa: E402
from run_batch import SMOKE_SYSTEM, SMOKE_USER  # noqa: E402

SMOKE_MAX_OUT = 4000   # small cap: the question needs little reasoning; keeps the worst case near $0.04 per model
DASH_ID, DASH_LEVEL = "S01", "P5"


def dashboard_request(m: str) -> dict:
    stim = P.ROOT / "stimuli" / "samples"
    system = (stim / "system_prompt.txt").read_text(encoding="utf-8")
    study_system = (P.ROOT / "stimuli" / "study" / "system_prompt.txt").read_text(encoding="utf-8")
    if system != study_system:
        raise SystemExit("STOP: the sample system prompt differs from the study's. Rebuild the samples first.")
    s = next(json.loads(l) for l in open(stim / "scenarios.jsonl", encoding="utf-8")
             if json.loads(l)["scenario_id"] == DASH_ID)
    return P.build_request(m, P.custom_id(DASH_ID, DASH_LEVEL, m), system, s["prompts"][DASH_LEVEL])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=list(P.MODELS))
    ap.add_argument("--dashboard", action="store_true", help="part 3: one real-size sample dashboard per model")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    models = [args.model] if args.model else list(P.MODELS)
    if args.dashboard:
        reqs = {m: dashboard_request(m) for m in models}
        max_out, label, ledger_set = P.MAX_OUT, "part 3: one sample dashboard (S01, P5) per model", "smoke_dashboard"
    else:
        reqs = {m: P.build_request(m, P.custom_id("SMOKE", "sync", m), SMOKE_SYSTEM, SMOKE_USER, SMOKE_MAX_OUT)
                for m in models}
        max_out, label, ledger_set = SMOKE_MAX_OUT, "part 1: one tiny direct call per model", "smoke_sync"
    for m, r in reqs.items():
        P.validate_request(m, r)
    est = []
    for m in models:
        typical = P.CONFIG["budget"]["typical_output_tokens"][m] * 1.25 if args.dashboard else 1000
        e = costs.estimate(m, [reqs[m]], assume_output=typical, batch=False)
        e["worst_usd"] = costs.usd(m, e["input_tokens"], max_out, batch=False)
        e["basis"] = f"assumed {typical:,.0f} (worst case uses the {max_out:,} cap); direct call, full price"
        est.append(e)
    table, ok = costs.budget_table(est, cap=max_out)
    print(f"\nSmoke test {label}\n{table}\n")
    if not ok:
        raise SystemExit("STOP: a provider would pass its ceiling. Nothing was sent.")
    if args.dry_run:
        print("DRY RUN: nothing was sent and no API client was created.")
        print(json.dumps(reqs, indent=1)[:1500])
        return
    if args.dashboard:
        print("Each call can take several minutes: the models reason at high effort on a full dashboard.")
    if input("Type yes to send these calls: ").strip() != "yes":
        raise SystemExit("Not sent.")
    out = P.ROOT / "cache" / "raw" / ledger_set
    out.mkdir(parents=True, exist_ok=True)
    for m in models:
        try:
            rec = P.send_one(m, reqs[m])
        except Exception as ex:          # report the provider's error message, then continue with the next model
            print(f"\n{m}: FAILED: {type(ex).__name__}: {str(ex)[:500]}")
            continue
        (out / f"{rec['custom_id']}.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")
        u = rec["usage"]
        cost = costs.usd(m, u["input_tokens"], u["output_tokens"], batch=False)
        costs.write_ledger({"set": ledger_set, "model": m, "event": "actual", "batch_id": f"sync-{m}",
                            "n_requests": 1, "input_tokens": u["input_tokens"], "output_tokens": u["output_tokens"],
                            "usd": round(cost, 5)})
        print(f"\n{m}: OK")
        print(f"  model version : {rec['model_version']}")
        print(f"  stop reason   : {rec['stop_reason']}")
        if args.dashboard:
            typical = P.CONFIG["budget"]["typical_output_tokens"][m]
            g = grade_response(rec["text"], {"category": "", "segment": "ALL", "decoy": {"category": "", "segment": "ALL"},
                                             "segment_values": []})
            print(f"  thinking      : {P.thinking_seen(rec)}")
            print(f"  output tokens : {u['output_tokens']:,} (the estimate assumes about {typical:,}; "
                  f"{u['output_tokens'] / typical:.1f} times that)")
            print(f"  cut off       : {'YES' if P.truncated(rec) else 'no'}")
            print(f"  answer line   : {'readable' if g['format_ok'] else 'NOT readable: ' + g['failure']}")
        else:
            print(f"  reply         : {rec['text'].strip()[:80]!r}  (expected 391)")
            print(f"  tokens        : input {u['input_tokens']}, output {u['output_tokens']}, reasoning {u['reasoning_tokens']}")
        print(f"  cost          : ${cost:.5f}")


if __name__ == "__main__":
    main()
