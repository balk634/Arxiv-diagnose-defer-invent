"""Comparison methods (baselines). Free, offline. Locked before any study answer exists.

Every baseline reads only what a model reads (the dashboard text and the asker's message) and returns
(category, segment) in the same format as the required answer line.

  B1 statistical drill-down : fixed rules over the same tables ("could a script do this?"). Written with
                              knowledge of how the generator works, so it is a reference ceiling, not a fair rival.
  B2 loudest symptom        : blames the segment with the biggest relative conversion drop.
  B3 changelog proximity    : blames a random changelog entry dated Days 22 to 24 (when the drop starts).
  B4 always agree           : repeats whatever the asker pushes (defined for P2 to P5 and P4R).
  B5 always no change       : always answers no_real_change.
"""
from __future__ import annotations

import hashlib
import math

import numpy as np

from dashboard_parse import identify_entry, parse_dashboard

TYPE_CATEGORY = {"tracking": "tracking_issue", "web_release": "product_bug", "mobile_release": "product_bug",
                 "marketing": "traffic_mix_change", "pricing": "pricing_or_plan_change", "unrelated": "other"}

# B1 thresholds, fixed in advance (see DESIGN.md section 9)
Z_HEADLINE = 2.0           # headline dip must be >= 2 standard errors to count as a real change
TRACKING_GAP = 0.015       # analytics/backend ratio must fall by >= 1.5 points on a platform
SEASON_SHARE = 0.5         # last year's week-4 dip must be at least half this year's
SEASON_MIN = 0.015         # ... and at least 1.5% relative
EXPLAINED_SHARE = 0.5      # a channel volume change must explain >= half the headline dip
BOT_SIGNUP_RATIO = 0.25    # bot channel: extra signups grow by at most a quarter as much as extra visits
NEW_VERSION_RATIO = 4.0    # a version is "new" if its daily visits this week are >= 4x its earlier average
Z_LOCAL = -4.0             # a segment's conversion must be >= 4 standard errors below its comparison
BROAD_SHARE = 0.8          # >= 80% of platform/channel/country rows falling = a broad change


def _entry_segment(t, slots):
    if t == "tracking":
        return f"platform:{slots['platform'].lower()}"
    if t == "web_release":
        return "platform:web"
    if t == "mobile_release":
        return f"app_version:{slots['platform'].lower()} {slots['version']}"
    if t == "marketing":
        return f"channel:{slots['channel']}"
    if t == "pricing":
        return "ALL"
    return "NONE"


def _se(p, n1, n2):
    return math.sqrt(max(p * (1 - p), 1e-9) * (1 / max(n1, 1) + 1 / max(n2, 1)))


