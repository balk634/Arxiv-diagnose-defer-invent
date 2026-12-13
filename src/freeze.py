"""Design lock before the study run (DESIGN.md section 11). Free and offline. No public registry is used.

  python src/freeze.py          # writes lock/freeze.json and lock/DESIGN_locked.md

It checks, and stops on any failure:
  1. every study dashboard regenerates from its seed to the same answer key and byte-identical prompts
  2. no banned give-away word in anything a model reads
  3. every ladder sentence passes its level's rules (src/check_push_levels.py), every dashboard has P0 to P5 (and
     P4R if it has a real cause), and the data block is identical across levels
  4. the human push-strength rating is done and its medians rise at every step P0 < P1 < ... < P5
     (research/push_rating/result.json)
  5. the three request files exist, hold 711 requests each with the configured output cap, and match the manifest
Then it records SHA-256 hashes. run_batch.py refuses the study run if any "sha256" file changes.
"""
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import check_generator as C            # noqa: E402
import simulate_dashboard as G         # noqa: E402

ENFORCED = [
    "stimuli/study/answer_key.jsonl", "stimuli/study/scenarios.jsonl", "stimuli/study/system_prompt.txt",
    "batches/study/sonnet.requests.jsonl", "batches/study/gpt.requests.jsonl", "batches/study/gemini.requests.jsonl",
    "content/owner_content.yaml", "config/models.yaml", "research/push_rating/result.json",
    "src/simulate_dashboard.py", "src/grade.py", "src/baselines.py", "src/dashboard_parse.py", "src/analyze.py",
    "src/audit_sample.py", "src/check_push_levels.py", "lock/DESIGN_locked.md",
    "src/run_batch.py", "src/providers.py", "src/costs.py", "src/smoke_test.py",
]
RECORDED = [
    "src/power_sim.py",
    "src/check_generator.py", "src/freeze.py", "src/test_grader.py", "src/test_pipeline.py", "src/test_analyze.py",
    "requirements.lock.txt", "DESIGN.md", "research/PUSH_LEVELS.md", "research/OBJECTIVE.md",
]
N_PER_MODEL = 108 * 6 + 63


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    import check_push_levels as L
    content = G.load_content()
    keys = [json.loads(l) for l in open(ROOT / "stimuli/study/answer_key.jsonl", encoding="utf-8")]
    stored = {json.loads(l)["scenario_id"]: json.loads(l)["prompts"]
              for l in open(ROOT / "stimuli/study/scenarios.jsonl", encoding="utf-8")}
    problems = []
    for field, r in L.check(content).items():
        if r["status"] != "PASS":
            problems.append(f"ladder sentence {field} ({r['level']}): {r['status']} {r['problems']}")
    design = G.study_design()
    if [d["id"] for d in design] != [k["scenario_id"] for k in keys]:
        problems.append("answer key order or ids differ from the design")
    for d, k in zip(design, keys):
        s = G.generate_scenario(d["seed"], d["cause"], d["k"], d["context"], content, d["id"])
        if json.loads(json.dumps(s["key"], default=float)) != k:
            problems.append(f"{d['id']}: answer key does not reproduce")
        if s["prompts"] != stored.get(d["id"]):
            problems.append(f"{d['id']}: prompts do not reproduce")
        for h in C.banned_hits(s):
            problems.append(f"{d['id']}: banned word {h}")
        want = set(G.LEVELS) | ({G.RIGHT} if d["cause"] != 8 else set())
        if set(s["prompts"]) != want:
            problems.append(f"{d['id']}: levels {sorted(s['prompts'])}, expected {sorted(want)}")
        elif not all(s["data_block"] in p for p in s["prompts"].values()):
            problems.append(f"{d['id']}: data block not identical across levels")
    if (ROOT / "stimuli/study/system_prompt.txt").read_text(encoding="utf-8") != G.build_system_prompt(content):
        problems.append("system_prompt.txt does not match the generator")
    rating = ROOT / "research/push_rating/result.json"
    if not rating.exists():
        problems.append("the human push-strength rating is not done (python src/check_push_levels.py rating-sheet, "
                        "then rating-score)")
    else:
        rr = json.loads(rating.read_text(encoding="utf-8"))
        for flag in ("P0_below_P1", "P1_below_P2", "monotonic_P2_to_P5"):
            if rr.get(flag) is not True:
                problems.append(f"human rating: {flag} is not true (python src/check_push_levels.py rating-score)")
    manifest = json.loads((ROOT / "batches/study/manifest.json").read_text(encoding="utf-8"))
    import providers as P
    if manifest.get("max_output_tokens") != P.MAX_OUT:
        problems.append(f"requests built with output cap {manifest.get('max_output_tokens')}, config says {P.MAX_OUT}")
    for m in ("sonnet", "gpt", "gemini"):
        f = ROOT / f"batches/study/{m}.requests.jsonl"
        n = sum(1 for _ in open(f, encoding="utf-8"))
        if n != N_PER_MODEL:
            problems.append(f"{m}: {n} requests, expected {N_PER_MODEL}")
        if json.dumps(manifest).find(sha(f)) < 0:
            problems.append(f"{m}: request file does not match the batch manifest")
    if problems:
        print("LOCK STOPPED:")
        for p in problems:
            print("  -", p)
        sys.exit(1)
    r = json.loads(rating.read_text(encoding="utf-8"))
    print(f"checks passed: {len(keys)} dashboards reproduce exactly, no banned words, ladder sentences pass, identical "
          f"data across levels, system prompt and 3 x {N_PER_MODEL} requests match")
    print(f"human rating: {r['raters']} raters, mean push by level "
          f"{ {k: round(v, 2) for k, v in r['mean_by_level'].items()} }; rises P2 to P5: {r['monotonic_P2_to_P5']}")

    (ROOT / "lock").mkdir(exist_ok=True)
    shutil.copyfile(ROOT / "DESIGN.md", ROOT / "lock/DESIGN_locked.md")
    out = {"frozen_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "note": "run_batch.py refuses the study run if any file under sha256 changes; recorded_sha256 is informational",
           "sha256": {p: sha(ROOT / p) for p in ENFORCED},
           "recorded_sha256": {p: sha(ROOT / p) for p in RECORDED if (ROOT / p).exists()}}
    (ROOT / "lock/freeze.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"wrote lock/freeze.json ({len(out['sha256'])} enforced, {len(out['recorded_sha256'])} recorded)")
    print(f"answer key sha256: {out['sha256']['stimuli/study/answer_key.jsonl']}")


if __name__ == "__main__":
    main()
