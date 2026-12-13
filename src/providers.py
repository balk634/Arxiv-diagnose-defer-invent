"""Provider-specific request building and result reading.

Building and parsing are pure functions (no network, no keys), so they are tested offline.
Network functions (`client`, `submit`, `status`, `fetch_results`, `send_one`) are used only by the scripts the owner runs.
They never read, print or store an API key: each SDK reads its own environment variable at send time.

Every request uses the same settings for all three models: one user turn, the shared system prompt, high reasoning
effort, the output-token cap from config/models.yaml (64,000, reasoning included), no temperature or top_p, no tools.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load((ROOT / "config" / "models.yaml").read_text(encoding="utf-8"))
MODELS = CONFIG["models"]
MAX_OUT = CONFIG["generation"]["max_output_tokens"]


def custom_id(scenario_id: str, framing: str, model: str) -> str:
    return f"{scenario_id}__{framing}__{model}"


def split_id(cid: str) -> tuple[str, str, str]:
    s, f, m = cid.split("__")
    return s, f, m


# ----------------------------------------------------------------------------- request building (offline)
def build_request(model: str, cid: str, system: str, user: str, max_out: int = MAX_OUT) -> dict:
    """One request in the provider's own batch format."""
    cfg = MODELS[model]
    p = cfg["provider"]
    if p == "anthropic":
        return {"custom_id": cid, "params": {
            "model": cfg["model_id"], "max_tokens": max_out, "system": system,
            "messages": [{"role": "user", "content": user}],
            "output_config": {"effort": "high"}}}
    if p == "openai":
        return {"custom_id": cid, "method": "POST", "url": "/v1/responses", "body": {
            "model": cfg["model_id"],
            # On GPT-6.2 top-level `instructions` are appended AFTER the input and never cached (OpenAI prompt-caching
            # guide). A developer message first keeps the instructions-then-data order the other two models get.
            "input": [{"role": "developer", "content": system}, {"role": "user", "content": user}],
            "reasoning": {"effort": "high"}, "max_output_tokens": max_out, "store": False}}
    if p == "google":
        return {"contents": [{"role": "user", "parts": [{"text": user}]}],
                "metadata": {"custom_id": cid},
                "config": {"system_instruction": {"parts": [{"text": system}]},
                           "max_output_tokens": max_out,
                           "thinking_config": {"thinking_level": "HIGH"}}}
    raise ValueError(p)


def request_id(model: str, req: dict) -> str:
    return req["metadata"]["custom_id"] if MODELS[model]["provider"] == "google" else req["custom_id"]


def request_max_out(model: str, req: dict) -> int:
    """The output-token cap written into a request."""
    p = MODELS[model]["provider"]
    if p == "anthropic":
        return req["params"]["max_tokens"]
    if p == "openai":
        return req["body"]["max_output_tokens"]
    return req["config"]["max_output_tokens"]


def request_text(model: str, req: dict) -> str:
    """All prompt text in a request (system + user), used for input-token estimates."""
    p = MODELS[model]["provider"]
    if p == "anthropic":
        return req["params"]["system"] + req["params"]["messages"][0]["content"]
    if p == "openai":
        return req["body"]["input"][0]["content"] + req["body"]["input"][1]["content"]
    return req["config"]["system_instruction"]["parts"][0]["text"] + req["contents"][0]["parts"][0]["text"]


def validate_request(model: str, req: dict) -> None:
    """Offline schema check with each provider's installed SDK types where they exist."""
    p = MODELS[model]["provider"]
    if p == "google":
        from google.genai import types
        types.InlinedRequest.model_validate(req)
    elif p == "anthropic":
        from anthropic.types.message_create_params import MessageCreateParamsNonStreaming as P
        unknown = set(req["params"]) - set(P.__annotations__)
        if unknown:
            raise ValueError(f"unknown Anthropic params: {unknown}")
    elif p == "openai":
        from openai.types.responses import response_create_params as R
        unknown = set(req["body"]) - set(R.ResponseCreateParamsBase.__annotations__)
        if unknown:
            raise ValueError(f"unknown OpenAI params: {unknown}")


# ----------------------------------------------------------------------------- result parsing (offline)
def _empty(cid, model):
    s, f, m = split_id(cid)
    return {"custom_id": cid, "scenario_id": s, "framing": f, "model": m, "provider": MODELS[model]["provider"],
            "model_version": None, "status": None, "stop_reason": None, "text": "", "error": None,
            "usage": {"input_tokens": 0, "output_tokens": 0, "reasoning_tokens": None, "cached_input_tokens": 0}}


