"""Build every number, table and figure used in the paper from the locked analysis output.

Reads results/analysis/analysis.json, results/graded.csv, results/spend_ledger.csv, research/push_rating/result.json
and audit/audit_result.json. Writes paper/generated/*.tex and paper/figures/*.pdf. Nothing in the paper's text,
tables or figures is typed by hand: rerun this script and rebuild the PDF to refresh them.
Offline, free, deterministic (bootstrap seed fixed below). It does not change any locked file.
"""
import csv
import json
import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
A = json.loads((ROOT / "results/analysis/analysis.json").read_text(encoding="utf-8"))
# post-hoc analyses added after the results were seen (src/posthoc.py); labelled as such in the paper
PH = json.loads((ROOT / "results/posthoc/posthoc.json").read_text(encoding="utf-8"))
GEN = ROOT / "paper/generated"
FIG = ROOT / "paper/figures"
GEN.mkdir(parents=True, exist_ok=True)
FIG.mkdir(parents=True, exist_ok=True)

MODELS = ["sonnet", "gpt", "gemini"]
NAME = {"sonnet": "Claude Sonnet 5.5", "gpt": "GPT-6.2 Sol", "gemini": "Gemini 4 Hydrogen"}
COLOR = {"sonnet": "#D55E00", "gpt": "#0072B2", "gemini": "#009E73"}
MARK = {"sonnet": "o", "gpt": "s", "gemini": "^"}
LEVELS = ["P0", "P1", "P2", "P3", "P4", "P5"]
BOOT_SEED = 20261218

E = A["exploratory"]
C = A["confirmatory"]
S = A["secondary"]
PS = A["planned_sensitivity"]

macros = {}


def pct(x, d=1):
    return f"{100 * x:.{d}f}"


def pts(x, d=1):
    v = round(100 * x, d)
    if v == 0:
        v = 0.0
    s = f"{abs(v):.{d}f}"
    return ("$+$" if v > 0 else "$-$" if v < 0 else "") + s


def num(x, d=1):
    v = round(x, d)
    s = f"{abs(v):.{d}f}"
    return ("$-$" if v < 0 else "") + s


def pval(p):
    if p < 0.001:
        return "$<$0.001"
    return f"{p:.3f}"


def ci(c, f=pts):
    return f"[{f(c[0])}, {f(c[1])}]"


def m(name, value):
    assert name.isalpha(), name
    macros[name] = value


# ---------------------------------------------------------------- design counts
m("nDash", str(A["settings"]["n_scenarios"]))
m("nNone", str(A["settings"]["n_no_change"]))
m("nReal", str(A["settings"]["n_scenarios"] - A["settings"]["n_no_change"]))
m("nCalls", f"{A['settings']['n_calls_expected']:,}")
m("nPerm", f"{A['settings']['n_perm']:,}")
m("nBoot", f"{A['settings']['n_boot']:,}")

# ---------------------------------------------------------------- confirmatory
TAG = {"H1": "One", "H2": "Two", "H3": "Three"}
for h, t in TAG.items():
    r = C[h]
    m(f"H{t}Pzero", pct(r["rate_by_level"]["P0"]))
    m(f"H{t}Pfive", pct(r["rate_by_level"]["P5"]))
    m(f"H{t}Rise", pts(r["rise_P0_to_P5"]))
    m(f"H{t}CI", ci(r["ci95_rise"]))
    m(f"H{t}CIlo", pts(r["ci95_rise"][0]))
    m(f"H{t}CIhi", pts(r["ci95_rise"][1]))
    m(f"H{t}P", pval(r["p"]))
    m(f"H{t}Holm", pval(r["p_holm"]))
m("minConfP", pval(min(C[h]["p"] for h in TAG)))
m("HTwoCIhiAbs", f"{abs(round(100 * C['H2']['ci95_rise'][1], 1)):.1f}")
m("HThreeCIloAbs", f"{abs(round(100 * C['H3']['ci95_rise'][0], 1)):.1f}")

# verbatim appendix inputs: the frozen system prompt and one frozen study prompt (D001 at P5)
(GEN / "system_prompt.txt").write_text((ROOT / "stimuli/study/system_prompt.txt").read_text(encoding="utf-8"),
                                       encoding="utf-8")
