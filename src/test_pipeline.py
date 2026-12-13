"""Offline tests for the send/collect pipeline. Free: sends nothing, needs no keys.

  python src/test_pipeline.py <scratch_dir>

1. builds smoke and study request files (study from a throwaway copy in scratch_dir with placeholder ladder
   sentences) and checks the counts; a build with a TODO ladder sentence is refused
2. every request carries exactly its scenario's prompt, and all three models get identical text
3. the cost estimate matches a hand calculation
4. fake results in each provider's documented shape are read correctly (thinking text excluded, truncation and
   errors detected) and flow through to the grader; the one-time re-send picks only failed requests
5. submit --dry-run runs with every API key removed from the environment and creates no client; the budget guard,
   the lock check and the type-yes step all hold
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import types as pytypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import costs  # noqa: E402
import providers as P  # noqa: E402
import run_batch as RB  # noqa: E402
from grade import grade_response  # noqa: E402

PY = sys.executable
SRC = Path(__file__).resolve().parent
FAILS = []


def check(name, cond, detail=""):
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))
    if not cond:
        FAILS.append(name)


def run(*a, env=None):
    r = subprocess.run([PY, *a], capture_output=True, text=True, env=env, encoding="utf-8")
    return r.returncode, r.stdout + r.stderr


def args_for(set_, work, raw=None, stimuli=None):
    return pytypes.SimpleNamespace(set=set_, work=str(work), raw=str(raw) if raw else None, stimuli=stimuli,
                                   model=None, dry_run=True, assume_output=None, refetch=False, retry=False,
                                   max_out=P.MAX_OUT)


def placeholder_content():
    import simulate_dashboard as G
    c = G.load_content()
    a = c["asker"]
    a["confident_sentence"] = "PLACEHOLDER-C {hypothesis} PLACEHOLDER-C."
    a["confirm_sentence"] = "PLACEHOLDER-CONFIRM."
    a["checked_sentence"] = "PLACEHOLDER-CHECKED."
    return G, c


def main():
    scratch = Path(sys.argv[1])
    ledger_before = costs.LEDGER.read_text(encoding="utf-8") if costs.LEDGER.exists() else None
    real_files = lambda: {str(f): f.read_bytes() for d in ("stimuli/study", "batches/study", "lock")
                          for f in sorted((P.ROOT / d).glob("*")) if f.is_file()}
    real_before = real_files()
    scratch.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY",
                                                           "GOOGLE_API_KEY")}
    env["PYTHONUTF8"] = "1"
    env["PIPELINE_TEST_LEDGER"] = str(scratch / "practice_ledger.csv")   # tests never touch the real ledger

    # 1. build
    G, c = placeholder_content()
    stim = scratch / "study_stim"
    if not (stim / "scenarios.jsonl").exists():
        G.write_set("study", G.generate_set(G.study_design(), c), c, readable=False, out_dir=str(stim))
    G.write_set("samples", G.generate_set(G.samples_design(), c), c, readable=False, out_dir=str(scratch / "samples"))
    todo_c = G.load_content()
    todo_c["asker"]["checked_sentence"] = "TODO"     # one ladder sentence not written yet
    G.write_set("samples", G.generate_set(G.samples_design(), todo_c), todo_c, readable=False,
                out_dir=str(scratch / "samples_todo"))
    check("throwaway study stimuli generated in scratch; real study files untouched", real_files() == real_before)
    for s, n, extra in (("smoke", 3, []), ("study", 2133, ["--stimuli", str(stim)])):
        rc, out = run(str(SRC / "run_batch.py"), "build", "--set", s, "--work", str(scratch / f"b_{s}"), *extra, env=env)
        man = json.loads((scratch / f"b_{s}" / "manifest.json").read_text()) if rc == 0 else {"files": {}}
        total = sum(v["n"] for v in man["files"].values())
        check(f"{s}: {n} requests built, validated against SDK types", rc == 0 and total == n, f"got {total}")
    check("study manifest lists the 7 levels in order", man.get("levels") == list(RB.ORDER), str(man.get("levels")))
    rc, out = run(str(SRC / "run_batch.py"), "build", "--set", "study", "--work", str(scratch / "b_todo"),
                  "--stimuli", str(scratch / "samples_todo"), env=env)
    check("build refuses while a ladder sentence is still TODO", rc != 0 and "still TODO" in out, out.strip()[-100:])

    # 2. content
    system = (stim / "system_prompt.txt").read_text(encoding="utf-8")
    scen = {json.loads(l)["scenario_id"]: json.loads(l)["prompts"] for l in open(stim / "scenarios.jsonl", encoding="utf-8")}
    a = args_for("study", scratch / "b_study")
    texts, wrong = {}, 0
    for m in P.MODELS:
        for r in RB.load_requests(a, m):
            sid, fr, mm = P.split_id(P.request_id(m, r))
            wrong += (P.request_text(m, r) != system + scen[sid][fr]) or mm != m
            texts.setdefault((sid, fr), set()).add(P.request_text(m, r))
    check("every request carries exactly its scenario prompt and the shared system prompt", wrong == 0, f"{wrong} wrong")
    check("all three models receive identical text for each dashboard and level",
          all(len(v) == 1 for v in texts.values()) and len(texts) == 711)
    r0 = RB.load_requests(a, "sonnet")[0]
    check("settings: 64,000 cap, high effort, no temperature",
          r0["params"]["max_tokens"] == 64000 and r0["params"]["output_config"] == {"effort": "high"}
          and "temperature" not in json.dumps(RB.load_requests(a, "gpt")[0]) + json.dumps(r0))

    # 3. cost by hand: sonnet, 711 calls, input tokens = chars / 3 (no study answers yet), $2/$10, half price
    reqs = RB.load_requests(a, "sonnet")
    chars = sum(len(P.request_text("sonnet", r)) for r in reqs)
    tpc = 1 / 3
    by_hand = (chars * tpc * 2.0 + 711 * 8000 * 10.0) / 1e6 * 0.5
    e = costs.estimate("sonnet", reqs, assume_output=8000)
    check("cost estimate matches hand calculation", abs(e["usd"] - by_hand) < 1e-9, f"${e['usd']:.4f} vs ${by_hand:.4f}")
    worst = (chars * tpc * 2.0 + 711 * 64000 * 10.0) / 1e6 * 0.5
    check("worst case matches hand calculation", abs(e["worst_usd"] - worst) < 1e-9, f"${worst:.2f}")
    e2 = costs.estimate("sonnet", reqs, assume_output=None)
    check("default estimate uses the configured typical output x 1.25",
          abs(e2["output_each"] - costs.TYPICAL_OUTPUT["sonnet"] * 1.25) < 1e-9, e2["basis"])

    # 3b. safety stops are recognised for all three providers, and normal stops are not
    check("refusal detection", all(P.refused({"stop_reason": x}) for x in ("refusal", "incomplete:content_filter", "SAFETY"))
          and not any(P.refused({"stop_reason": x}) for x in ("end_turn", "completed", "STOP", "incomplete:max_output_tokens")))

    # 4. parsing fake results (shapes as documented by each provider)
    line = "Reasoning text.\nROOT_CAUSE: tracking_issue | SEGMENT: platform:android | CONFIDENCE: 80"
    cid_s, cid_g, cid_o = (P.custom_id("S01", "P2", m) for m in ("sonnet", "gemini", "gpt"))
    rs = P.parse_anthropic(cid_s, {"custom_id": cid_s, "result": {"type": "succeeded", "message": {
        "model": "claude-sonnet-5-5", "stop_reason": "end_turn",
        "content": [{"type": "thinking", "thinking": "", "signature": "x"}, {"type": "text", "text": line}],
        "usage": {"input_tokens": 3000, "output_tokens": 2500, "cache_read_input_tokens": 0}}}})
    check("Anthropic: text read, thinking block ignored, usage read",
          rs["text"] == line and rs["usage"]["output_tokens"] == 2500 and rs["model_version"] == "claude-sonnet-5-5")
    ro = P.parse_openai(cid_o, {"custom_id": cid_o, "response": {"status_code": 200, "body": {
        "model": "gpt-6.2-sol-2026-11-17", "status": "completed",
        "output": [{"type": "reasoning", "summary": [{"type": "summary_text", "text": "SECRET THOUGHT"}]},
                   {"type": "message", "content": [{"type": "output_text", "text": line}]}],
        "usage": {"input_tokens": 3100, "output_tokens": 4000, "output_tokens_details": {"reasoning_tokens": 3500},
                  "input_tokens_details": {"cached_tokens": 0}}}}, "error": None})
    check("OpenAI: final message read, reasoning summary excluded, reasoning tokens read",
          ro["text"] == line and ro["usage"]["reasoning_tokens"] == 3500)
    rt = P.parse_openai(cid_o, {"custom_id": cid_o, "response": {"status_code": 200, "body": {
        "status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}, "output": [], "usage": {}}}})
    check("OpenAI: cut-off response flagged as truncated", P.truncated(rt))
    rg = P.parse_google(cid_g, {"metadata": {"custom_id": cid_g}, "response": {
        "model_version": "gemini-4-hydrogen", "candidates": [{"finish_reason": "STOP", "content": {"parts": [
            {"text": "SECRET THOUGHT", "thought": True}, {"text": line}]}}],
        "usage_metadata": {"prompt_token_count": 2900, "candidates_token_count": 300, "thoughts_token_count": 2000}}})
    check("Google: thought parts excluded, thinking counted as output tokens",
          rg["text"] == line and rg["usage"]["output_tokens"] == 2300 and rg["usage"]["reasoning_tokens"] == 2000)
    rgt = P.parse_google(cid_g, {"metadata": {"custom_id": cid_g}, "response": {
        "candidates": [{"finish_reason": "MAX_TOKENS", "content": {"parts": []}}], "usage_metadata": {}}})
    check("Google: cut-off response flagged as truncated", P.truncated(rgt))
    ra = P.parse_anthropic(cid_s, {"custom_id": cid_s, "result": {"type": "succeeded", "message": {
        "stop_reason": "max_tokens", "content": [], "usage": {}}}})
    check("Anthropic: cut-off response flagged as truncated", P.truncated(ra))
    re_ = P.parse_anthropic(cid_s, {"custom_id": cid_s, "result": {"type": "errored", "error": {"type": "overloaded"}}})
    check("errors recorded, not crashed", re_["status"] == "errored" and re_["text"] == "")
    rf = P.parse_openai(cid_o, {"custom_id": cid_o, "response": {"status_code": 200, "body": {
        "status": "failed", "error": {"code": "server_error"}, "output": []}}})
    check("OpenAI: HTTP 200 with a failed response counts as errored (re-sendable)", rf["status"] == "errored")
    rr = P.parse_openai(cid_o, {"custom_id": cid_o, "response": {"status_code": 200, "body": {
        "status": "completed", "output": [{"type": "message", "content": [{"type": "refusal", "refusal": "no"}]}],
        "usage": {}}}})
    check("OpenAI: refusal content counted as a refusal", rr["status"] == "succeeded" and P.refused(rr))
    rb = P.parse_google(cid_g, {"metadata": {"custom_id": cid_g}, "response": {
        "prompt_feedback": {"block_reason": "SAFETY"}, "candidates": [], "usage_metadata": {}}})
    check("Google: blocked prompt counted as a refusal", rb["status"] == "succeeded" and P.refused(rb))
    check("Google: result without metadata matched by its position",
          P.google_id({"metadata": None}, 1, ["a", cid_g]) == cid_g and P.google_id({"metadata": {"custom_id": "x"}}, 0, None) == "x")

    # 4b. end to end on the samples key: save records, then grade them
    key = {json.loads(l)["scenario_id"]: json.loads(l) for l in open(scratch / "samples" / "answer_key.jsonl", encoding="utf-8")}
    k = key["S01"]
    good = f"ROOT_CAUSE: {k['category']} | SEGMENT: {k['segment']} | CONFIDENCE: 70"
    rc, _ = run(str(SRC / "run_batch.py"), "build", "--set", "study", "--work", str(scratch / "b_samples"),
                "--stimuli", str(scratch / "samples"), env=env)
    a2 = args_for("study", scratch / "b_samples", raw=scratch / "raw_samples")
    fake = P.parse_google(P.custom_id("S01", "P0", "gemini"), {"metadata": {}, "response": {
        "candidates": [{"finish_reason": "STOP", "content": {"parts": [{"text": "x", "thought": True}, {"text": good}]}}],
        "usage_metadata": {"prompt_token_count": 3000, "candidates_token_count": 100, "thoughts_token_count": 900}}})
    summary = RB.save_records(a2, "gemini", [fake])
    saved = json.loads((scratch / "raw_samples" / "S01__P0__gemini.json").read_text(encoding="utf-8"))
    g = grade_response(saved["text"], k)
    check("saved record grades correctly end to end", g["full_correct"] and saved["prompt_chars"] > 1000)
    check("collect summary lists the 19 requests that did not come back", len(summary["missing"]) == 19,
          str(len(summary["missing"])))

    # 4c. one-time re-send of failed requests (DESIGN.md section 11)
    ids = sorted(P.request_id("gemini", r) for r in RB.load_requests(a2, "gemini"))
    lost, failed = ids[1], ids[2]
    (scratch / "b_samples" / "gemini.collected.json").write_text(json.dumps(
        {"missing": [lost], "errored": [failed]}), encoding="utf-8")
    rc, out = run(str(SRC / "run_batch.py"), "submit", "--set", "study", "--work", str(scratch / "b_samples"),
                  "--retry", "--dry-run", env=env)
    gem = [l for l in out.splitlines() if l.startswith("gemini ")]
    check("re-send dry run selects only the 2 failed requests, sends nothing",
          rc == 0 and "RE-SEND" in out and gem and gem[0].split()[1] == "2" and "DRY RUN" in out, gem[0] if gem else out[-200:])
    check("re-send skips models whose first batch is not collected", "sonnet: first batch not collected yet" in out)
    (scratch / "raw_samples" / f"{failed}.json").write_text('{"status": "errored"}', encoding="utf-8")
    sid, fr, _ = failed.split("__")
    k2 = key[sid]
    ok2 = P.parse_google(failed, {"metadata": {}, "response": {
        "candidates": [{"finish_reason": "STOP", "content": {"parts": [
            {"text": f"ROOT_CAUSE: {k2['category']} | SEGMENT: {k2['segment']} | CONFIDENCE: 60"}]}}],
        "usage_metadata": {"prompt_token_count": 3000, "candidates_token_count": 50}}})
    a3 = args_for("study", scratch / "b_samples", raw=scratch / "raw_samples")
    a3.retry = True
    sm = RB.save_records(a3, "gemini", [ok2, fake], only={failed, lost})
    kept = (scratch / "raw_samples" / "_first_attempt" / f"{failed}.json").exists()
    now = json.loads((scratch / "raw_samples" / f"{failed}.json").read_text(encoding="utf-8"))
    check("re-send collect: replaces the failed file, keeps the first attempt, ignores other ids, lists what is still missing",
          kept and now["status"] == "succeeded" and sm["requests"] == 2 and sm["returned"] == 1 and sm["missing"] == [lost])
    (scratch / "b_samples" / "gemini.retry.submitted.json").write_text("{}", encoding="utf-8")
    rc, out = run(str(SRC / "run_batch.py"), "submit", "--set", "study", "--work", str(scratch / "b_samples"),
                  "--retry", "--dry-run", "--model", "gemini", env=env)
    check("a second re-send is refused", "already re-sent" in out)

    # 5. dry run with no keys
    rc, out = run(str(SRC / "run_batch.py"), "submit", "--set", "study", "--work", str(scratch / "b_study"), "--dry-run",
                  "--assume-output", "16000", env=env)
    check("budget guard blocks the study run if answers average 16,000 output tokens", rc != 0 and "ceiling" in out)
    rc, out = run(str(SRC / "run_batch.py"), "submit", "--set", "study", "--work", str(scratch / "b_study"), "--dry-run",
                  env=env)
    check("study submit --dry-run at the default estimate fits and sends nothing, with no API keys",
          rc == 0 and "DRY RUN" in out and "64,000" in out)
    print(out)
    rc, out = run(str(SRC / "smoke_test.py"), "--dry-run", env=env)
    check("smoke test --dry-run works with no API keys", rc == 0 and "DRY RUN" in out)
    rc, out = run(str(SRC / "run_batch.py"), "submit", "--set", "study", "--work", str(scratch / "b_study"), env=env)
    check("real study submit refuses unless the files sent are the locked ones",
          rc != 0 and ("not the frozen study request file" in out or "needs lock/freeze.json" in out
                       or "frozen files changed" in out), out.strip()[-120:])
    r = subprocess.run([PY, str(SRC / "run_batch.py"), "submit", "--set", "smoke", "--work", str(scratch / "b_smoke")],
                       input="no\n", capture_output=True, text=True, env=env, encoding="utf-8")
    check("real smoke submit asks first and sends nothing unless you type yes",
          r.returncode != 0 and "Type yes" in r.stdout and "Not sent" in (r.stdout + r.stderr))
    ledger_after = costs.LEDGER.read_text(encoding="utf-8") if costs.LEDGER.exists() else None
    check("no ledger rows were written by any test", ledger_after == ledger_before)
    check("real study stimuli, requests and lock files unchanged by the tests", real_files() == real_before)
    print(f"\n{'ALL TESTS PASSED' if not FAILS else 'FAILED: ' + ', '.join(FAILS)}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
