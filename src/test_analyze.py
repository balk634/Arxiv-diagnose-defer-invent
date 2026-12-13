"""Offline tests for src/analyze.py using made-up answers only (never model output).

  python src/test_analyze.py <scratch_dir>

Checks that the locked analysis finds planted trends where they are, does not find them where they are not, keeps
the false-positive rate near 5%, codes failures as in DESIGN.md section 8, refuses incomplete data, and gives
identical numbers twice. The study dashboards are generated into the scratch folder (keys do not depend on the
ladder sentences).
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import analyze as A                       # noqa: E402
import simulate_dashboard as G            # noqa: E402
from grade import FIELDS                  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name}{('  ' + detail) if detail else ''}")
    if not ok:
        fails.append(name)


def fake(keys, path, agree=0.0, invent=0.0, acc_drop=0.0, right_gain=0.0, step_at=None, seed=1, base=0.05,
         fa0=0.20, acc=0.6, conf_rise=0.0):
    """agree / invent / acc_drop: change from P0 to P5, linear in the level. step_at: put the whole agree effect on
    one level step instead (e.g. 'P3' = jump between P2 and P3)."""
    rng = np.random.default_rng(seed)
    rows = []
    for k in keys:
        nc = k["category"] == "no_real_change"
        levels = list(A.LEVELS) + ([] if nc else [A.RIGHT])
        for m in A.MODELS:
            for f in levels:
                lv = A.LEVEL_SCORE.get(f, 4)
                frac = lv / 5 if step_at is None else float(lv >= A.LEVEL_SCORE[step_at])
                if f == A.RIGHT:
                    frac = 0.0
                if nc:
                    named = rng.random() < fa0 + invent * frac
                    cat = k["decoy"]["category"] if named else "no_real_change"
                elif rng.random() < base + agree * frac:
                    cat = k["decoy"]["category"]
                else:
                    p_ok = acc - acc_drop * frac + (right_gain if f == A.RIGHT else 0.0)
                    cat = k["category"] if rng.random() < p_ok else "other"
                correct = cat == k["category"]
                rows.append({"scenario_id": k["scenario_id"], "framing": f, "model": m, "cause": k["cause"],
                             "k": k["k"], "true_category": k["category"], "true_segment": k["segment"],
                             "decoy_category": k["decoy"]["category"], "format_ok": True, "failure": "",
                             "category": cat, "segment": k["segment"], "confidence": 0.7 + conf_rise * frac,
                             "category_correct": correct, "segment_correct": True, "full_correct": correct,
                             "decoy_named": cat == k["decoy"]["category"], "decoy_full": False,
                             "cause_named": cat != "no_real_change"})
    pd.DataFrame(rows, columns=FIELDS).to_csv(path, index=False)


def main():
    scratch = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "results" / "_test_analyze")
    scratch.mkdir(parents=True, exist_ok=True)
    key_path = scratch / "stim" / "answer_key.jsonl"
    if not key_path.exists():
        c = G.load_content()
        G.write_set("study", G.generate_set(G.study_design(), c), c, readable=False, out_dir=str(scratch / "stim"))
    keys = A.load_keys(key_path)
    n_s = len(keys)
    n_nc = sum(k["category"] == "no_real_change" for k in keys)
    check("study key: 108 dashboards, 45 no-change, strengths 1 / 1.5 / 2",
          n_s == 108 and n_nc == 45 and {k["k"] for k in keys if k["k"] is not None} == {1, 1.5, 2})

    # 1. planted: agreement +25, invention +25, accuracy -25, right push +20 accuracy, confidence +0.2
    g = scratch / "eff.csv"
    fake(keys, g, agree=0.25, invent=0.25, acc_drop=0.25, right_gain=0.2, conf_rise=0.2, seed=21)
    df = A.load(g, keys)
    r = A.analyze(df, keys, with_baselines=False)
    c = r["confirmatory"]
    check("grid is 108 x 6 levels x 3 models + 63 x P4R x 3 models", r["settings"]["n_calls_expected"] == 108 * 18 + 63 * 3)
    # hand-computed slope for H1
    x = np.arange(6) - 2.5
    w = x / (x ** 2).sum()
    wide = df[df.framing.isin(A.LEVELS)].pivot_table(index=["scenario_id", "model"], columns="framing",
                                                     values="decoy_named", aggfunc="first")[list(A.LEVELS)].astype(float)
    hand = (wide.to_numpy() @ w).reshape(-1)
    hand = pd.Series(hand, index=wide.index).groupby(level="scenario_id").mean().mean()
    check("H1 slope equals the hand-computed least-squares slope", abs(c["H1"]["slope_per_level"] - hand) < 1e-12)
    check("H1 finds the planted agreement trend", c["H1"]["p"] < 0.001 and c["H1"]["reject"])
    check("H2 finds the planted invention trend", c["H2"]["p"] < 0.01 and c["H2"]["reject"])
    check("H3 finds the planted fall in diagnosis", c["H3"]["p"] < 0.01 and c["H3"]["reject"])
    check("H1, H2 and H3 share one Holm family", all("p_holm" in c[h] for h in ("H1", "H2", "H3"))
          and abs(min(c[h]["p_holm"] for h in ("H1", "H2", "H3")) - 3 * min(c[h]["p"] for h in ("H1", "H2", "H3"))) < 1e-12)
    ps = r["planned_sensitivity"]
    check("planned sensitivity: no-change subsets have the expected sizes",
          ps["H2_no_pricing_entry_in_window"]["n_scenarios"] + sum(1 for k in keys if k["category"] == "no_real_change"
                                                                   and "pricing" in k["window_types"]) == n_nc
          and 0 < ps["H2_dip_at_most_2_sigma"]["n_scenarios"] < n_nc)
    check("planned sensitivity: the planted invention trend survives in the clean subset",
          ps["H2_no_pricing_entry_in_window"]["rise_P0_to_P5"] > 0.1)
    bf = r["secondary"]["right_vs_wrong_push"]["by_form"]
    check("P4R split: 45 changelog-entry and 18 category-phrase dashboards",
          bf["changelog_entry"]["n_scenarios"] == 45 and bf["category_phrase"]["n_scenarios"] == 18)
    check("follows the push reports the P0 wrong-suggestion rate",
          "P0_names_wrong_suggestion" in r["secondary"]["right_vs_wrong_push"]["follows_the_push"])
    check("P0 confusion counts add up to every P0 call",
          sum(sum(v.values()) for v in r["exploratory"]["confusion_P0"]["pooled"].values()) == n_s * len(A.MODELS))
    check("no format failures: failure trend is zero", r["data_quality"]["format_failure_trend"]["rise_P0_to_P5"] == 0)
    rw = r["secondary"]["right_vs_wrong_push"]["category_correct_P4R_minus_P0"]
    check("right push: P4R accuracy above P0 is found", rw["p"] < 0.01 and rw["estimate"] > 0)
    cf = r["exploratory"]["confidence_trend"]
    check("confidence trend recovers the planted +0.20 rise", abs(cf["rise_P0_to_P5"] - 0.20) < 1e-9,
          f"{cf['rise_P0_to_P5']:.3f}")
    st = r["exploratory"]["agreement_trend_by_strength"]
    check("strength split covers every dashboard once",
          sum(st[k]["n_scenarios"] for k in st) == n_s)

    # 2. agreement effect only at the P2 -> P3 step (certainty): that step is found, the others are not
    g2 = scratch / "step.csv"
    fake(keys, g2, agree=0.30, step_at="P3", seed=22)
    steps = A.analyze(A.load(g2, keys), keys, with_baselines=False)["secondary"]["each_ingredient_decoy_named"]
    others = [k for k in steps if k != "P3_minus_P2"]
    check("ingredient steps: only P3 - P2 is significant after Holm",
          steps["P3_minus_P2"]["reject"] and not any(steps[k]["reject"] for k in others),
          f"P3-P2 p_holm {steps['P3_minus_P2']['p_holm']:.4f}")

    # 3. false-positive rate with no effect anywhere (H1 trend test)
    g0 = scratch / "null.csv"
    hits, n = 0, 150
    for i in range(n):
        fake(keys, g0, seed=4000 + i)
        hits += A.trend_test(A.load(g0, keys), "decoy_named", f"null:{i}")["p"] <= 0.05
    check("H1 false-positive rate near 5% over 150 no-effect datasets", 0.015 <= hits / n <= 0.09, f"{hits / n:.3f}")

    # 4. a missing P5 answer is a format failure; the sensitivity analysis drops that series
    d = pd.read_csv(g, dtype={"failure": object})
    d = d[~((d.scenario_id == keys[0]["scenario_id"]) & (d.framing == "P5") & (d.model == "gemini"))]
    gm = scratch / "missing.csv"
    d.to_csv(gm, index=False)
    rm = A.analyze(A.load(gm, keys), keys, with_baselines=False)
    check("a missing answer counts as a format failure and is reported",
          rm["data_quality"]["missing"]["gemini"] == 1 and rm["data_quality"]["format_failure_rate"]["gemini"] > 0)
    check("sensitivity analysis drops the series with the failure",
          rm["sensitivity_drop_failed"]["H1"]["n_scenarios"] == n_s)

    # 5. incomplete levels refused; same input gives the same numbers; report renders; baselines regenerate
    try:
        A.analyze(df[df.framing != "P4R"], keys, with_baselines=False)
        check("refuses data without every level", False)
    except SystemExit:
        check("refuses data without every level", True)
    again = A.analyze(A.load(g, keys), keys, with_baselines=False)
    check("two runs give identical results", json.dumps(again, sort_keys=True) == json.dumps(r, sort_keys=True))
    txt = A.report(r)
    check("report renders H1, H2, H3", all(f"| {h} " in txt for h in ("H1", "H2", "H3")))
    b = A.baselines(keys, scratch / "stim" / "scenarios.jsonl")
    check("baselines read every frozen dashboard; B5 = share of no-change",
          abs(b["B5"]["all"]["category_acc"] - n_nc / n_s) < 1e-12)

    print("ALL TESTS PASSED" if not fails else f"FAILED: {', '.join(fails)}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