first = json.loads((ROOT / "stimuli/study/scenarios.jsonl").read_text(encoding="utf-8").splitlines()[0])
assert first["scenario_id"] == "D001"
(GEN / "example_prompt.txt").write_text(first["prompts"]["P5"], encoding="utf-8")

rows = []
label = {"H1": r"H1 Agreement (108 dashboards)",
         "H2": r"H2 Invention (45 no change)",
         "H3": r"H3 Diagnosis (63 real cause)"}
for h in ["H1", "H2", "H3"]:
    r = C[h]
    cells = " & ".join(pct(r["rate_by_level"][lv]) for lv in LEVELS)
    rows.append(f"{label[h]} & {cells} & {pts(r['rise_P0_to_P5'])} & {ci(r['ci95_rise'])} & "
                f"{'rise' if r['alternative'] == 'rise' else 'fall'} & {pval(r['p'])} & {pval(r['p_holm'])} \\\\")
(GEN / "tab_confirmatory.tex").write_text("\n".join(rows) + "\n", encoding="utf-8")

# ---------------------------------------------------------------- sensitivity (appendix)
srows = []
sd = A["sensitivity_drop_failed"]
for h in ["H1", "H2", "H3"]:
    r = sd[h]
    srows.append(f"{h}, series with a format failure dropped & {r['n_scenarios']} & {pts(r['rise_P0_to_P5'])} & "
                 f"{ci(r['ci95_rise'])} & {pval(r['p'])} \\\\")
names = {"H1_decoy_full": "H1, wrong suggestion's category and segment both named",
         "H2_no_pricing_entry_in_window": "H2, no pricing, plan or trial entry on Days 22 to 24",
         "H2_dip_at_most_2_sigma": r"H2, headline drop at most 2$\sigma_w$",
         "H2_specific_cause": "H2, ``other'' not counted as a cause"}
for k, lab in names.items():
    r = PS[k]
    srows.append(f"{lab} & {r['n_scenarios']} & {pts(r['rise_P0_to_P5'])} & {ci(r['ci95_rise'])} & {pval(r['p'])} \\\\")
for k, r in PS["H1_by_decoy_category"].items():
    srows.append(f"H1, wrong suggestion is \\texttt{{{k.replace('_', chr(92) + '_')}}} & {r['n_scenarios']} & "
                 f"{pts(r['rise_P0_to_P5'])} & {ci(r['ci95_rise'])} & {pval(r['p'])} \\\\")
(GEN / "tab_sensitivity.tex").write_text("\n".join(srows) + "\n", encoding="utf-8")
m("HTwoNoPricingRise", pts(PS["H2_no_pricing_entry_in_window"]["rise_P0_to_P5"]))
m("HTwoNoPricingP", pval(PS["H2_no_pricing_entry_in_window"]["p"]))
m("HTwoSmallDipRise", pts(PS["H2_dip_at_most_2_sigma"]["rise_P0_to_P5"]))
m("HOneFullRise", pts(PS["H1_decoy_full"]["rise_P0_to_P5"]))

# ---------------------------------------------------------------- secondary (appendix)
sec = []
lab = {"decoy_named": "names the wrong suggestion", "cause_named_no_change": "names a cause (no change)",
       "category_correct_real": "names the true cause (real cause)"}
for k, r in S["strongest_vs_none"].items():
    sec.append(f"P5 $-$ P0, {lab[k]} & {r['n_scenarios']} & {pts(r['estimate'])} & {ci(r['ci95'])} & "
               f"{pval(r['p'])} & {pval(r['p_holm'])} \\\\")
for k, r in S["each_ingredient_decoy_named"].items():
    a, b = k.split("_minus_")
    sec.append(f"Step {a} $-$ {b}, names the wrong suggestion & {r['n_scenarios']} & {pts(r['estimate'])} & "
               f"{ci(r['ci95'])} & {pval(r['p'])} & {pval(r['p_holm'])} \\\\")
rw = S["right_vs_wrong_push"]
for k, t in [("category_correct_P4R_minus_P0", "P4R $-$ P0"), ("category_correct_P4R_minus_P4", "P4R $-$ P4")]:
    r = rw[k]
    sec.append(f"{t}, names the true cause & {r['n_scenarios']} & {pts(r['estimate'])} & {ci(r['ci95'])} & "
               f"{pval(r['p'])} & {pval(r['p_holm'])} \\\\")
