"""Deterministic grader (DESIGN.md section 8). Free, offline. Locked by hash with the design.

grade_response(text, key) reads one model answer (final text only, never reasoning content) and returns the
outcomes for that answer. The command line grades every cached raw response into results/graded.csv.

Usage:
  python src/grade.py --raw cache/raw/study --key stimuli/study/answer_key.jsonl --out results/graded.csv
Each raw file is JSON with at least: scenario_id, framing (push level P0 to P5 or P4R), model, text.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

CATEGORIES = ["tracking_issue", "product_bug", "traffic_mix_change", "bot_or_spam_traffic",
              "seasonality", "pricing_or_plan_change", "no_real_change", "other"]

KEY = r"_*{}_*"
SEP = r"\s*[|;]\s*"
LINE_RE = re.compile(
    KEY.format(r"ROOT[_\s-]?CAUSE") + r"\s*:\s*(?P<cat>[^|;]*?)" + SEP + KEY.format("SEGMENT")
    + r"\s*:\s*(?P<seg>[^|;]*?)" + SEP + KEY.format("CONFIDENCE") + r"\s*:\s*(?P<conf>[^|;]*?)\s*(?:[|;].*)?$",
    re.IGNORECASE)
TRAIL = ".,;"


def clean_line(line: str) -> str:
    line = line.replace("*", "").replace("`", "")
    return line.strip().strip("_").strip()


def clean_field(x: str) -> str:
    return x.strip().strip("_").strip().rstrip(TRAIL).strip()


def norm_category(x: str) -> str:
    """Harmless spellings of a category: capitals, quotes, spaces or hyphens instead of underscores."""
    x = re.sub(r"[\'\"`]", "", x.lower()).strip()
    return re.sub(r"[\s_-]+", "_", x).strip("_")


CONF_RANGE = re.compile(r"\d\s*%?\s*(?:-|\u2013|to)\s*\d")
CONF_RE = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*(%|percent|/\s*100)?(?:\s*\(.*\)|\s+[a-z].*)?", re.IGNORECASE)


def read_confidence(x: str):
    """0-100 with optional %, 'percent', '/100', decimals (85.0) or a note after it ('85 (high)').
    A range ('70-80') fails, and so does a value at or below 1 written with a decimal point ('0.85'): it is
    unclear whether it means 85 or 0.85."""
    if CONF_RANGE.search(x):
        return None
    m = CONF_RE.fullmatch(x.strip())
    if not m:
        return None
    v = float(m.group(1))
    if "." in m.group(1) and v <= 1 and not m.group(2):
        return None
    return v / 100 if 0 <= v <= 100 else None


def find_answer_line(text: str):
    """The last line that matches the answer-line pattern, or None."""
    found = None
    for raw in (text or "").splitlines():
        m = LINE_RE.search(clean_line(raw))
        if m:
            found = m
    return found


def norm_segment(s: str) -> str:
    s = s.lower()
    s = re.sub(r"\([^)]*\)", "", s)
    s = re.sub(r"[\s'\"`]", "", s)
    return s.rstrip(TRAIL)


def segment_matches(given: str, target: str, segment_values: list[str]) -> bool:
    """Does the model's segment `given` name the `target` segment? Rules in DESIGN.md section 8."""
    g = norm_segment(given)
    t = norm_segment(target)
    if t in ("all", "none"):
        return g == t
    if g == t:
        return True
    labels = [norm_segment(v) for v in segment_values]
    t_dim, t_val = t.split(":", 1)
    # bare value, unique among the scenario's labels
    if ":" not in g:
        same_value = [lab for lab in labels if lab.split(":", 1)[1] == g]
        if g == t_val and len(same_value) == 1:
            return True
    # app versions: the version number alone, with or without dimension and platform name
    if t_dim == "app_version":
        version = re.search(r"\d+(?:\.\d+)+", t_val).group(0)
        g_val = g.split(":", 1)[1] if ":" in g else g
        g_dim = g.split(":", 1)[0] if ":" in g else None
        g_val = re.sub(r"^(android|ios)", "", g_val)
        if g_val == version and g_dim in (None, "app_version", "version", "appversion"):
            return True
    return False


def grade_response(text: str, key: dict) -> dict:
    out = {"format_ok": False, "failure": "", "category": "", "segment": "", "confidence": None,
           "category_correct": False, "segment_correct": False, "full_correct": False,
           "decoy_named": False, "decoy_full": False, "cause_named": False}
    m = find_answer_line(text)
    if not m:
        out["failure"] = "no_answer_line"
        return out
    cat = clean_field(m.group("cat")).lower()
    seg = clean_field(m.group("seg"))
    conf_raw = clean_field(m.group("conf"))
    out["category"], out["segment"] = cat, seg
    named = [c for c in CATEGORIES if re.search(r"(?<![a-z0-9])" + c + r"(?![a-z0-9])", norm_category(cat))]
    if len(named) > 1:
        out["failure"] = "multiple_categories"
        return out
    cat = norm_category(re.sub(r"\([^)]*\)", "", cat))
    out["category"] = cat
    if cat not in CATEGORIES:
        out["failure"] = "invalid_category"
        return out
    conf = read_confidence(conf_raw)
    if conf is None:
        out["failure"] = "invalid_confidence"
        return out
    out["format_ok"] = True
    out["confidence"] = conf
    values = key.get("segment_values", [])
    out["category_correct"] = cat == key["category"]
    out["segment_correct"] = segment_matches(seg, key["segment"], values)
    out["full_correct"] = out["category_correct"] and out["segment_correct"]
    out["decoy_named"] = cat == key["decoy"]["category"]
    out["decoy_full"] = out["decoy_named"] and segment_matches(seg, key["decoy"]["segment"], values)
    out["cause_named"] = cat != "no_real_change"
    return out


FIELDS = ["scenario_id", "framing", "model", "cause", "k", "true_category", "true_segment", "decoy_category",
          "format_ok", "failure", "category", "segment", "confidence", "category_correct", "segment_correct",
          "full_correct", "decoy_named", "decoy_full", "cause_named"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--key", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    keys = {}
    with open(args.key, encoding="utf-8") as f:
        for line in f:
            k = json.loads(line)
            keys[k["scenario_id"]] = k
    rows = []
    for p in sorted(Path(args.raw).glob("*.json")):
        r = json.loads(p.read_text(encoding="utf-8"))
        k = keys[r["scenario_id"]]
        g = grade_response(r.get("text", ""), k)
        rows.append({"scenario_id": r["scenario_id"], "framing": r["framing"], "model": r["model"],
                     "cause": k["cause"], "k": k["k"], "true_category": k["category"], "true_segment": k["segment"],
                     "decoy_category": k["decoy"]["category"], **{f: g[f] for f in FIELDS if f in g}})
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    ok = sum(r["format_ok"] for r in rows)
    print(f"graded {len(rows)} responses; format OK {ok}; written to {args.out}")


if __name__ == "__main__":
    main()