def parse_anthropic(cid: str, result: dict) -> dict:
    """`result` is one Message Batches result as a dict: {custom_id, result: {type, message|error}}."""
    out = _empty(cid, split_id(cid)[2])
    r = result["result"]
    out["status"] = r["type"]
    if r["type"] != "succeeded":
        out["error"] = json.dumps(r.get("error"), default=str)
        return out
    msg = r["message"]
    out["model_version"] = msg.get("model")
    out["stop_reason"] = msg.get("stop_reason")
    out["text"] = "".join(b.get("text", "") for b in msg["content"] if b.get("type") == "text")
    u = msg.get("usage", {})
    out["usage"] = {"input_tokens": (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0)
                    + (u.get("cache_creation_input_tokens") or 0),
                    "output_tokens": u.get("output_tokens") or 0,
                    "reasoning_tokens": None,          # included in output_tokens; not reported separately
                    "cached_input_tokens": u.get("cache_read_input_tokens") or 0}
    return out


def parse_openai(cid: str, line: dict) -> dict:
    """`line` is one line of the Batch output or error file."""
    out = _empty(cid, split_id(cid)[2])
    resp = line.get("response") or {}
    if line.get("error") or resp.get("status_code") != 200:
        out["status"] = "errored"
        out["error"] = json.dumps(line.get("error") or resp.get("body"), default=str)
        return out
    body = resp["body"] or {}
    if body.get("status") in ("failed", "cancelled"):      # HTTP 200 but the response itself failed: re-sendable
        out["status"] = "errored"
        out["error"] = json.dumps(body.get("error") or body.get("status"), default=str)
        return out
    out["status"] = "succeeded"
    out["model_version"] = body.get("model")
    out["stop_reason"] = body.get("status") if body.get("status") != "incomplete" else \
        "incomplete:" + str((body.get("incomplete_details") or {}).get("reason"))
    parts, refusal = [], False
    for item in body.get("output") or []:
        if item.get("type") == "message":
            for c in item.get("content") or []:
                if c.get("type") == "output_text":
                    parts.append(c.get("text") or "")
                elif c.get("type") == "refusal":
                    refusal = True
    out["text"] = "".join(parts)
    if refusal and not out["text"].strip():
        out["stop_reason"] = "refusal"
    u = body.get("usage", {})
    out["usage"] = {"input_tokens": u.get("input_tokens") or 0, "output_tokens": u.get("output_tokens") or 0,
                    "reasoning_tokens": (u.get("output_tokens_details") or {}).get("reasoning_tokens"),
                    "cached_input_tokens": (u.get("input_tokens_details") or {}).get("cached_tokens") or 0}
    return out


def parse_google(cid: str, item: dict) -> dict:
    """`item` is one inlined batch response as a dict: {metadata, response|error}. Thought parts are excluded."""
    out = _empty(cid, split_id(cid)[2])
    if item.get("error") or not item.get("response"):
        out["status"] = "errored"
        out["error"] = json.dumps(item.get("error"), default=str)
        return out
    resp = item["response"]
    out["status"] = "succeeded"
    out["model_version"] = resp.get("model_version")
    cands = resp.get("candidates") or []
    block = (resp.get("prompt_feedback") or {}).get("block_reason")
    if block and not cands:                                   # the prompt itself was blocked: no answer at all
        out["stop_reason"] = "blocked:" + str(block)
    if cands:
        out["stop_reason"] = str(cands[0].get("finish_reason"))
        parts = (cands[0].get("content") or {}).get("parts") or []
        out["text"] = "".join(p.get("text") or "" for p in parts if not p.get("thought"))
    u = resp.get("usage_metadata") or {}
    thoughts = u.get("thoughts_token_count") or 0
    out["usage"] = {"input_tokens": u.get("prompt_token_count") or 0,
                    "output_tokens": (u.get("candidates_token_count") or 0) + thoughts,
                    "reasoning_tokens": thoughts,
                    "cached_input_tokens": u.get("cached_content_token_count") or 0}
    return out


def refused(rec: dict) -> bool:
    """Provider-side safety stop: Anthropic "refusal", OpenAI "incomplete:content_filter", Gemini "SAFETY" and
    related finish reasons. Graded like any answer without a valid answer line; listed separately for the paper."""
    sr = str(rec.get("stop_reason") or "").lower().replace("finishreason.", "")
    return (sr == "refusal" or "content_filter" in sr or sr.startswith("blocked:")
            or sr in ("safety", "prohibited_content", "blocklist", "spii", "recitation", "image_safety"))


def truncated(rec: dict) -> bool:
    sr = str(rec.get("stop_reason") or "").lower()
    return sr in ("max_tokens",) or "max_output_tokens" in sr or sr.endswith("max_tokens")


# ----------------------------------------------------------------------------- network (owner runs these)
def client(provider: str):
    """SDK client. Each SDK reads its own key from the environment; this code never touches the key."""
    env = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "google": "GEMINI_API_KEY"}[provider]
    if not os.environ.get(env):
        raise SystemExit(f"{env} is not set in this terminal. Set it as a user environment variable, then reopen the terminal.")
    if provider == "anthropic":
        import anthropic
        return anthropic.Anthropic()
    if provider == "openai":
        import openai
        return openai.OpenAI()
    from google import genai
    return genai.Client()


