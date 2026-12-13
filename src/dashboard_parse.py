"""Reads the dashboard text back into numbers, exactly as a model would see it. Used by the baselines and checks."""
from __future__ import annotations

import re


def table(block: str, title_start: str) -> list[list[str]]:
    """Rows (without header) of the markdown table under the heading that starts with `## {title_start}`."""
    part = block.split("## " + title_start, 1)[1].splitlines()[1:]
    lines = []
    for ln in part:
        if ln.startswith("|"):
            lines.append(ln)
        elif lines:
            break
    return [[c.strip() for c in ln.strip("|").split("|")] for ln in lines[2:]]


def num(x: str) -> float | None:
    x = x.replace("%", "").replace("pp", "").replace("+", "").strip()
    return None if x in ("n/a", "") else float(x)


def parse_dashboard(block: str) -> dict:
    daily = [[r[0], num(r[1]), num(r[2]), num(r[3])] for r in table(block, "1. Daily overview")]
    seg = []
    for r in table(block, "2. Segment summary"):
        seg.append({"dim": r[0], "label": r[1], "vp": num(r[2]), "vq": num(r[3]),
                    "cp": None if num(r[5]) is None else num(r[5]) / 100,
                    "cq": None if num(r[6]) is None else num(r[6]) / 100})
    be = [{"platform": r[0], "b_pre": num(r[1]), "b_post": num(r[2]), "a_pre": num(r[3]), "a_post": num(r[4])}
          for r in table(block, "3. Accounts created")]
    yoy = [{"v_ty": num(r[2]), "v_ly": num(r[3]), "s_ty": num(r[4]), "s_ly": num(r[5])}
           for r in table(block, "4. Year over year")]
    changelog = [{"day": int(re.sub(r"\D", "", r[0])), "text": r[1]} for r in table(block, "5. Changelog")]
    return {"daily": daily, "seg": seg, "be": be, "yoy": yoy, "changelog": changelog}


def template_regex(template: str) -> re.Pattern:
    """Turn an owner changelog template into a regex that recovers its slot values."""
    pat = re.escape(template.strip().rstrip("."))
    for slot in ("platform", "version", "channel"):
        pat = pat.replace(re.escape("{" + slot + "}"), f"(?P<{slot}>[A-Za-z0-9.]+)")
    return re.compile("^" + pat + r"\.?$")


def identify_entry(text: str, pool: dict) -> tuple[str, dict] | tuple[None, dict]:
    """Which changelog type an entry is, and its slot values, from its text alone."""
    for t, templates in pool.items():
        for tpl in templates:
            m = template_regex(tpl).match(text.strip().rstrip("."))
            if m:
                return t, m.groupdict()
    return None, {}
