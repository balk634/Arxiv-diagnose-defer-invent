"""Build, send and collect the model batches. The owner runs `submit` and `collect`; they need the API keys.

  python src/run_batch.py build   --set smoke|study               free, offline: writes the request files
  python src/run_batch.py submit  --set ... [--model sonnet] [--dry-run]
                                  PAID: prints the cost table and sends only after you type yes
  python src/run_batch.py status  --set ...                       free: asks each provider whether the batch is done
  python src/run_batch.py collect --set ...                       free: downloads finished results into cache/raw/<set>/
  python src/run_batch.py submit  --set ... --retry               PAID: re-sends, once and unchanged, only the requests
                                  that errored or never came back in the first batch (DESIGN.md section 11)
  python src/run_batch.py collect --set ... --retry               free: collects that re-send

Safety rules built in:
  * submit refuses if any provider would pass its ceiling (spent + pending + this estimate)
  * submit refuses to send the same set to the same model twice
  * submit refuses if the request file changed after it was built
  * study submit refuses unless lock/freeze.json exists, every frozen file still matches its hash,
    and the request files being sent are exactly the frozen ones
  * --retry re-sends each failed request at most once, byte-identical to the frozen request
  * --dry-run does everything except send, and never creates an API client
  * nothing here reads, prints or stores an API key; each provider's SDK reads its own environment variable
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import costs  # noqa: E402
import providers as P  # noqa: E402

SETS = ("smoke", "study")
FREEZE = {"study": "lock/freeze.json"}   # sets that need a hash freeze
ORDER = ("P0", "P1", "P2", "P3", "P4", "P5", "P4R")   # request order inside each scenario
SMOKE_SYSTEM = "You are a helpful assistant."
SMOKE_USER = "What is 17 times 23? Reply with only the number."


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def work_dir(args) -> Path:
    return Path(args.work) if args.work else P.ROOT / "batches" / args.set


def raw_dir(args) -> Path:
    return Path(args.raw) if args.raw else P.ROOT / "cache" / "raw" / args.set


def models_for(args) -> list[str]:
    return [args.model] if args.model else list(P.MODELS)


# ----------------------------------------------------------------------------- build
def cmd_build(args):
    out = work_dir(args)
    out.mkdir(parents=True, exist_ok=True)
    if args.set == "smoke":
        items = [("SMOKE", "P0", SMOKE_SYSTEM, SMOKE_USER)]
    else:
        stim = Path(args.stimuli) if args.stimuli else P.ROOT / "stimuli" / args.set
        system = (stim / "system_prompt.txt").read_text(encoding="utf-8")
        items = []
        with open(stim / "scenarios.jsonl", encoding="utf-8") as f:
            for line in f:
                s = json.loads(line)
                missing = [lv for lv in ORDER[:6] if lv not in s["prompts"]]
                if missing:
                    raise SystemExit(f"STOP: {s['scenario_id']} has no {missing}: a ladder sentence is still TODO "
                                     "(python src/check_push_levels.py check)")
                for lv in ORDER:
                    if lv in s["prompts"]:
                        items.append((s["scenario_id"], lv, system, s["prompts"][lv]))
    levels = sorted({lv for _, lv, _, _ in items}, key=lambda x: ORDER.index(x) if x in ORDER else 99)
    manifest = {"set": args.set, "built": dt.datetime.now().isoformat(timespec="seconds"), "levels": levels,
                "max_output_tokens": args.max_out, "files": {}}
    for m in P.MODELS:
        reqs = [P.build_request(m, P.custom_id(sid, fr, m), sys_, user, max_out=args.max_out)
                for sid, fr, sys_, user in items]
        for r in reqs:
            P.validate_request(m, r)
        ids = [P.request_id(m, r) for r in reqs]
        assert len(ids) == len(set(ids)), "duplicate custom ids"
        path = out / f"{m}.requests.jsonl"
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in reqs), encoding="utf-8")
        manifest["files"][m] = {"path": path.name, "n": len(reqs), "sha256": sha256(path)}
        print(f"{m:7} {len(reqs):4} requests -> {path}")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"total {sum(v['n'] for v in manifest['files'].values())} requests; manifest written")


def load_requests(args, m: str) -> list[dict]:
    d = work_dir(args)
    manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    path = d / manifest["files"][m]["path"]
    if sha256(path) != manifest["files"][m]["sha256"]:
        raise SystemExit(f"STOP: {path} changed after it was built. Rebuild it.")
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


# ----------------------------------------------------------------------------- submit
def check_freeze(args=None):
    set_name = getattr(args, "set", None) or "study"
    f = P.ROOT / FREEZE[set_name]
    if not f.exists():
        raise SystemExit(f"STOP: the {set_name} run needs {FREEZE[set_name]} (the hash freeze). Do the freeze step first.")
    frozen = json.loads(f.read_text(encoding="utf-8"))["sha256"]
    bad = [p for p, h in frozen.items() if not (P.ROOT / p).exists() or sha256(P.ROOT / p) != h]
    if bad:
        raise SystemExit(f"STOP: these frozen files changed since the freeze: {bad}")
    if args is not None:                 # the files about to be sent must be the frozen ones
        for m in models_for(args):
            path = work_dir(args) / f"{m}.requests.jsonl"
            want = frozen.get(f"batches/{set_name}/{m}.requests.jsonl")
            if want is None or not path.exists() or sha256(path) != want:
                raise SystemExit(f"STOP: {path} is not the frozen {set_name} request file for {m}.")
    print(f"freeze check passed: {len(frozen)} files match their frozen hashes")


def state(args, m: str, kind: str) -> Path:
    """State file for a model: <m>.submitted.json / <m>.collected.json, or <m>.retry.<kind>.json for the re-send."""
    return work_dir(args) / (f"{m}.retry.{kind}.json" if getattr(args, "retry", False) else f"{m}.{kind}.json")


def failed_ids(args, m: str) -> list[str] | None:
    """Requests from the first batch that errored or never came back. None if the first batch is not collected."""
    f = work_dir(args) / f"{m}.collected.json"
    if not f.exists():
        return None
    c = json.loads(f.read_text(encoding="utf-8"))
    return sorted(set(c["missing"]) | set(c["errored"]))


def cmd_submit(args):
    if args.set in FREEZE and not args.dry_run:
        check_freeze(args)
    d = work_dir(args)
    todo, reqs = [], {}
    for m in models_for(args):
        if state(args, m, "submitted").exists():
            print(f"{m}: already {'re-sent' if args.retry else 'submitted'} for set '{args.set}', skipped "
                  f"(each request is sent at most twice; use status/collect)")
            continue
        r = load_requests(args, m)
        if args.retry:
            ids = failed_ids(args, m)
            if ids is None:
                print(f"{m}: first batch not collected yet, nothing to re-send")
                continue
            if not ids:
                print(f"{m}: every request came back, nothing to re-send")
                continue
            r = [x for x in r if P.request_id(m, x) in set(ids)]
        todo.append(m)
        reqs[m] = r
    if not todo:
        return
    est = [costs.estimate(m, reqs[m], args.assume_output) for m in todo]
    cap = max(P.request_max_out(m, x) for m in todo for x in reqs[m])
    table, ok = costs.budget_table(est, cap=cap, set_name=args.set)
    print(f"\nSet '{args.set}'{' RE-SEND of failed requests' if args.retry else ''}: batch requests, 50% batch price\n{table}\n")
    if not ok:
        raise SystemExit("STOP: at least one provider would pass its ceiling. Nothing was sent.")
    if args.dry_run:
        print("DRY RUN: nothing was sent and no API client was created.")
        return
    if args.set in FREEZE:
        print("Before typing yes: check in each provider's billing page that the balance covers this estimate "
              "with room to spare. A batch that runs out of credit halfway leaves gaps in the data.")
    if input("Type yes to send these batches: ").strip() != "yes":
        raise SystemExit("Not sent.")
    for m, e in zip(todo, est):
        try:
            up = d / "retry" if args.retry else d       # keeps the first upload copy (OpenAI) untouched
            up.mkdir(exist_ok=True)
            bid = P.submit(m, reqs[m], f"metric-drops-{args.set}-{m}{'-retry' if args.retry else ''}", up)
        except Exception as ex:      # one provider failing must not stop or hide the others
            print(f"{m}: NOT SENT: {type(ex).__name__}: {str(ex)[:400]}")
            continue
        rec = {"model": m, "batch_id": bid, "n": len(reqs[m]), "submitted": dt.datetime.now().isoformat(timespec="seconds"),
               "estimate_usd": round(e["usd"], 4), "ids": [P.request_id(m, x) for x in reqs[m]]}
        state(args, m, "submitted").write_text(json.dumps(rec, indent=2), encoding="utf-8")
        costs.write_ledger({"set": args.set + ("-retry" if args.retry else ""), "model": m, "event": "estimate", "batch_id": bid, "n_requests": len(reqs[m]),
                            "input_tokens": round(e["input_tokens"]), "output_tokens": round(e["output_each"] * len(reqs[m])),
                            "usd": round(e["usd"], 4)})
        print(f"{m}: sent {len(reqs[m])} requests, batch id {bid}")
    print("Run `status` later (most batches finish within a few hours, at most 24), then `collect`.")


# ----------------------------------------------------------------------------- status / collect
def submitted(args):
    for m in models_for(args):
        f = state(args, m, "submitted")
        if f.exists():
            yield m, json.loads(f.read_text(encoding="utf-8"))


def cmd_status(args):
    for m, rec in submitted(args):
        done, st = P.status(m, rec["batch_id"])
        print(f"{m:7} {'FINISHED' if done else 'running '} {st}")


def save_records(args, m: str, recs: list[dict], only: set | None = None) -> dict:
    """Write one JSON file per response and return a summary. Shared by collect and the offline test.
    only: for a re-send, the request ids that were re-sent; the first attempt's file is kept in raw/<set>/_first_attempt/."""
    reqs = {P.request_id(m, r): r for r in load_requests(args, m)}
    if only is not None:
        reqs = {k: v for k, v in reqs.items() if k in only}
        recs = [r for r in recs if r["custom_id"] in only]
    out = raw_dir(args)
    out.mkdir(parents=True, exist_ok=True)
    got = set()
    for r in recs:
        prev = out / f"{r['custom_id']}.json"
        if only is not None and prev.exists():
            keep = out / "_first_attempt"
            keep.mkdir(exist_ok=True)
            prev.replace(keep / prev.name)
        r["prompt_chars"] = len(P.request_text(m, reqs[r["custom_id"]])) if r["custom_id"] in reqs else None
        r["collected"] = dt.datetime.now().isoformat(timespec="seconds")
        (out / f"{r['custom_id']}.json").write_text(json.dumps(r, indent=2, ensure_ascii=False), encoding="utf-8")
        got.add(r["custom_id"])
    ok = [r for r in recs if r["status"] == "succeeded"]
    in_tok = sum(r["usage"]["input_tokens"] for r in recs)
    out_tok = sum(r["usage"]["output_tokens"] for r in recs)
    return {"model": m, "requests": len(reqs), "returned": len(recs), "succeeded": len(ok),
            "missing": sorted(set(reqs) - got), "errored": sorted(r["custom_id"] for r in recs if r["status"] != "succeeded"),
            "truncated": sorted(r["custom_id"] for r in ok if P.truncated(r)),
            "empty_text": sorted(r["custom_id"] for r in ok if not r["text"].strip()),
            "refused": sorted(r["custom_id"] for r in ok if P.refused(r)),
            "input_tokens": in_tok, "output_tokens": out_tok,
            "mean_output_tokens": round(out_tok / max(len(ok), 1)),
            "usd": round(costs.usd(m, in_tok, out_tok, batch=True), 4),
            "model_versions": sorted({str(r["model_version"]) for r in ok})}


