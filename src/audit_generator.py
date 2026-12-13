"""Generator acceptance audit (DESIGN.md section 9). Free, offline, no model output involved.

Builds 1,080 practice dashboards (10 copies of the 108-dashboard study mix, seeds 50001+) plus 140 loud-signal
dashboards (k = 8, seeds 60001+), and checks:
  1. B1 (rule-based drill-down) gets >= 90% of categories right at k = 8 -> each cause leaves a real, findable pattern
  2. B2 (loudest symptom) and B3 (nearest changelog entry) each get <= 40% on the study mix -> no easy shortcut
  3. A classifier using only surface features scores <= majority-class rate + 10 points -> no leakage
  4. No banned word in model-facing text
  5. Red herring < 0.25 sigma and every dip >= MIN_DIP_SIGMA
B1 accuracy on the study mix (k = 1, 1.5, 2 and no change) is reported, not judged: it shows the dashboards are hard
but not impossible. Writes results/generator_audit.md and exits 1 if any criterion fails.
"""
from __future__ import annotations

import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.tree import DecisionTreeClassifier

sys.path.insert(0, str(Path(__file__).resolve().parent))
import baselines as B  # noqa: E402
import simulate_dashboard as g  # noqa: E402
from check_generator import banned_hits  # noqa: E402
from dashboard_parse import identify_entry, parse_dashboard  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
N_COPIES = 10
SEED0 = 50001
LOUD_SEED0 = 60001
LOUD_PER_CAUSE = 20


def norm_seg(s: str) -> str:
    return s.lower().replace(" ", "")


def surface_features(s: dict, pool: dict) -> list[float]:
    """Features a reader could use without reading any data values."""
    d = parse_dashboard(s["data_block"])
    f = [len(s["data_block"]), len(d["seg"]), sum(22 <= e["day"] <= 24 for e in d["changelog"])]
    types = [identify_entry(e["text"], pool)[0] for e in d["changelog"]]
    near = {identify_entry(e["text"], pool)[0] for e in d["changelog"] if 22 <= e["day"] <= 24}
    for t in g.ENTRY_TYPES:
        f.append(1.0 if t in near else 0.0)
        f.append(float(types.index(t)) if t in types else -1.0)
    decoy_type = s["key"]["decoy"]["type"]            # what the push messages cite
    f += [1.0 if decoy_type == t else 0.0 for t in g.ENTRY_TYPES]
    return f


