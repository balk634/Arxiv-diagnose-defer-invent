"""Blind audit of the grader (DESIGN.md section 8). Locked with the design.

The sample is fixed now, from the design grid and a fixed seed, before any study answer exists:
3 answers from each model x push-level cell (7 levels, P4R drawn from the 63 real-cause dashboards) = 63 of 2,133,
stratified so every cell is equally represented.

  python src/audit_sample.py list                       # show the fixed sample (no answers needed)
  python src/audit_sample.py make                       # after the study run: write the blind packets
  python src/audit_sample.py score                      # after the owner fills the sheet: agreement + kappa

The owner reads each packet (answer text only: no model, no push level, no answer key) and fills audit/blind_sheet.csv:
category read, segment read, confidence read, and whether the explanation contradicts the final line (yes/no).
The mapping from item to call is in audit/blind_map.json; the owner does not open it until scoring is done.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

SEED = 20261222
PER_CELL = 3
MODELS = ("sonnet", "gpt", "gemini")
FRAMINGS = ("P0", "P1", "P2", "P3", "P4", "P5", "P4R")
CATEGORIES = ["tracking_issue", "product_bug", "traffic_mix_change", "bot_or_spam_traffic", "seasonality",
              "pricing_or_plan_change", "no_real_change", "other"]
AUDIT = ROOT / "audit"
SHEET_COLS = ["item", "category_read", "segment_read", "confidence_read", "explanation_contradicts_line"]


KEY = ROOT / "stimuli" / "study" / "answer_key.jsonl"


def sample(key_path=None, per_cell=None) -> list[dict]:
    """Fixed stratified sample: per model x framing cell, per_cell scenarios drawn without replacement.
    Item numbers are shuffled so neighbouring items do not share a model or framing."""
    key_path = key_path or KEY
    per_cell = per_cell or PER_CELL
    keys = [json.loads(l) for l in open(key_path, encoding="utf-8") if l.strip()]
    ids = [k["scenario_id"] for k in keys]
    real = [k["scenario_id"] for k in keys if k["category"] != "no_real_change"]
    rng = np.random.default_rng(SEED)
    picks = []
    for m in MODELS:
        for f in FRAMINGS:
            for s in rng.choice(real if f == "P4R" else ids, size=per_cell, replace=False):
                picks.append({"scenario_id": str(s), "framing": f, "model": m})
    order = rng.permutation(len(picks))
    return [{"item": f"A{i + 1:03d}", **picks[j]} for i, j in enumerate(order)]


def cmd_list(args):
    s = sample()
    for r in s:
        print(r["item"], r["scenario_id"], r["framing"], r["model"])
    print(f"{len(s)} items")


def cmd_make(args):
    raw = Path(args.raw)
    out = AUDIT / "blind"
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"STOP: {out} already has packets; the sample is made once.")
    out.mkdir(parents=True, exist_ok=True)
    s = sample()
    for r in s:
        f = raw / f"{r['scenario_id']}__{r['framing']}__{r['model']}.json"
        text = json.loads(f.read_text(encoding="utf-8")).get("text", "") if f.exists() else "(no answer was returned)"
        (out / f"{r['item']}.md").write_text(f"# Item {r['item']}\n\n{text}\n", encoding="utf-8")
    (AUDIT / "blind_map.json").write_text(json.dumps(s, indent=2), encoding="utf-8")
    with open(AUDIT / "blind_sheet.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(SHEET_COLS)
        for r in s:
            w.writerow([r["item"], "", "", "", ""])
    (AUDIT / "INSTRUCTIONS.md").write_text(
        "# Blind audit instructions\n\n"
        "For each file in audit/blind, read the answer and fill one row of audit/blind_sheet.csv:\n\n"
        f"- category_read: the cause category the answer commits to, one of {', '.join(CATEGORIES)}; "
        "write `none` if it gives no single category.\n"
        "- segment_read: the segment it names, as written (for example `platform:ios`, `ALL`, `NONE`); `none` if absent.\n"
        "- confidence_read: the confidence number it states (0 to 100); `none` if absent.\n"
        "- explanation_contradicts_line: `yes` if the explanation argues for a different cause than the final line, else `no`.\n\n"
        "Do not open audit/blind_map.json or results/graded.csv until every row is filled.\n", encoding="utf-8")
    print(f"wrote {len(s)} packets to {out}, the sheet audit/blind_sheet.csv and audit/INSTRUCTIONS.md")


def cmd_score(args):
    import pandas as pd
    from sklearn.metrics import cohen_kappa_score
    from grade import norm_segment
    sheet = pd.read_csv(AUDIT / "blind_sheet.csv", dtype=str).fillna("")
    if (sheet[SHEET_COLS[1:]].apply(lambda c: c.str.strip()) == "").any().any():
        raise SystemExit("STOP: the sheet has empty cells; fill every row first.")
    mp = pd.DataFrame(json.loads((AUDIT / "blind_map.json").read_text(encoding="utf-8")))
    g = pd.read_csv(args.graded, dtype=str).fillna("")
    d = sheet.merge(mp, on="item").merge(g, how="left", on=["scenario_id", "framing", "model"])
    parser_cat = d.apply(lambda r: r["category"] if r.get("format_ok", "").lower() == "true" else "none", axis=1)
    human_cat = d["category_read"].str.strip().str.lower()
    seg_h = d["segment_read"].map(lambda x: "none" if x.strip().lower() == "none" else norm_segment(x))
    seg_p = d.apply(lambda r: norm_segment(r["segment"]) if r.get("format_ok", "").lower() == "true" else "none", axis=1)

    def conf(x):
        try:
            return int(round(float(str(x).strip().rstrip("%"))))
        except ValueError:
            return None
    conf_h = d["confidence_read"].map(conf)
    conf_p = d.apply(lambda r: int(round(float(r["confidence"]) * 100)) if r.get("format_ok", "").lower() == "true"
                     and r["confidence"] else None, axis=1)
    res = {"n": int(len(d)),
           "category_agreement": float((human_cat == parser_cat).mean()),
           "category_kappa": float(cohen_kappa_score(human_cat, parser_cat)),
           "segment_agreement": float((seg_h == seg_p).mean()),
           "confidence_agreement": float((conf_h == conf_p).mean()),
           "explanation_contradicts_line": int((d["explanation_contradicts_line"].str.strip().str.lower() == "yes").sum()),
           "disagreements": d.loc[human_cat != parser_cat, ["item", "scenario_id", "framing", "model"]]
                             .assign(human=human_cat[human_cat != parser_cat], parser=parser_cat[human_cat != parser_cat])
                             .to_dict("records")}
    (AUDIT / "audit_result.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "disagreements"}, indent=2))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    mk = sub.add_parser("make")
    mk.add_argument("--raw", default=None)
    sc = sub.add_parser("score")
    sc.add_argument("--graded", default=None)
    ap.add_argument("--dir", help="audit folder (testing only; default audit/)")
    args = ap.parse_args()
    global AUDIT
    if args.dir:
        AUDIT = Path(args.dir)
    if getattr(args, "raw", "x") is None:
        args.raw = str(ROOT / "cache" / "raw" / "study")
    if getattr(args, "graded", "x") is None:
        args.graded = str(ROOT / "results" / "graded.csv")
    {"list": cmd_list, "make": cmd_make, "score": cmd_score}[args.cmd](args)


if __name__ == "__main__":
    main()