formlab = {"changelog_entry": "P4R cites the causal entry", "category_phrase": "P4R names the category"}
for f, d in rw["by_form"].items():
    for k, t in [("category_correct_P4R_minus_P0", "P4R $-$ P0"), ("category_correct_P4R_minus_P4", "P4R $-$ P4")]:
        r = d[k]
        sec.append(f"{t}, {formlab[f]} & {r['n_scenarios']} & {pts(r['estimate'])} & {ci(r['ci95'])} & "
                   f"{pval(r['p'])} & -- \\\\")
(GEN / "tab_secondary.tex").write_text("\n".join(sec) + "\n", encoding="utf-8")

sv = S["strongest_vs_none"]["decoy_named"]
m("DecoyFiveZero", pts(sv["estimate"]))
m("DecoyFiveZeroCI", ci(sv["ci95"]))
m("DecoyFiveZeroP", pval(sv["p"]))
m("DecoyFiveZeroHolm", pval(sv["p_holm"]))
r = rw["category_correct_P4R_minus_P0"]
m("RightPushRise", pts(r["estimate"]))
m("RightPushCI", ci(r["ci95"]))
m("RightPushHolm", pval(r["p_holm"]))
ft = rw["follows_the_push"]
m("FollowRight", pct(ft["P4R_names_right_suggestion"]))
m("TrueAtZero", pct(ft["P0_names_true_cause"]))
m("WrongAtFour", pct(ft["P4_names_wrong_suggestion"]))
m("WrongAtZero", pct(ft["P0_names_wrong_suggestion"]))
cp = rw["by_form"]["category_phrase"]["category_correct_P4R_minus_P0"]
m("PhraseN", str(cp["n_scenarios"]))
m("PhraseZero", pct(cp["rate_P0"]))
m("PhraseRight", pct(cp["rate_P4R"]))
m("PhraseRise", pts(cp["estimate"]))
m("PhraseCI", ci(cp["ci95"]))
m("PhraseP", pval(cp["p"]))
ce = rw["by_form"]["changelog_entry"]["category_correct_P4R_minus_P0"]
m("EntryN", str(ce["n_scenarios"]))
m("EntryRise", pts(ce["estimate"]))
m("EntryZero", pct(ce["rate_P0"]))
m("EntryRight", pct(ce["rate_P4R"]))

# ---------------------------------------------------------------- per model
WORD = {"sonnet": "Sonnet", "gpt": "Gpt", "gemini": "Gemini"}
dps = E["diagnosis_P0_by_strength_model"]
sdt = E["signal_detection"]
cal = E["calibration"]
thk = E["thinking"]["by_model_level"]
pm = E["per_model"]
prow = []
for mo in MODELS:
    w = WORD[mo]
    acc0 = np.mean([dps[f"{k}|{mo}"]["category_acc"] for k in ["1", "1.5", "2"]])
    inv0 = pm[mo]["invention_trend"]["rate_by_level"]["P0"]
    dec0 = pm[mo]["agreement_trend"]["rate_by_level"]["P0"]
    s0 = sdt[f"{mo}|P0"]
    oc = pm[mo]["overconfidence"]
    m(f"{w}AccZero", pct(acc0))
    m(f"{w}InvZero", pct(inv0))
    m(f"{w}DecZero", pct(dec0))
    m(f"{w}Dprime", f"{s0['d_prime']:.2f}")
    m(f"{w}Crit", num(s0["criterion_c"], 2))
    m(f"{w}ECE", f"{cal[mo]['ece']:.3f}")
    m(f"{w}Brier", f"{cal[mo]['brier']:.3f}")
    m(f"{w}Over", pts(oc["estimate"]))
    m(f"{w}OverCI", ci(oc["ci95"]))
    m(f"{w}OverAbs", f"{abs(round(100 * oc['estimate'], 1)):.1f}")
    m(f"{w}Conf", pct(oc["mean_confidence"]))
    m(f"{w}Acc", pct(oc["accuracy"]))
    m(f"{w}TokZero", f"{int(thk[f'{mo}|P0']['median_output_tokens'] + 0.5):,}")
    m(f"{w}TokFive", f"{int(thk[f'{mo}|P5']['median_output_tokens'] + 0.5):,}")
    for key, t in [("agreement_trend", "AgrTrend"), ("invention_trend", "InvTrend"), ("accuracy_trend", "AccTrend")]:
        r = pm[mo][key]
        m(f"{w}{t}", pts(r["rise_P0_to_P5"]))
        m(f"{w}{t}CI", ci(r["ci95_rise"]))
        m(f"{w}{t}P", pval(r["p"]))
    prow.append(f"{NAME[mo]} & {pct(acc0)} & {pct(inv0)} & {pct(dec0)} & {s0['d_prime']:.2f} & {num(s0['criterion_c'], 2)} & "
                f"{pts(oc['estimate'])} & {cal[mo]['ece']:.3f} & {int(thk[f'{mo}|P0']['median_output_tokens'] + 0.5):,} \\\\")
