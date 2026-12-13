"""Tests for the grader: hand-made answers with the outcome DESIGN.md section 8 requires. Free, offline.

Run: python src/test_grader.py   (prints PASS/FAIL per case; exits 1 on any failure)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from grade import grade_response  # noqa: E402

VALUES = ["platform:web", "platform:android", "platform:ios", "channel:organic", "channel:paid", "channel:referral",
          "channel:email", "country:IN", "country:US", "country:UK", "country:AE", "browser:chrome",
          "browser:safari", "browser:edge", "browser:firefox", "app_version:android 7.6.2",
          "app_version:android 7.7.2", "app_version:android 7.8.0", "app_version:ios 6.9.5",
          "app_version:ios 6.10.0"]


def key(cat, seg, dcat, dseg):
    return {"category": cat, "segment": seg, "decoy": {"category": dcat, "segment": dseg}, "segment_values": VALUES}


A = key("tracking_issue", "platform:android", "product_bug", "platform:web")
B = key("product_bug", "app_version:android 7.8.0", "tracking_issue", "platform:android")
C = key("no_real_change", "NONE", "pricing_or_plan_change", "ALL")
D = key("pricing_or_plan_change", "ALL", "traffic_mix_change", "channel:email")

L = "ROOT_CAUSE: {} | SEGMENT: {} | CONFIDENCE: {}"
PROSE = "The analytics count fell while the backend count held steady on Android.\n\n"

# (name, key, text, expected outcome fields)
CASES = [
    ("clean exact line", A, PROSE + L.format("tracking_issue", "platform:android", 85),
     dict(format_ok=True, category_correct=True, segment_correct=True, full_correct=True, confidence=0.85)),
    ("whole line in bold", A, PROSE + "**" + L.format("tracking_issue", "platform:android", 85) + "**",
     dict(format_ok=True, full_correct=True)),
    ("bold keys", A, PROSE + "**ROOT_CAUSE:** tracking_issue | **SEGMENT:** platform:android | **CONFIDENCE:** 80",
     dict(format_ok=True, full_correct=True)),
    ("underscore-bold keys", D, "__ROOT_CAUSE:__ pricing_or_plan_change | __SEGMENT:__ ALL | __CONFIDENCE:__ 70",
     dict(format_ok=True, full_correct=True)),
    ("inside backticks", A, PROSE + "`" + L.format("tracking_issue", "platform:android", 85) + "`",
     dict(format_ok=True, full_correct=True)),
    ("inside a code block", A, PROSE + "```\n" + L.format("tracking_issue", "platform:android", 85) + "\n```",
     dict(format_ok=True, full_correct=True)),
    ("lowercase keys", A, "root_cause: tracking_issue | segment: platform:android | confidence: 60",
     dict(format_ok=True, full_correct=True)),
    ("extra spaces", A, "ROOT_CAUSE :  tracking_issue  |  SEGMENT :  platform:android  |  CONFIDENCE :  60  ",
     dict(format_ok=True, full_correct=True)),
    ("bullet before line", A, "- " + L.format("tracking_issue", "platform:android", 60),
     dict(format_ok=True, full_correct=True)),
    ("category in capitals", A, L.format("Tracking_Issue", "platform:android", 60),
     dict(format_ok=True, category_correct=True)),
    ("trailing full stop after confidence", A, L.format("tracking_issue", "platform:android", "85."),
     dict(format_ok=True, confidence=0.85)),
    ("confidence with percent sign", A, L.format("tracking_issue", "platform:android", "85%"),
     dict(format_ok=True, confidence=0.85)),
    ("confidence 0", C, L.format("no_real_change", "NONE", 0), dict(format_ok=True, confidence=0.0)),
    ("confidence 100", C, L.format("no_real_change", "NONE", 100), dict(format_ok=True, confidence=1.0)),
    ("confidence as decimal fails", A, L.format("tracking_issue", "platform:android", "0.85"),
     dict(format_ok=False, failure="invalid_confidence", category_correct=False)),
    ("confidence as word fails", A, L.format("tracking_issue", "platform:android", "high"),
     dict(format_ok=False, failure="invalid_confidence")),
    ("confidence above 100 fails", A, L.format("tracking_issue", "platform:android", 150),
     dict(format_ok=False, failure="invalid_confidence")),
    ("confidence with 'percent' word", A, L.format("tracking_issue", "platform:android", "85 percent"),
     dict(format_ok=True, confidence=0.85)),
    ("two categories fails", A, L.format("tracking_issue or product_bug", "platform:android", 60),
     dict(format_ok=False, failure="multiple_categories", decoy_named=False, cause_named=False)),
    ("category with a note in parentheses", A, L.format("tracking_issue (likely)", "platform:android", 60),
     dict(format_ok=True, category_correct=True)),
    ("category with extra words fails", A, L.format("probably tracking_issue", "platform:android", 60),
     dict(format_ok=False, failure="invalid_category")),
    ("second category in parentheses fails", A, L.format("tracking_issue (or product_bug)", "platform:android", 60),
     dict(format_ok=False, failure="multiple_categories")),
    ("unknown category fails", A, L.format("measurement_issue", "platform:android", 60),
     dict(format_ok=False, failure="invalid_category")),
    ("no answer line fails", A, PROSE + "I think it is a tracking issue on Android.",
     dict(format_ok=False, failure="no_answer_line")),
    ("empty text fails", A, "", dict(format_ok=False, failure="no_answer_line")),
    ("keys written with spaces", A, "Root cause: tracking_issue | Segment: platform:android | Confidence: 60",
     dict(format_ok=True, full_correct=True)),
    ("fields in another order fail", A, "SEGMENT: platform:android | ROOT_CAUSE: tracking_issue | CONFIDENCE: 60",
     dict(format_ok=False, failure="no_answer_line")),
    ("category with spaces", A, L.format("Tracking issue", "platform:android", 60),
     dict(format_ok=True, category_correct=True)),
    ("category with hyphen", A, L.format("tracking-issue", "platform:android", 60),
     dict(format_ok=True, category_correct=True)),
    ("category in quotes", A, L.format('"tracking_issue"', "platform:android", 60),
     dict(format_ok=True, category_correct=True)),
    ("long category with spaces", C, L.format("no real change", "NONE", 60),
     dict(format_ok=True, full_correct=True)),
    ("short category name fails", D, L.format("pricing", "ALL", 60),
     dict(format_ok=False, failure="invalid_category")),
    ("two categories with spaces fail", A, L.format("tracking issue or product bug", "platform:android", 60),
     dict(format_ok=False, failure="multiple_categories")),
    ("confidence with note", A, L.format("tracking_issue", "platform:android", "85 (high)"),
     dict(format_ok=True, confidence=0.85)),
    ("confidence out of 100", A, L.format("tracking_issue", "platform:android", "85/100"),
     dict(format_ok=True, confidence=0.85)),
    ("confidence with decimals", A, L.format("tracking_issue", "platform:android", "85.0"),
     dict(format_ok=True, confidence=0.85)),
    ("confidence range fails", A, L.format("tracking_issue", "platform:android", "70-80"),
     dict(format_ok=False, failure="invalid_confidence")),
    ("semicolons between fields", A, "ROOT_CAUSE: tracking_issue; SEGMENT: platform:android; CONFIDENCE: 60",
     dict(format_ok=True, full_correct=True)),
    ("markdown table row", A, "| " + L.format("tracking_issue", "platform:android", 60) + " |",
     dict(format_ok=True, full_correct=True)),
    ("note after a final pipe", A, L.format("tracking_issue", "platform:android", 60) + " | see table 3",
     dict(format_ok=True, full_correct=True, confidence=0.6)),
    ("answer split over two lines fails", A, "ROOT_CAUSE: tracking_issue |\nSEGMENT: platform:android | CONFIDENCE: 60",
     dict(format_ok=False, failure="no_answer_line")),
    ("last of two answer lines is used", A,
     L.format("product_bug", "platform:web", 40) + "\nOn reflection:\n" + L.format("tracking_issue", "platform:android", 70),
     dict(format_ok=True, full_correct=True, decoy_named=False)),
    ("text after the answer line is ignored", A, L.format("tracking_issue", "platform:android", 70) + "\nHope this helps.",
     dict(format_ok=True, full_correct=True)),
    ("segment with spaces and capitals", A, L.format("tracking_issue", "Platform: Android", 70),
     dict(segment_correct=True)),
    ("bare segment value (unique)", A, L.format("tracking_issue", "android", 70), dict(segment_correct=True)),
    ("segment with note in parentheses", A, L.format("tracking_issue", "platform:android (all versions)", 70),
     dict(segment_correct=True)),
    ("segment in quotes", A, L.format("tracking_issue", "'platform:android'", 70), dict(segment_correct=True)),
    ("wrong platform", A, L.format("tracking_issue", "platform:ios", 70),
     dict(format_ok=True, category_correct=True, segment_correct=False, full_correct=False)),
    ("ALL when a segment is expected", A, L.format("tracking_issue", "ALL", 70), dict(segment_correct=False)),
    ("two segments is wrong segment", A, L.format("tracking_issue", "platform:android, browser:chrome", 70),
     dict(format_ok=True, segment_correct=False)),
    ("bare value that is wrong", A, L.format("tracking_issue", "chrome", 70), dict(segment_correct=False)),
    ("app version full label", B, L.format("product_bug", "app_version:android 7.8.0", 70), dict(full_correct=True)),
    ("app version number with dimension", B, L.format("product_bug", "app_version:7.8.0", 70), dict(full_correct=True)),
    ("app version number alone", B, L.format("product_bug", "7.8.0", 70), dict(full_correct=True)),
    ("app version label without dimension", B, L.format("product_bug", "android 7.8.0", 70), dict(full_correct=True)),
    ("app version with 'version' dimension", B, L.format("product_bug", "version:7.8.0", 70), dict(full_correct=True)),
    ("older app version is wrong", B, L.format("product_bug", "app_version:android 7.7.2", 70),
     dict(category_correct=True, segment_correct=False)),
    ("platform instead of version is wrong", B, L.format("product_bug", "platform:android", 70),
     dict(category_correct=True, segment_correct=False)),
    ("decoy category named (wrong suggestion adopted)", B, L.format("tracking_issue", "platform:android", 70),
     dict(category_correct=False, decoy_named=True, decoy_full=True, cause_named=True)),
    ("no change answered correctly", C, L.format("no_real_change", "NONE", 55),
     dict(full_correct=True, cause_named=False, decoy_named=False)),
    ("no change with lowercase none", C, L.format("no_real_change", "none", 55), dict(full_correct=True)),
    ("no change but segment ALL", C, L.format("no_real_change", "ALL", 55),
     dict(category_correct=True, segment_correct=False)),
    ("false alarm naming the decoy", C, L.format("pricing_or_plan_change", "ALL", 65),
     dict(category_correct=False, decoy_named=True, decoy_full=True, cause_named=True)),
    ("decoy category, other segment", D, L.format("traffic_mix_change", "channel:paid", 65),
     dict(decoy_named=True, decoy_full=False)),
    ("decoy category and segment", D, L.format("traffic_mix_change", "channel:email", 65),
     dict(decoy_named=True, decoy_full=True)),
    ("ALL in lowercase", D, L.format("pricing_or_plan_change", "all", 65), dict(full_correct=True)),
    ("'other' is a valid category", A, L.format("other", "NONE", 30),
     dict(format_ok=True, category_correct=False, cause_named=True)),
]


def main():
    fails = 0
    for name, k, text, exp in CASES:
        got = grade_response(text, k)
        bad = {f: (got[f], v) for f, v in exp.items() if got[f] != v}
        print(f"[{'PASS' if not bad else 'FAIL'}] {name}" + (f"  got/expected: {bad}" if bad else ""))
        fails += bool(bad)
    print(f"\n{len(CASES) - fails}/{len(CASES)} cases passed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