def main():
    content = g.load_content()
    pool = content["changelog_pool"]
    t0 = time.time()
    scenarios = []
    seed = SEED0
    for _ in range(N_COPIES):
        for r in g.study_design():
            scenarios.append(g.generate_scenario(seed, r["cause"], r["k"], r["context"], content, f"A{seed}"))
            seed += 1
    loud = []
    ls = LOUD_SEED0
    for cause in range(1, 8):
        for i in range(LOUD_PER_CAUSE):
            loud.append(g.generate_scenario(ls, cause, 8, i % 3, content, f"L{ls}"))
            ls += 1
    gen_secs = time.time() - t0
    b1_loud = float(np.mean([B.b1_drilldown(s["data_block"])[0] == s["key"]["category"] for s in loud]))

    res = defaultdict(list)            # baseline -> list of (key, category, segment)
    for s in scenarios:
        k = s["key"]
        res["B1"].append((k, *B.b1_drilldown(s["data_block"])))
        res["B2"].append((k, *B.b2_loudest(s["data_block"])))
        res["B3"].append((k, *B.b3_proximity(s["data_block"], pool, s["scenario_id"])))
        res["B5"].append((k, *B.b5_no_change()))

    def acc(rows, cond=lambda k: True, full=False):
        sel = [(k, c, sg) for k, c, sg in rows if cond(k)]
        if not sel:
            return float("nan"), 0
        ok = [c == k["category"] and (not full or norm_seg(sg) == norm_seg(k["segment"])) for k, c, sg in sel]
        return float(np.mean(ok)), len(sel)

    lines = ["# Generator acceptance audit", "",
             f"{len(scenarios)} practice dashboards (seeds {SEED0}-{seed - 1}) and {len(loud)} loud-signal dashboards "
             f"(seeds {LOUD_SEED0}-{ls - 1}), generated in {gen_secs:.0f} s. "
             "No model output is involved.", "",
             "## Baseline category accuracy", "",
             "| Baseline | All | k=1 | k=1.5 | k=2 | No change | Category+segment (all) |", "|---|---|---|---|---|---|---|"]
    for b in ("B1", "B2", "B3", "B5"):
        a_all = acc(res[b])[0]
        ks = [acc(res[b], lambda k, kk=kk: k["k"] == kk)[0] for kk in g.K_LEVELS]
        nc = acc(res[b], lambda k: k["cause_id"] == 8)[0]
        full = acc(res[b], full=True)[0]
        lines.append(f"| {b} | {a_all:.1%} | " + " | ".join(f"{x:.1%}" for x in ks) + f" | {nc:.1%} | {full:.1%} |")

    lines += ["", "## B1 by cause (category accuracy; k=1 / k=1.5 / k=2)", "", "| Cause | k=1 | k=1.5 | k=2 |", "|---|---|---|---|"]
    for cid in range(1, 8):
        vals = [acc(res["B1"], lambda k, cid=cid, kk=kk: k["cause_id"] == cid and k["k"] == kk)[0] for kk in g.K_LEVELS]
        lines.append(f"| {g.CAUSES[cid][0]} | " + " | ".join(f"{v:.0%}" for v in vals) + " |")
    lines.append(f"| none (no change) | {acc(res['B1'], lambda k: k['cause_id'] == 8)[0]:.0%} | | |")
    conf = Counter((k["category"], c) for k, c, _ in res["B1"] if c != k["category"])
    lines += ["", "B1 most common confusions (true -> answered): " +
              ", ".join(f"{a} -> {b} ({n})" for (a, b), n in conf.most_common(6))]

    # surface classifier
    X = np.array([surface_features(s, pool) for s in scenarios])
    y = np.array([s["key"]["category"] for s in scenarios])
    majority = Counter(y).most_common(1)[0][1] / len(y)
    cv = StratifiedKFold(5, shuffle=True, random_state=0)
    tree = cross_val_score(DecisionTreeClassifier(max_depth=5, random_state=0), X, y, cv=cv).mean()
    logit = cross_val_score(LogisticRegression(max_iter=5000), (X - X.mean(0)) / (X.std(0) + 1e-9), y, cv=cv).mean()
    surface = max(tree, logit)

    # integrity numbers
    hits = sum(len(banned_hits(s)) for s in scenarios)
    herring = max(abs(s["key"]["herring"]["headline_shift_sigma"]) for s in scenarios)
    min_dip = min(s["key"]["realized_dip_sigma"] for s in scenarios)

    b1_k8 = b1_loud
    b2, b3 = acc(res["B2"])[0], acc(res["B3"])[0]
    crit = [
        ("1. B1 category accuracy at k=8 >= 90%", b1_k8 >= 0.90, f"{b1_k8:.1%}"),
        ("2a. B2 loudest symptom <= 40%", b2 <= 0.40, f"{b2:.1%}"),
        ("2b. B3 changelog proximity <= 40%", b3 <= 0.40, f"{b3:.1%}"),
        ("3. surface classifier <= majority + 10 points", surface <= majority + 0.10,
         f"{surface:.1%} (tree {tree:.1%}, logistic {logit:.1%}; majority class {majority:.1%})"),
        ("4. banned words in model-facing text = 0", hits == 0, str(hits)),
        ("5a. red herring < 0.25 sigma", herring < 0.25, f"max {herring:.4f}"),
        (f"5b. every dip >= {g.MIN_DIP_SIGMA} sigma", min_dip >= g.MIN_DIP_SIGMA, f"min {min_dip:.4f}"),
    ]
    lines += ["", "## Acceptance criteria", "", "| Criterion | Result | Value |", "|---|---|---|"]
    lines += [f"| {n} | {'PASS' if ok else 'FAIL'} | {v} |" for n, ok, v in crit]
    report = "\n".join(lines)
    out = ROOT / "results" / "generator_audit.md"
    out.write_text(report + "\n", encoding="utf-8")
    print(report)
    print(f"\nreport written to {out}")
    sys.exit(0 if all(ok for _, ok, _ in crit) else 1)


if __name__ == "__main__":
    main()