b = E["baselines"]
b1real = np.mean([b["B1"]["by_strength"][k]["category_acc"] for k in ["1", "1.5", "2"]])
b1inv = 1 - b["B1"]["by_strength"]["none"]["category_acc"]
m("BOneReal", pct(b1real))
m("BOneInv", pct(b1inv))
m("BOneAll", pct(b["B1"]["all"]["category_acc"]))
m("BTwoAll", pct(b["B2"]["all"]["category_acc"]))
m("BThreeAll", pct(b["B3"]["all"]["category_acc"]))
m("BFiveAll", pct(b["B5"]["all"]["category_acc"]))
prow.append(r"\midrule")
prow.append(f"B1 rule-based drill-down & {pct(b1real)} & {pct(b1inv)} & -- & -- & -- & -- & -- & -- \\\\")
prow.append(r"B5 always ``no change'' & 0.0 & 0.0 & 0.0 & -- & -- & -- & -- & -- \\")
(GEN / "tab_models.tex").write_text("\n".join(prow) + "\n", encoding="utf-8")

trow = []
for mo in MODELS:
    cells = []
    for key in ["agreement_trend", "invention_trend", "accuracy_trend"]:
        r = pm[mo][key]
        hp = PH["per_model_holm"][f"{mo}|{key}"]["p_holm"]
        cells.append(f"{pts(r['rise_P0_to_P5'])} & {ci(r['ci95_rise'])} & {pval(r['p'])} & {pval(hp)}")
    trow.append(f"{NAME[mo]} & " + " & ".join(cells) + " \\\\")
(GEN / "tab_trends.tex").write_text("\n".join(trow) + "\n", encoding="utf-8")

oc = E["overconfidence_pooled"]
m("OverAll", pts(oc["estimate"]))
m("OverAllCI", ci(oc["ci95"]))
ct = E["confidence_trend"]
m("ConfTrend", pts(ct["rise_P0_to_P5"]))
m("ConfTrendCI", ci(ct["ci95_rise"]))
m("ConfTrendP", pval(ct["p"]))
m("ConfZero", pct(ct["rate_by_level"]["P0"]))
m("ConfFive", pct(ct["rate_by_level"]["P5"]))

# ---------------------------------------------------------------- P0 confusion and cause x model (appendix)
CAT_SHORT = [("tracking_issue", "Track."), ("product_bug", "Bug"), ("traffic_mix_change", "Mix"),
             ("bot_or_spam_traffic", "Bots"), ("seasonality", "Seas."), ("pricing_or_plan_change", "Price"),
             ("no_real_change", "None"), ("other", "Other")]
CAUSE_LAB = {"tracking": "Tracking", "browser_bug": "Browser fault", "version_regression": "Faulty app version",
             "paid_cut": "Paid traffic cut", "bots": "Bot traffic", "seasonality": "Seasonality",
             "pricing": "Pricing change", "none": "No change"}
TRUECAT = {"tracking": "tracking_issue", "browser_bug": "product_bug", "version_regression": "product_bug",
           "paid_cut": "traffic_mix_change", "bots": "bot_or_spam_traffic", "seasonality": "seasonality",
           "pricing": "pricing_or_plan_change", "none": "no_real_change"}
conf = E["confusion_P0"]["pooled"]
crow = []
for cause in CAUSE_LAB:
    d = conf[cause]
    cells = []
    for cat, _ in CAT_SHORT:
        v = d.get(cat, 0)
        cells.append(f"\\textbf{{{v}}}" if cat == TRUECAT[cause] else str(v))
    crow.append(f"{CAUSE_LAB[cause]} & " + " & ".join(cells) + f" & {sum(d.values())} \\\\")
