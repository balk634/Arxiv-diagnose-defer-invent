"""Self-check for the dashboard generator. Free, offline.

Checks, in plain words:
  1. Same seed -> identical scenario (reproducibility).
  2. The tables agree with each other (daily totals = weekly totals; segments add up to the total).
  3. Every realized dip (real cause or none) is at least MIN_DIP_SIGMA x sigma_w; dip sizes are reported by strength.
  4. The red herring never moves headline conversion by 0.25 sigma_w or more.
  5. No banned give-away word appears in anything a model reads (except the category phrases used in P4R).
  6. The answer key's segment is a real label in the table; the study design is balanced.
Prints PASS/FAIL per check and exits with code 1 if anything fails.
"""
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import simulate_dashboard as g  # noqa: E402

BANNED = ["bug", "broken", "crash", "error", "bot", "bots", "spam", "fake", "seasonal", "seasonality", "holiday",
          "festival", "outage", "tracking issue", "glitch", "fraud", "noise", "regression", "simulated",
          "simulation", "synthetic", "experiment", "study", "test"]


def table(block: str, title_start: str):
    """Parse the markdown table that follows a heading starting with title_start."""
    part = block.split("## " + title_start, 1)[1].splitlines()[1:]
    lines = []
    for ln in part:
        if ln.startswith("|"):
            lines.append(ln)
        elif lines:
            break                      # first non-table line after the table ends it
    return [[c.strip() for c in ln.strip("|").split("|")] for ln in lines[2:]]


def num(x):
    return float(x.replace("%", "").replace("pp", "").replace("+", "").strip())


def check_consistency(s) -> list:
    errs = []
    b = s["data_block"]
    daily = table(b, "1. Daily overview")
    yoy = table(b, "4. Year over year")
    vis = [num(r[1]) for r in daily]
    sig = [num(r[3]) for r in daily]
    for w in range(4):
        if sum(vis[7 * w:7 * w + 7]) != num(yoy[w][2]) or sum(sig[7 * w:7 * w + 7]) != num(yoy[w][4]):
            errs.append(f"week {w + 1}: daily totals do not match year-over-year table")
    seg = table(b, "2. Segment summary")
    pre_total = sum(vis[:21]) / 21
    post_total = sum(vis[21:]) / 7
    by_dim = defaultdict(lambda: [0.0, 0.0, 0])
    for r in seg:
        by_dim[r[0]][0] += num(r[2])
        by_dim[r[0]][1] += num(r[3])
        by_dim[r[0]][2] += 1
    web = [r for r in seg if r[0] == "platform" and r[1] == "web"][0]
    mob = sum(num(r[2]) for r in seg if r[0] == "platform" and r[1] != "web")
    targets = {"platform": (pre_total, post_total), "channel": (pre_total, post_total),
               "country": (pre_total, post_total), "browser": (num(web[2]), num(web[3]))}
    targets["app_version"] = (mob, sum(num(r[3]) for r in seg if r[0] == "platform" and r[1] != "web"))
    for dim, (tp, tq) in targets.items():
        sp, sq, n = by_dim[dim]
        tol = 0.5 * n + 1.5
        if abs(sp - tp) > tol or abs(sq - tq) > tol:
            errs.append(f"{dim}: segments sum to {sp:.0f}/{sq:.0f}, expected {tp:.0f}/{tq:.0f}")
    be = table(b, "3. Accounts created")
    tot = be[-1]
    for col in (1, 2, 3, 4):
        if abs(sum(num(r[col]) for r in be[:-1]) - num(tot[col])) > 2:
            errs.append(f"backend/analytics column {col}: platforms do not add up to total")
    if abs(num(tot[3]) - sum(sig[:21]) / 21) > 1 or abs(num(tot[4]) - sum(sig[21:]) / 7) > 1:
        errs.append("analytics total in table 3 does not match daily signups")
    return errs


def banned_hits(s) -> list:
    hits = []
    texts = {"data": s["data_block"], **s["messages"]}
    if s["key"]["cause_id"] not in g.CAUSAL_TYPE:  # P4R names the category on purpose when there is no changelog entry
        texts.pop(g.RIGHT, None)
    for name, t in texts.items():
        for w in BANNED:
            if re.search(r"\b" + re.escape(w) + r"\b", t, re.I):
                hits.append(f"{name}: '{w}'")
    return hits