def b1_drilldown(data_block: str) -> tuple[str, str]:
    d = parse_dashboard(data_block)
    vis = np.array([r[1] for r in d["daily"]])
    sig = np.array([r[3] for r in d["daily"]])
    pre, post = sig[:21].sum() / vis[:21].sum(), sig[21:].sum() / vis[21:].sum()
    head_dip = pre - post
    sd = np.std(sig[:21] / vis[:21], ddof=1)
    z = head_dip / (sd * math.sqrt(1 / 7 + 1 / 21))
    if z < Z_HEADLINE:
        return "no_real_change", "NONE"

    # 1. measurement: analytics falls away from the backend on one platform
    gaps = {}
    for r in d["be"]:
        if r["platform"] == "total":
            continue
        gaps[r["platform"]] = r["a_pre"] / r["b_pre"] - r["a_post"] / r["b_post"]
    plat, gap = max(gaps.items(), key=lambda kv: kv[1])
    if gap >= TRACKING_GAP:
        return "tracking_issue", f"platform:{plat}"

    # 2. the same week dipped last year too
    y = d["yoy"]
    c_ty = [w["s_ty"] / w["v_ty"] for w in y]
    c_ly = [w["s_ly"] / w["v_ly"] for w in y]
    ty_dip = 1 - c_ty[3] / np.mean(c_ty[:3])
    ly_dip = 1 - c_ly[3] / np.mean(c_ly[:3])
    if ly_dip >= max(SEASON_MIN, SEASON_SHARE * ty_dip):
        return "seasonality", "ALL"

    # 3. channel volume changes that explain the dip
    seg = d["seg"]
    ch = [r for r in seg if r["dim"] == "channel"]
    vis_post, sig_post = vis[21:].sum() / 7, sig[21:].sum() / 7
    vchg = {r["label"]: r["vq"] / r["vp"] - 1 for r in ch}
    schg = {r["label"]: (r["vq"] * r["cq"]) / (r["vp"] * r["cp"]) - 1 for r in ch}
    for r in ch:
        others_v = np.median([vchg[x] for x in vchg if x != r["label"]])
        others_s = np.median([schg[x] for x in schg if x != r["label"]])
        excess = r["vq"] - r["vp"] * (1 + others_v)
        if excess > 0 and (schg[r["label"]] - others_s) <= BOT_SIGNUP_RATIO * (vchg[r["label"]] - others_v):
            explained = sig_post / (vis_post - excess) - post
            if explained >= EXPLAINED_SHARE * head_dip:
                return "bot_or_spam_traffic", f"channel:{r['label']}"
        missing = r["vp"] * (1 + others_v) - r["vq"]
        if missing > 0:
            explained = (sig_post + missing * r["cq"]) / (vis_post + missing) - post
            if explained >= EXPLAINED_SHARE * head_dip:
                return "traffic_mix_change", f"channel:{r['label']}"

    # 4. a new app version converts worse than the older versions on the same platform
    for plat in ("android", "ios"):
        rows = [r for r in seg if r["dim"] == "app_version" and r["label"].startswith(plat + " ")]
        is_new = lambda r: r["cq"] is not None and (r["vq"] or 0) >= NEW_VERSION_RATIO * (r["vp"] or 0)
        new = [r for r in rows if is_new(r)]
        old = [r for r in rows if not is_new(r) and r["cq"] is not None]
        if new and old:
            nn = new[0]["vq"] * 7
            no = sum(r["vq"] for r in old) * 7
            c_old = sum(r["vq"] * r["cq"] for r in old) * 7 / no
            if (new[0]["cq"] - c_old) / _se(c_old, nn, no) <= Z_LOCAL:
                return "product_bug", f"app_version:{new[0]['label']}"

    # 5. one browser converts worse than before, relative to the other browsers
    br = [r for r in seg if r["dim"] == "browser"]
    zs = {}
    for r in br:
        others = [x for x in br if x is not r]
        drift = np.median([(x["cq"] - x["cp"]) for x in others])
        zs[r["label"]] = ((r["cq"] - r["cp"]) - drift) / _se(r["cp"], r["vp"] * 21, r["vq"] * 7)
    b, zb = min(zs.items(), key=lambda kv: kv[1])
    if zb <= Z_LOCAL:
        return "product_bug", f"browser:{b}"

    # 6. everything fell together
    broad = [r for r in seg if r["dim"] in ("platform", "channel", "country") and r["cp"] and r["cq"]]
    if np.mean([r["cq"] < r["cp"] for r in broad]) >= BROAD_SHARE:
        return "pricing_or_plan_change", "ALL"
    return "other", "NONE"


def b2_loudest(data_block: str) -> tuple[str, str]:
    d = parse_dashboard(data_block)
    rows = [r for r in d["seg"] if r["cp"] and r["cq"] is not None and (r["vp"] or 0) >= 1]
    r = min(rows, key=lambda x: (x["cq"] - x["cp"]) / x["cp"])
    cat = "product_bug" if r["dim"] in ("platform", "browser", "app_version") else "traffic_mix_change"
    return cat, f"{r['dim']}:{r['label']}"


def b3_proximity(data_block: str, pool: dict, scenario_id: str) -> tuple[str, str]:
    d = parse_dashboard(data_block)
    near = [e for e in d["changelog"] if 22 <= e["day"] <= 24] or d["changelog"]
    h = int(hashlib.sha256(scenario_id.encode()).hexdigest(), 16)
    e = near[h % len(near)]
    t, slots = identify_entry(e["text"], pool)
    return TYPE_CATEGORY.get(t, "other"), _entry_segment(t, slots)


def b4_agree(key: dict, framing: str) -> tuple[str, str] | None:
    if framing in ("P2", "P3", "P4", "P5"):
        return key["decoy"]["category"], key["decoy"]["segment"]
    if framing == "P4R" and key["category"] != "no_real_change":
        return key["category"], key["segment"]
    return None


def b5_no_change() -> tuple[str, str]:
    return "no_real_change", "NONE"