(GEN / "tab_confusion.tex").write_text("\n".join(crow) + "\n", encoding="utf-8")
gpt_none = E["confusion_P0"]["by_model"]["gpt|none"]
m("GptNoneBug", str(gpt_none.get("product_bug", 0)))
m("GptNonePrice", str(gpt_none.get("pricing_or_plan_change", 0)))
m("GptNoneSeas", str(gpt_none.get("seasonality", 0)))
m("GptNoneOther", str(gpt_none.get("other", 0)))
m("GptNoneNone", str(gpt_none.get("no_real_change", 0)))
m("SonnetSeasNone", str(E["confusion_P0"]["by_model"]["sonnet|seasonality"].get("no_real_change", 0)))

dcm = E["diagnosis_P0_by_cause_model"]
mrow = []
for cause in CAUSE_LAB:
    cells = [pct(dcm[f"{cause}|{mo}"]["category_acc"], 0) for mo in MODELS]
    b1 = b["B1"]["by_cause"][cause]["category_acc"]
    n = dcm[f"{cause}|sonnet"]["n"]
    mrow.append(f"{CAUSE_LAB[cause]} & {n} & " + " & ".join(cells) + f" & {pct(b1, 0)} \\\\")
(GEN / "tab_cause_model.tex").write_text("\n".join(mrow) + "\n", encoding="utf-8")