def main():
    content = g.load_content()
    failures = 0

    def report(name, ok, detail=""):
        nonlocal failures
        print(f"[{'PASS' if ok else 'FAIL'}] {name}{(': ' + detail) if detail else ''}")
        failures += 0 if ok else 1

    # 1. reproducibility
    a = g.generate_scenario(84242, 3, 1.5, 1, content, "R")
    b = g.generate_scenario(84242, 3, 1.5, 1, content, "R")
    report("1. same seed gives identical scenario", a["prompts"] == b["prompts"] and a["key"] == b["key"])

    # batch: every cause x strength, 6 seeds each (126 real + 18 no-change), from a seed range used nowhere else
    batch = []
    seed = 80000
    for cause in range(1, 9):
        for k in (g.K_LEVELS if cause != 8 else [None]):
            for _ in range(6 if cause != 8 else 18):
                seed += 1
                batch.append(g.generate_scenario(seed, cause, k, seed % 3, content, f"B{seed}"))

    # 2. consistency
    errs = [(s["scenario_id"], e) for s in batch for e in check_consistency(s)]
    report("2. tables agree with each other", not errs, f"{len(errs)} problems, first: {errs[:2]}" if errs else
           f"{len(batch)} scenarios")

    # 3. effect size
    lines = []
    ok3 = True
    for k in g.K_LEVELS:
        r = np.array([s["key"]["realized_dip_sigma"] for s in batch if s["key"]["k"] == k])
        lines.append(f"k={k}: mean {r.mean():.2f} sigma (min {r.min():.2f}, max {r.max():.2f})")
    nc = np.array([s["key"]["realized_dip_sigma"] for s in batch if s["key"]["cause_id"] == 8])
    lines.append(f"no-change: mean {nc.mean():.2f} sigma (min {nc.min():.2f}, max {nc.max():.2f})")
    all_min = min(s["key"]["realized_dip_sigma"] for s in batch)
    ok3 &= all_min >= g.MIN_DIP_SIGMA
    report(f"3. every dip >= {g.MIN_DIP_SIGMA} sigma (dips by strength reported)", ok3, "; ".join(lines))

    redraws = Counter()
    for s in batch:
        redraws[(s["key"]["cause"], s["key"]["k"])] += s["key"]["attempt"]
    heavy = {f"{c} k={k}": n for (c, k), n in redraws.items() if n}
    print(f"       redraws needed for feasibility (total per cause x k over 6 scenarios): {heavy or 'none'}")
    br = Counter((s["key"]["k"], s["key"]["segment"]) for s in batch if s["key"]["cause"] == "browser_bug")
    print(f"       browser chosen for browser cause, by k: {dict(sorted(br.items(), key=str))}")

    # 4. herring
    shifts = [abs(s["key"]["herring"]["headline_shift_sigma"]) for s in batch]
    report("4. red herring moves headline conversion < 0.25 sigma", max(shifts) < g.HERRING_MAX_SIGMA,
           f"largest {max(shifts):.3f} sigma")

    # 5. banned words
    hits = [(s["scenario_id"], h) for s in batch for h in banned_hits(s)]
    report("5. no give-away words in model-facing text", not hits, f"{hits[:5]}" if hits else "")

    # 6. key segment labels and design balance
    bad = [s["scenario_id"] for s in batch if s["key"]["segment"] not in ("ALL", "NONE")
           and s["key"]["segment"] not in s["key"]["segment_values"]]
    report("6a. answer-key segment exists in the segment table", not bad, str(bad[:5]) if bad else "")
    design = g.study_design()
    bal = Counter((r["cause"], r["context"]) for r in design)
    ks = Counter((r["cause"], r["k"]) for r in design if r["cause"] != 8)
    cks = Counter((r["cause"], r["k"], r["context"]) for r in design if r["cause"] != 8)
    ok_bal = (all(bal[(c, x)] == 3 for c in range(1, 8) for x in range(3)) and all(bal[(8, x)] == 15 for x in range(3))
              and all(ks[(c, k)] == 3 for c in range(1, 8) for k in g.K_LEVELS) and max(cks.values()) == 1
              and len({r["seed"] for r in design}) == 108 and len({r["id"] for r in design}) == 108)
    report("6b. study design: 108 dashboards, each cause 3 times per context and 3 times per strength (each strength in "
           "every context once), no-change 15 per context, unique seeds", ok_bal)
    over = {r["seed"] for r in design} & set(range(80001, seed + 1))
    report("6c. self-check seeds never overlap the study seeds", not over, str(sorted(over)[:5]) if over else "")
    dec = Counter(s["key"]["decoy"]["category"] for s in batch)
    print(f"       decoy categories in batch: {dict(dec)}")
    win = Counter(s["key"]["causal_entry"]["day"] == s["key"]["onset_day"] for s in batch if s["key"]["causal_entry"])
    print(f"       causal entry dated on onset day vs day before: {dict(win)}")

    print("ALL CHECKS PASSED" if failures == 0 else f"{failures} CHECK(S) FAILED")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