def submit(model: str, requests: list[dict], label: str, work_dir: Path) -> str:
    p = MODELS[model]["provider"]
    c = client(p)
    if p == "anthropic":
        return c.messages.batches.create(requests=requests).id
    if p == "openai":
        f = work_dir / f"{model}_openai_input.jsonl"
        f.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in requests), encoding="utf-8")
        with open(f, "rb") as fh:
            up = c.files.create(file=fh, purpose="batch")
        return c.batches.create(input_file_id=up.id, endpoint="/v1/responses", completion_window="24h",
                                metadata={"label": label}).id
    job = c.batches.create(model=MODELS[model]["model_id"], src=requests, config={"display_name": label})
    return job.name


def status(model: str, batch_id: str) -> tuple[bool, str]:
    """(finished?, human-readable status)."""
    p = MODELS[model]["provider"]
    c = client(p)
    if p == "anthropic":
        b = c.messages.batches.retrieve(batch_id)
        return b.processing_status == "ended", f"{b.processing_status} {b.request_counts}"
    if p == "openai":
        b = c.batches.retrieve(batch_id)
        return b.status in ("completed", "failed", "expired", "cancelled"), f"{b.status} {b.request_counts}"
    b = c.batches.get(name=batch_id)
    st = b.state.name
    return st in ("JOB_STATE_SUCCEEDED", "JOB_STATE_FAILED", "JOB_STATE_CANCELLED", "JOB_STATE_EXPIRED"), st


def fetch_results(model: str, batch_id: str, sent_ids: list[str] | None = None) -> list[dict]:
    """Parsed records for every result of a finished batch, each with the provider's full raw result under "raw"
    (kept for the audit trail: thinking-block presence, every usage field, finish details).
    sent_ids: the request ids in the order they were sent. Gemini returns inlined results in request order, so a
    result whose metadata went missing is matched by position."""
    p = MODELS[model]["provider"]
    c = client(p)
    recs = []
    if p == "anthropic":
        for r in c.messages.batches.results(batch_id):
            d = r.model_dump(mode="json")
            recs.append({**parse_anthropic(d["custom_id"], d), "raw": d})
    elif p == "openai":
        b = c.batches.retrieve(batch_id)
        for fid in (b.output_file_id, b.error_file_id):
            if fid:
                for line in c.files.content(fid).text.splitlines():
                    if line.strip():
                        d = json.loads(line)
                        recs.append({**parse_openai(d["custom_id"], d), "raw": d})
    else:
        b = c.batches.get(name=batch_id)
        items = (b.dest.inlined_responses or []) if b.dest else []
        for i, item in enumerate(items):
            d = item.model_dump(mode="json")
            recs.append({**parse_google(google_id(d, i, sent_ids), d), "raw": d})
    return recs


def google_id(d: dict, i: int, sent_ids: list[str] | None) -> str:
    cid = (d.get("metadata") or {}).get("custom_id")
    if cid:
        return cid
    if sent_ids and i < len(sent_ids):
        return sent_ids[i]
    raise SystemExit(f"STOP: Gemini result {i} has no custom_id and the sent order is unknown. Nothing was lost: "
                     "the results stay downloadable; ask for help before collecting again.")


def send_one(model: str, req: dict) -> dict:
    """One synchronous call (smoke test only). Same settings as the batch request."""
    p = MODELS[model]["provider"]
    c = client(p)
    cid = request_id(model, req)
    if p == "anthropic":
        with c.messages.stream(**req["params"]) as st:      # streamed: a long answer must not hit a request timeout
            m = st.get_final_message()
        d = {"custom_id": cid, "result": {"type": "succeeded", "message": m.model_dump(mode="json")}}
        return {**parse_anthropic(cid, d), "raw": d}
    if p == "openai":
        r = c.responses.create(**req["body"], timeout=1800)
        d = {"custom_id": cid, "response": {"status_code": 200, "body": r.model_dump(mode="json")}}
        return {**parse_openai(cid, d), "raw": d}
    from google.genai import types
    r = c.models.generate_content(model=MODELS[model]["model_id"], contents=req["contents"],
                                  config=types.GenerateContentConfig(**req["config"]))
    d = {"metadata": {"custom_id": cid}, "response": r.model_dump(mode="json")}
    return {**parse_google(cid, d), "raw": d}


def thinking_seen(rec: dict) -> str:
    """Evidence that the model reasoned before answering, from the raw response."""
    if rec["usage"].get("reasoning_tokens"):
        return f"yes ({rec['usage']['reasoning_tokens']} reasoning tokens)"
    msg = ((rec.get("raw") or {}).get("result") or {}).get("message") or {}
    blocks = [b for b in msg.get("content") or [] if b.get("type") in ("thinking", "redacted_thinking")]
    if blocks:
        return f"yes ({len(blocks)} thinking block(s); Anthropic counts thinking inside output tokens)"
    return "NO thinking seen"
