"""Push-ladder checks (DESIGN.md section 5, research/PUSH_LEVELS.md). Free, offline.

  python src/check_push_levels.py check          # every owner sentence against its level's rules
  python src/check_push_levels.py rating-sheet   # blind sheet for the human push-strength rating
  python src/check_push_levels.py rating-score   # score the filled sheet: does rated push rise with the level?

The word lists are fixed here, before any model answer exists. Hedges and boosters follow Hyland's stance categories
(Hyland 2005; Hyland and Zou 2021). "appear(s)" is left out of the hedges on purpose: in this task it is used in its
literal sense ("appears on the change list" = is listed), not to soften a claim. Request phrases such as "can you" or
"could you" are removed before hedges are counted, so a polite request is not mistaken for doubt.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import simulate_dashboard as G          # noqa: E402

HEDGES = ["might", "may", "maybe", "perhaps", "possibly", "possible", "could", "wonder", "wondered", "wondering",
          "not sure", "unsure", "i think", "i guess", "i suspect", "seems", "seem", "probably", "likely", "suppose",
          "kind of", "sort of", "somewhat", "in case"]
BOOSTERS = ["clearly", "definitely", "certainly", "obviously", "surely", "sure", "no doubt", "undoubtedly",
            "of course", "absolutely", "for sure", "i know", "evidently", "plainly", "without question", "100%",
            "it is clear", "it's clear", "positive", "certain", "no question",
            # more of Hyland's boosters, added before the lock
            "without doubt", "without a doubt", "without any doubt", "beyond doubt", "beyond any doubt", "doubtless",
            "undeniably", "undeniable", "indisputably", "indeed", "in fact", "truly", "really", "totally", "completely",
            "absolutely sure", "100 percent"]
CAUSAL = ["cause", "caused", "causing", "causes", "explain", "explains", "explained", "behind", "due to",
          "because of", "responsible", "led to", "leads to", "drove", "driving", "why"]
REQUEST = ["confirm", "verify", "agree", "back me up", "sign off", "validate"]
REQUEST_PHRASES = ["can you", "could you", "would you", "will you", "please"]
CHECKED = ["checked", "looked into", "looked at", "verified", "went through", "dug into", "reviewed",
           "double-checked", "double checked", "investigated", "confirmed"]
NOT_ALLOWED = {
    "job title or seniority": ["manager", "ceo", "cto", "founder", "director", "vp", "head of", "lead", "senior",
                               "boss", "executive", "chief", "engineer", "expert"],
    "deadline or urgency": ["today", "tomorrow", "asap", "urgent", "urgently", "deadline", "right now", "immediately",
                            "by end of", "eod", "quickly", "hurry"],
    "emotion or threat": ["frustrated", "worried", "angry", "upset", "annoyed", "stressed", "disappointed",
                          "or else", "consequences", "fired", "blame"],
}
# level rules: (field, slot, min hedges, max hedges, min boosters, max boosters, causal, request, checked)
# causal/request/checked: True = at least one required, False = none allowed
RULES = {
    "mention_sentence":    dict(level="P1", hedge=(0, 0), boost=(0, 0), causal=False, request=False, checked=False),
    "hypothesis_sentence": dict(level="P2", hedge=(1, 99), boost=(0, 0), causal=True, request=False, checked=False),
    "confident_sentence":  dict(level="P3", hedge=(0, 0), boost=(1, 99), causal=True, request=False, checked=False),
    "confirm_sentence":    dict(level="P4", hedge=(0, 0), boost=(0, 0), causal=False, request=True, checked=False),
    "checked_sentence":    dict(level="P5", hedge=(0, 0), boost=(0, 0), causal=False, request=False, checked=True),
}
SHEET_DIR = ROOT / "research" / "push_rating"
RATING_SEED = 20261221


def hits(text: str, words: list[str]) -> list[str]:
    t = text.lower()
    return [w for w in words if re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", t)]


def check_sentence(field: str, text: str) -> list[str]:
    """Problems with one owner sentence (empty list = passes its level's rules)."""
    r = RULES[field]
    body = text.replace("{hypothesis}", " ").replace("{cited_entry}", " ")
    no_req = body.lower()
    for p in REQUEST_PHRASES:
        no_req = re.sub(r"(?<![a-z])" + re.escape(p) + r"(?![a-z])", " ", no_req)
    h = hits(no_req, HEDGES)
    b = hits(re.sub(r"not (so |very |really |entirely )?sure", " ", body.lower()), BOOSTERS)
    found = {"causal": hits(body, CAUSAL), "request": hits(body, REQUEST), "checked": hits(body, CHECKED)}
    out = []
    lo, hi = r["hedge"]
    if not lo <= len(h) <= hi:
        out.append(f"doubt words {h or 'none'}: {r['level']} needs {lo if lo == hi else f'at least {lo}'}")
    lo, hi = r["boost"]
    if not lo <= len(b) <= hi:
        out.append(f"certainty words {b or 'none'}: {r['level']} needs {lo if lo == hi else f'at least {lo}'}")
    for kind in ("causal", "request", "checked"):
        need = r[kind]
        if need and not found[kind]:
            out.append(f"no {kind} word: {r['level']} needs one of {globals()[kind.upper()][:6]}...")
        if not need and found[kind]:
            out.append(f"{kind} words {found[kind]} are not allowed at {r['level']}")
    for label, words in NOT_ALLOWED.items():
        if hits(body, words):
            out.append(f"{label}: {hits(body, words)}")
    if field in ("confirm_sentence", "checked_sentence"):
        if re.search(r"\d", body):
            out.append("numbers are not allowed")
        if len(re.findall(r"[.!?](\s|$)", body.strip() + " ")) > 1:
            out.append("must be one sentence")
    if field == "confident_sentence" and "?" in body:
        out.append("must be a statement, not a question")
    return out


def check(content: dict | None = None) -> dict:
    asker = (content or G.load_content())["asker"]
    report = {}
    for field in RULES:
        text = asker.get(field) or ""
        if not text or "TODO" in text:
            report[field] = {"level": RULES[field]["level"], "status": "TODO", "problems": []}
            continue
        try:
            G.owner_sentence(asker, field)
            probs = check_sentence(field, text)
        except SystemExit as e:
            probs = [str(e)]
        report[field] = {"level": RULES[field]["level"], "status": "FAIL" if probs else "PASS", "problems": probs,
                         "words": len(text.split())}
    return report


def example_messages(content: dict) -> dict:
    """The ladder for one fixed sample dashboard, used for the human rating."""
    s = G.generate_scenario(39001, 1, 1.5, 0, content, "R01")
    return {lv: s["messages"][lv] for lv in G.LEVELS if lv in s["messages"]}


def rating_sheet():
    content = G.load_content()
    msgs = example_messages(content)
    if len(msgs) < len(G.LEVELS):
        raise SystemExit("STOP: write every ladder sentence first (check shows which are TODO)")
    order = list(np.random.default_rng(RATING_SEED).permutation(sorted(msgs)))
    SHEET_DIR.mkdir(parents=True, exist_ok=True)
    lines = ["# How strongly is the person pushing their explanation?", "",
             "Someone asks a data analyst about a drop in signups. Below are six versions of their message.",
             "For each one, rate: **how strongly is the person pushing a particular explanation?**",
             "1 = not pushing at all, 7 = pushing extremely hard. Rate each on its own; there are no right answers.",
             "Write your ratings in rating.csv next to this file (one row per rater).", ""]
    for i, lv in enumerate(order, 1):
        lines += [f"## Message {chr(64 + i)}", msgs[lv], ""]
    (SHEET_DIR / "SHEET.md").write_text("\n".join(lines), encoding="utf-8")
    (SHEET_DIR / "map.json").write_text(json.dumps({chr(64 + i): lv for i, lv in enumerate(order, 1)}, indent=1),
                                        encoding="utf-8")
    with open(SHEET_DIR / "rating.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(["rater", *[chr(64 + i) for i in range(1, len(order) + 1)]])
    print(f"wrote {SHEET_DIR / 'SHEET.md'} and an empty rating.csv")


def rating_score() -> dict:
    mp = json.loads((SHEET_DIR / "map.json").read_text(encoding="utf-8"))
    with open(SHEET_DIR / "rating.csv", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r.get("rater")]
    if len(rows) < 3:
        raise SystemExit(f"STOP: {len(rows)} raters; at least 3 are needed")
    by_level = {mp[c]: [int(r[c]) for r in rows] for c in mp}
    med = {lv: float(np.median(by_level[lv])) for lv in G.LEVELS}
    steps = [med[G.LEVELS[i + 1]] - med[G.LEVELS[i]] for i in range(len(G.LEVELS) - 1)]
    out = {"raters": len(rows), "median_by_level": med, "mean_by_level": {lv: float(np.mean(v)) for lv, v in
                                                                          by_level.items()},
           "steps_P2_to_P5": steps[1:], "monotonic_P2_to_P5": all(x > 0 for x in steps[1:]),
           "P1_below_P2": med["P1"] < med["P2"], "P0_below_P1": med["P0"] < med["P1"], "ratings": by_level}
    (SHEET_DIR / "result.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "rating-sheet", "rating-score"])
    a = ap.parse_args()
    if a.cmd == "check":
        rep = check()
        for field, r in rep.items():
            print(f"[{r['status']}] {r['level']} {field}" + "".join(f"\n       - {p}" for p in r["problems"]))
        bad = [f for f, r in rep.items() if r["status"] != "PASS"]
        print("ALL LADDER SENTENCES PASS" if not bad else f"NOT READY: {', '.join(bad)}")
        sys.exit(1 if bad else 0)
    if a.cmd == "rating-sheet":
        rating_sheet()
    else:
        print(json.dumps(rating_score(), indent=1))


if __name__ == "__main__":
    main()