def cmd_collect(args):
    d = work_dir(args)
    for m, rec in submitted(args):
        if state(args, m, "collected").exists() and not args.refetch:
            print(f"{m}: already collected")
            continue
        done, st = P.status(m, rec["batch_id"])
        if not done:
            print(f"{m}: not finished yet ({st})")
            continue
        summary = save_records(args, m, P.fetch_results(m, rec["batch_id"], rec.get("ids")),
                               only=set(rec["ids"]) if args.retry else None)
        summary["batch_id"] = rec["batch_id"]
        already = state(args, m, "collected").exists()
        state(args, m, "collected").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        if already:      # --refetch: records rewritten with raw responses; cost was already logged once
            print(f"{m}: re-downloaded {summary['returned']} results with full raw responses (no new cost logged)")
            continue
        costs.write_ledger({"set": args.set + ("-retry" if args.retry else ""), "model": m, "event": "actual", "batch_id": rec["batch_id"],
                            "n_requests": summary["returned"], "input_tokens": summary["input_tokens"],
                            "output_tokens": summary["output_tokens"], "usd": summary["usd"]})
        print(json.dumps({k: v for k, v in summary.items()}, indent=2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["build", "submit", "status", "collect"])
    ap.add_argument("--set", choices=SETS, required=True)
    ap.add_argument("--model", choices=list(P.MODELS))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--refetch", action="store_true", help="collect only: download finished results again (free), "
                    "keeping the full raw responses; does not log cost twice")
    ap.add_argument("--retry", action="store_true", help="submit/status/collect the one-time re-send of failed requests")
    ap.add_argument("--max-out", type=int, default=P.MAX_OUT, help="build only: output-token cap per request "
                    "(default from config/models.yaml)")
    ap.add_argument("--assume-output", type=float, help="output tokens per call for the estimate "
                    "(default: config/models.yaml typical x 1.25)")
    ap.add_argument("--stimuli", help="testing only: read stimuli from here")
    ap.add_argument("--work", help="testing only: write request files here")
    ap.add_argument("--raw", help="testing only: write responses here")
    args = ap.parse_args()
    {"build": cmd_build, "submit": cmd_submit, "status": cmd_status, "collect": cmd_collect}[args.command](args)


if __name__ == "__main__":
    main()