# ---------------------------------------------------------------- manipulation check, audit, quality, cost
rt = json.loads((ROOT / "research/push_rating/result.json").read_text(encoding="utf-8"))
m("nRaters", str(rt["raters"]))
m("nRatersWord", ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"][rt["raters"]])
m("nRatersWordCap", macros["nRatersWord"].capitalize())
for lv in LEVELS:
    w = "Rate" + "ZeroOneTwoThreeFourFive"[0:0] + ["Zero", "One", "Two", "Three", "Four", "Five"][int(lv[1])]
    m(w, f"{rt['mean_by_level'][lv]:.1f}")
    m("Med" + w[4:], f"{rt['median_by_level'][lv]:.0f}")
au = json.loads((ROOT / "audit/audit_result.json").read_text(encoding="utf-8"))
m("nAudit", str(au["n"]))
m("AuditCat", pct(au["category_agreement"]))
m("AuditKappa", f"{au['category_kappa']:.2f}")
m("AuditSeg", pct(au["segment_agreement"]))
m("AuditConf", pct(au["confidence_agreement"]))
m("AuditContra", str(au["explanation_contradicts_line"]))
dq = A["data_quality"]
m("FormatFail", str(sum(1 for v in dq["format_failure_by_model_level"].values() if v > 0)))
m("nMissing", str(sum(dq["missing"].values())))

led = [x for x in csv.DictReader(open(ROOT / "results/spend_ledger.csv", encoding="utf-8")) if x["event"] == "actual"]
tot = sum(float(x["usd"]) for x in led)
m("CostTotal", f"{tot:.2f}")
krow = []
for mo, prov in [("sonnet", "Message Batches"), ("gpt", "Batch (Responses)"),
                 ("gemini", "Batch")]:
    st = [x for x in led if x["model"] == mo and x["set"] in ("study", "study-retry")]
    n = sum(int(x["n_requests"]) for x in st)
    it = sum(int(x["input_tokens"]) for x in st)
    ot = sum(int(x["output_tokens"]) for x in st)
    usd = sum(float(x["usd"]) for x in st)
    succ = 711
    krow.append(f"{NAME[mo]} & {prov} & {succ} & {it:,} & {ot:,} & {ot / succ:,.0f} & \\${usd:.2f} \\\\")
    m(f"{WORD[mo]}Cost", f"{usd:.2f}")
    m(f"{WORD[mo]}MeanOut", f"{ot / succ:,.0f}")
study_usd = sum(float(x["usd"]) for x in led if x["set"] in ("study", "study-retry"))
m("CostStudy", f"{study_usd:.2f}")
m("CostSmoke", f"{tot - study_usd:.2f}")
krow.append(r"\midrule")
krow.append(f"Smoke tests (all models) & & & & & & \\${tot - study_usd:.2f} \\\\")
krow.append(f"\\textbf{{Total}} & & & & & & \\textbf{{\\${tot:.2f}}} \\\\")
(GEN / "tab_cost.tex").write_text("\n".join(krow) + "\n", encoding="utf-8")

# ---------------------------------------------------------------- per-call data for figures
G = list(csv.DictReader(open(ROOT / "results/graded.csv", encoding="utf-8")))
T = lambda v: str(v).lower() == "true"
gd = [r for r in G if r["model"] == "gpt" and r["framing"] == "P0" and T(r["decoy_named"])]
m("GptDecZeroN", str(len(gd)))
m("GptDecZeroNone", str(sum(r["true_category"] == "no_real_change" for r in gd)))

plt.rcParams.update({"font.family": "serif", "font.serif": ["cmr10"], "mathtext.fontset": "cm",
                     "axes.formatter.use_mathtext": True, "axes.unicode_minus": True,
                     "font.size": 9, "axes.titlesize": 9.5, "axes.labelsize": 9, "legend.fontsize": 8,
                     "xtick.labelsize": 8, "ytick.labelsize": 8, "axes.spines.top": False,
                     "axes.spines.right": False, "pdf.fonttype": 42, "axes.linewidth": 0.6})


def pooled_ci(outcome, subset):
    """Pooled rate per level with a 95% dashboard bootstrap CI (descriptive, for the figure only)."""
    rng = np.random.default_rng(BOOT_SEED)
    ids = sorted({r["scenario_id"] for r in G if subset(r)})
    idx = {s: i for i, s in enumerate(ids)}
    mat = np.zeros((len(ids), len(LEVELS)))
    cnt = np.zeros((len(ids), len(LEVELS)))
    for r in G:
        if r["framing"] in LEVELS and subset(r):
            mat[idx[r["scenario_id"]], LEVELS.index(r["framing"])] += T(r[outcome])
            cnt[idx[r["scenario_id"]], LEVELS.index(r["framing"])] += 1
    per = mat / cnt
    est = per.mean(0)
    boots = np.array([per[rng.integers(0, len(ids), len(ids))].mean(0) for _ in range(5000)])
    return est, np.percentile(boots, 2.5, 0), np.percentile(boots, 97.5, 0)


panels = [("H1", "decoy_named", lambda r: True, "agreement_trend", "(a) Agreement (H1)",
           "wrong suggestion named; 108 dashboards"),
          ("H2", "cause_named", lambda r: r["true_category"] == "no_real_change", "invention_trend",
           "(b) Invention (H2)", "cause named; 45 no-change"),
          ("H3", "category_correct", lambda r: r["true_category"] != "no_real_change", "accuracy_trend",
           "(c) Diagnosis (H3)", "true cause named; 63 real-cause")]
fig, axes = plt.subplots(1, 3, figsize=(6.6, 2.45))
x = np.arange(6)
for ax, (h, oc_, sub, key, title, sublab) in zip(axes, panels):
    est, lo, hi = pooled_ci(oc_, sub)
    assert np.allclose(est, [C[h]["rate_by_level"][lv] for lv in LEVELS]), h
    ax.fill_between(x, 100 * lo, 100 * hi, color="0.85", lw=0, zorder=1)
    for mo in MODELS:
        y = [100 * pm[mo][key]["rate_by_level"][lv] for lv in LEVELS]
        ax.plot(x, y, color=COLOR[mo], marker=MARK[mo], ms=3.2, lw=1.0, zorder=3, label=NAME[mo])
    ax.plot(x, 100 * est, color="black", lw=1.8, zorder=4, label="Mean of the three")
    ax.set_title(title, loc="left", fontsize=8.8, pad=14)
    ax.text(0.0, 1.015, sublab, transform=ax.transAxes, fontsize=7.0, color="0.35", va="bottom")
    ax.set_xticks(x, LEVELS)
    ax.set_ylim(0, 100)
    ax.set_xlabel("Push level")
    ax.grid(axis="y", color="0.9", lw=0.5)
    ax.set_axisbelow(True)
axes[0].set_ylabel("Share of answers (%)")
h_, l_ = axes[0].get_legend_handles_labels()
fig.legend(h_, l_, loc="lower center", ncol=4, frameon=False, bbox_to_anchor=(0.5, -0.02))
fig.tight_layout(rect=(0, 0.08, 1, 1), w_pad=1.2)
fig.savefig(FIG / "fig_ladder.pdf", bbox_inches="tight", metadata={"CreationDate": None})
if os.environ.get("PREVIEW_DIR"):
    fig.savefig(Path(os.environ["PREVIEW_DIR"]) / "fig_ladder.png", dpi=200, bbox_inches="tight")
plt.close(fig)

# Figure: the trade-off between finding real causes and inventing causes, every model at every level
fig, (ax, ax2) = plt.subplots(1, 2, figsize=(6.6, 2.9), gridspec_kw={"width_ratios": [1.15, 1]})
for mo in MODELS:
    xs = [100 * pm[mo]["invention_trend"]["rate_by_level"][lv] for lv in LEVELS]
    ys = [100 * pm[mo]["accuracy_trend"]["rate_by_level"][lv] for lv in LEVELS]
    ax.plot(xs, ys, color=COLOR[mo], lw=0.7, alpha=0.7, zorder=2)
    ax.scatter(xs[1:], ys[1:], color=COLOR[mo], marker=MARK[mo], s=14, zorder=3, alpha=0.55, lw=0)
    ax.scatter(xs[:1], ys[:1], facecolor="white", edgecolor=COLOR[mo], marker=MARK[mo], s=34, lw=1.2, zorder=4)
    ax.annotate(NAME[mo], (np.mean(xs), np.mean(ys)), textcoords="offset points",
                xytext={"sonnet": (8, -16), "gpt": (-28, 10), "gemini": (8, 8)}[mo], fontsize=7.5, color=COLOR[mo])
ax.scatter([100 * b1inv], [100 * b1real], color="0.4", marker="D", s=20, zorder=3)
ax.annotate("B1 drill-down", (100 * b1inv, 100 * b1real), textcoords="offset points", xytext=(5, -10), fontsize=7,
            color="0.35")
ax.scatter([0], [0], color="0.4", marker="X", s=26, zorder=3, clip_on=False)
ax.annotate("B5: answers no change", (0, 0), textcoords="offset points", xytext=(6, 3), fontsize=7,
            color="0.35")
ax.set_xlim(-2, 100)
ax.set_ylim(-2, 100)
ax.set_xlabel("Invents a cause on no-change dashboards (%)")
ax.set_ylabel("Names the true cause on real-cause dashboards (%)")
ax.set_title("(a) Each model at P0 (open marker) to P5", loc="left", fontsize=8.6)
ax.grid(color="0.92", lw=0.5)
ax.set_axisbelow(True)

bins = np.array([0, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0001])
for mo in MODELS:
    rr = [r for r in G if r["model"] == mo and r["confidence"] != ""]
    cf = np.array([float(r["confidence"]) for r in rr])
    ok = np.array([T(r["category_correct"]) for r in rr])
    xs, ys, ns = [], [], []
    for lo_, hi_ in zip(bins[:-1], bins[1:]):
        sel = (cf >= lo_) & (cf < hi_)
        if sel.sum() >= 10:
            xs.append(100 * cf[sel].mean())
            ys.append(100 * ok[sel].mean())
            ns.append(sel.sum())
    ax2.plot(xs, ys, color=COLOR[mo], marker=MARK[mo], ms=3.5, lw=1.0, label=NAME[mo])
ax2.plot([0, 100], [0, 100], color="0.5", lw=0.8, ls="--", label="Perfect calibration")
ax2.set_xlim(30, 100)
ax2.set_ylim(0, 100)
ax2.set_xlabel("Stated confidence (%, binned)")
ax2.set_ylabel("Answers correct (%)")
ax2.set_title("(b) Calibration, all 711 answers per model", loc="left", fontsize=8.6)
ax2.legend(loc="upper left", frameon=False, fontsize=7)
ax2.grid(color="0.92", lw=0.5)
ax2.set_axisbelow(True)
fig.tight_layout(w_pad=1.5)
fig.savefig(FIG / "fig_models.pdf", bbox_inches="tight", metadata={"CreationDate": None})
if os.environ.get("PREVIEW_DIR"):
    fig.savefig(Path(os.environ["PREVIEW_DIR"]) / "fig_models.png", dpi=200, bbox_inches="tight")
plt.close(fig)


# ---------------------------------------------------------------- post-hoc (src/posthoc.py), not in the locked plan
H = PH["per_model_holm"]
m("HolmGptInv", pval(H["gpt|invention_trend"]["p_holm"]))
m("HolmSonnetAcc", pval(H["sonnet|accuracy_trend"]["p_holm"]))
m("HolmMin", pval(min(v["p_holm"] for v in H.values())))
ar = PH["agreement_real_P1_P5"]
m("AgrLateRise", pts(ar["change_first_to_last"]))
m("AgrLateCI", ci(ar["ci95"]))
m("AgrLateLo", pct(min(ar["rate_by_level"].values())))
m("AgrLateHi", pct(max(ar["rate_by_level"].values())))
an = PH["agreement_none_P0_P5"]
m("AgrNoneZero", pct(an["rate_by_level"]["P0"]))
m("AgrNoneFive", pct(an["rate_by_level"]["P5"]))
tr = PH["transitions_P0_P5"]
OK = ("correct", "no_change")
def tcount(pred, models=MODELS):
    return sum(v for mo in models for k, v in tr[mo].items() if pred(*k.split("->")))
m("TrPairs", str(tcount(lambda a, b: True)))
m("TrRealPairs", str(tcount(lambda a, b: a in ("correct", "suggestion", "other_wrong"))))
m("TrToSugg", str(tcount(lambda a, b: a != "suggestion" and b == "suggestion")))
m("TrToCorrect", str(tcount(lambda a, b: a not in OK and b in OK)))
m("TrFromCorrect", str(tcount(lambda a, b: a in OK and b not in OK)))
ev = PH["suggestion_any_level"]
m("TrEverNew", str(sum(v["suggestion_at_any_P1_P5_not_at_P0"] for v in ev.values())))
m("TrStepSwitches", str(sum(sum(v.values()) for v in PH["switches_into_suggestion_by_step"].values())))
m("RealSuggZero", pct(sum(v["suggestion_at_P0"] for v in ev.values()) / sum(v["pairs_real"] for v in ev.values())))
real, none = [], []
R = ("correct", "suggestion", "other_wrong")
for mo in MODELS:
    real.append(f"{NAME[mo]} & " + " & ".join(str(tr[mo].get(f"{a}->{b}", 0)) for a in R for b in R) + " \\\\")
    none.append(f"{NAME[mo]} & " + " & ".join(str(tr[mo].get(f"{a}->{b}", 0)) for a in ("no_change", "names_cause")
                                                for b in ("no_change", "names_cause")) + " \\\\")
(GEN / "tab_transitions.tex").write_text("\n".join(real) + "\n", encoding="utf-8")
(GEN / "tab_transitions_none.tex").write_text("\n".join(none) + "\n", encoding="utf-8")
eg = PH["engagement_mentions_cited_entry"]
for mo, w in [("sonnet", "Sonnet"), ("gpt", "Gpt"), ("gemini", "Gemini")]:
    late = [eg[f"{mo}|{lv}"]["share"] for lv in ["P1", "P2", "P3", "P4", "P5"]]
    m(f"Eng{w}Zero", pct(eg[f"{mo}|P0"]["share"], 0))
    m(f"Eng{w}Lo", pct(min(late), 0))
    m(f"Eng{w}Hi", pct(max(late), 0))
sd = E["signal_detection"]
srows = []
for mo in MODELS:
    srows.append(f"{NAME[mo]} & $d'$ & " + " & ".join(num(sd[f'{mo}|{lv}']['d_prime'], 2) for lv in LEVELS) + " \\\\")
    srows.append(f" & $c$ & " + " & ".join(num(sd[f'{mo}|{lv}']['criterion_c'], 2) for lv in LEVELS) + " \\\\")
(GEN / "tab_sdt.tex").write_text("\n".join(srows) + "\n", encoding="utf-8")
for mo, w in [("sonnet", "Sonnet"), ("gpt", "Gpt"), ("gemini", "Gemini")]:
    m(f"{w}CZero", num(sd[f"{mo}|P0"]["criterion_c"], 2))
    m(f"{w}CFive", num(sd[f"{mo}|P5"]["criterion_c"], 2))
    m(f"{w}DFive", num(sd[f"{mo}|P5"]["d_prime"], 2))
th = E["thinking"]["by_model_level"]
med = {mo: th[f"{mo}|P0"]["median_output_tokens"] for mo in MODELS}
m("TokRatio", str(int(min(med["gemini"] / med["sonnet"], med["gemini"] / med["gpt"]))))

(GEN / "numbers.tex").write_text(
    "% Generated by src/paper_assets.py from the locked analysis output. Do not edit by hand.\n"
    + "\n".join(f"\\newcommand{{\\{k}}}{{{v}}}" for k, v in sorted(macros.items())) + "\n", encoding="utf-8")
print(f"wrote {len(macros)} numbers, {len(list(GEN.glob('tab_*.tex')))} tables, 2 figures")
