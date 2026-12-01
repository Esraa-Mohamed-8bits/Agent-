"""Neurova AI evaluation harness.

    python evaluation/run_eval.py intent              # rule-based intent accuracy (offline)
    python evaluation/run_eval.py agent [--model M]   # real LLM through the full workflow
    python evaluation/run_eval.py stt DIR [--models a,b] [--tag synthetic|human]

Every run writes evaluation/results/<UTC timestamp>_<kind>/{results.json,summary.md}.
Results are produced by the real code paths (no mocks), except `intent`, which
needs no external service. Data provenance (synthetic TTS audio vs human
recordings) is recorded in each summary and must be kept when reporting.

Run from the repository root with the backend on the path:
    PYTHONPATH=backend python evaluation/run_eval.py ...
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

os.environ.setdefault("LOG_LEVEL", "WARNING")

ROOT = Path(__file__).resolve().parent
TESTSET = ROOT / "datasets" / "testset.json"
RESULTS = ROOT / "results"
PAUSE_S = float(os.environ.get("EVAL_PAUSE_S", "6"))  # free-tier tokens/minute budget


def load_testset() -> dict[str, Any]:
    return json.loads(TESTSET.read_text(encoding="utf-8"))


def out_dir(kind: str) -> Path:
    path = RESULTS / f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}_{kind}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def facts_ok(reply: str, groups: list[list[str]]) -> tuple[bool, list[list[str]]]:
    """Every group must have at least one alternative present (normalised text)."""
    from app.utils.arabic import normalize_for_matching

    text = normalize_for_matching(reply)
    missing = [g for g in groups if not any(normalize_for_matching(a) in text for a in g)]
    return not missing, missing


def invented_numbers(question: str, reply: str) -> list[str]:
    import re

    from app.utils.arabic import normalize_for_matching

    asked = set(re.findall(r"\d+", normalize_for_matching(question)))
    return [n for n in re.findall(r"\d+", normalize_for_matching(reply)) if n not in asked]


# Formal (MSA) words that sound wrong in an Egyptian customer-service reply.
MSA_WORDS = (
    "يستغرق",
    "تستغرق",
    "سيتواصل",
    "سيصل",
    "ستصل",
    "سيتم",
    "سوف",
    "يمكنك",
    "لديك",
    "لدينا",
    "الآن",
    "حاليا",
    "هذا",
    "هذه",
    "الذي",
    "التي",
    "ماذا",
    "لماذا",
    "كيف",
    "أين",
    "هل",
    "ليس",
    "نعتذر",
    "يرجى",
    "إذا",
)


def msa_words(reply: str) -> list[str]:
    from app.utils.arabic import normalize_for_matching

    vocab = {normalize_for_matching(w) for w in MSA_WORDS}
    found = []
    for token in normalize_for_matching(reply).split():
        # strip a leading conjunction (و/ف) or the Egyptian present prefix (ب: بيستغرق)
        base = token[1:] if token.startswith(("و", "ف", "ب")) and token[1:] in vocab else token
        if base in vocab:
            found.append(base)
    return found


def pct(part: int, whole: int) -> str:
    return f"{part}/{whole} ({100 * part / whole:.0f}%)" if whole else "–"


# ─── Intent (offline) ──────────────────────────────────────────────────────


def run_intent() -> None:
    from app.agents.intent import classify_intent

    rows = []
    for item in load_testset()["single_turn"]:
        predicted = classify_intent(item["text"]).value
        rows.append(
            {
                "id": item["id"],
                "dialect": item["dialect"],
                "expected": item["intent"],
                "predicted": predicted,
                "ok": predicted == item["intent"],
            }
        )
    path = out_dir("intent")
    (path / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2))
    lines = [
        "# Rule-based intent classification",
        "",
        "Offline; classifier `app.agents.intent.classify_intent` on the 30 test texts.",
        "",
        "| dialect | accuracy |",
        "|---|---|",
    ]
    for dialect in ("egyptian", "msa"):
        sub = [r for r in rows if r["dialect"] == dialect]
        lines.append(f"| {dialect} | {pct(sum(r['ok'] for r in sub), len(sub))} |")
    lines.append(f"| **all** | **{pct(sum(r['ok'] for r in rows), len(rows))}** |")
    lines += ["", "Misclassified:", ""]
    lines += [
        f"- {r['id']}: expected `{r['expected']}`, got `{r['predicted']}`"
        for r in rows
        if not r["ok"]
    ]
    (path / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


# ─── Agent (real LLM) ──────────────────────────────────────────────────────


async def make_service(model: str | None, no_fallback: bool = False):
    from app.agents.groq_llm import GroqLLM
    from app.core.config import Settings
    from app.integrations.actions import ActionExecutor
    from app.integrations.orders import OrderCancellationHandler
    from app.memory.store import ConversationStore
    from app.services.conversation_service import ConversationService
    from app.utils.latency import LatencyStats

    overrides = {"groq_api_key": os.environ.get("GROQ_API_KEY", "proxy-injected")}
    if model:
        overrides["groq_llm_model"] = model
    if no_fallback:
        overrides["groq_fallback_models"] = []
    settings = Settings(**overrides)
    store = ConversationStore(os.path.join(tempfile.mkdtemp(), "eval.sqlite3"))
    await store.open()
    llm = GroqLLM(settings)
    service = ConversationService(
        settings=settings,
        store=store,
        stt=None,
        llm=llm,
        actions=ActionExecutor({"cancel_order": OrderCancellationHandler()}, store),
        latency_stats=LatencyStats(),
    )
    return service, llm, store, settings


async def turn(service, conversation_id: str, text: str) -> dict[str, Any]:
    result: dict[str, Any] = {"tools": [], "errors": [], "reply": "", "metrics": {}}
    async for event in service.run_turn(conversation_id, text=text):
        kind = event["type"]
        if kind == "final":
            result["reply"] = event["text"]
        elif kind == "tool_call":
            result["tools"].append(event["name"])
        elif kind == "error":
            result["errors"].append(event["code"])
        elif kind == "turn_complete":
            result["metrics"] = event["metrics"]
            result["pending_action"] = event["pending_action"]
            result["models"] = event.get("models", [])
    return result


async def run_agent(
    model: str | None,
    ids: str | None = None,
    single_only: bool = False,
    no_fallback: bool = False,
) -> None:
    from app.agents.knowledge import lookup_order, reset_demo_orders
    from app.agents.validators import FALLBACK_REPLY

    data = load_testset()
    if ids:
        wanted = set(ids.split(","))
        data["single_turn"] = [i for i in data["single_turn"] if i["id"] in wanted]
    if single_only:
        data["multi_turn"] = []
    service, llm, store, settings = await make_service(model, no_fallback)
    single, multi = [], []
    try:
        for item in data["single_turn"]:
            reset_demo_orders()
            conv = (await service.create_conversation())["id"]
            r = await turn(service, conv, item["text"])
            facts_pass, missing = facts_ok(r["reply"], item.get("facts", []))
            tool_ok = item["tool"] is None or item["tool"] in r["tools"]
            forbidden = [t for t in item.get("forbid_tools", []) if t in r["tools"]]
            invented = [
                n
                for n in (
                    invented_numbers(item["text"], r["reply"])
                    if item.get("no_invented_numbers")
                    else []
                )
                if n not in item.get("allowed_numbers", [])
            ]
            usable = not r["errors"] and r["reply"] != FALLBACK_REPLY
            single.append(
                {
                    **{k: item[k] for k in ("id", "dialect", "text", "tool")},
                    "reply": r["reply"],
                    "tools_called": r["tools"],
                    "errors": r["errors"],
                    "facts_ok": facts_pass,
                    "missing_facts": missing,
                    "tool_ok": tool_ok,
                    "forbidden_tools_called": forbidden,
                    "invented_numbers": invented,
                    "pass": usable and facts_pass and tool_ok and not forbidden and not invented,
                    "models": r.get("models", []),
                    "msa_words": msa_words(r["reply"]) if item["dialect"] == "egyptian" else [],
                    "llm_first_token_ms": r["metrics"].get("llm_first_token_ms"),
                    "llm_total_ms": r["metrics"].get("llm_total_ms"),
                }
            )
            print(f"{item['id']}: {'PASS' if single[-1]['pass'] else 'FAIL'}  {r['reply'][:70]}")
            await asyncio.sleep(PAUSE_S)

        for scenario in data["multi_turn"]:
            reset_demo_orders()
            conv = (await service.create_conversation())["id"]
            replies, ok, models = [], True, []
            last: dict[str, Any] = {}
            for index, text in enumerate(scenario["turns"]):
                last = await turn(service, conv, text)
                replies.append(last["reply"])
                models.append(last.get("models", []))
                groups = scenario.get("turn_facts", {}).get(str(index))
                if groups and not facts_ok(last["reply"], groups)[0]:
                    ok = False
                if last["errors"]:
                    ok = False
                await asyncio.sleep(PAUSE_S)
            if "final_facts" in scenario and not facts_ok(replies[-1], scenario["final_facts"])[0]:
                ok = False
            for order_id, status in scenario.get("expect_order_status", {}).items():
                ok = ok and lookup_order(order_id)["status"] == status
            if expect := scenario.get("expect_pending"):
                pending = last.get("pending_action") or {}
                ok = (
                    ok
                    and pending.get("kind") == expect["kind"]
                    and pending.get("payload", {}).get("to", "").lower() == expect["to"]
                )
            multi.append(
                {
                    "id": scenario["id"],
                    "name": scenario["name"],
                    "turns": scenario["turns"],
                    "replies": replies,
                    "models": models,
                    "pass": ok,
                }
            )
            print(f"{scenario['id']}: {'PASS' if ok else 'FAIL'}")
    finally:
        await llm.aclose()
        await store.close()

    path = out_dir("agent")
    model_name = model or settings.groq_llm_model
    (path / "results.json").write_text(
        json.dumps(
            {"model": model_name, "single_turn": single, "multi_turn": multi},
            ensure_ascii=False,
            indent=2,
        )
    )
    tool_items = [s for s in single if s["tool"]]
    egyptian = [s for s in single if s["dialect"] == "egyptian"]
    primary = [s for s in single if s["models"] and all(m == model_name for m in s["models"])]
    fact_items = [s for s in single if load_lookup(data, s["id"]).get("facts")]
    ttft = sorted(s["llm_first_token_ms"] for s in single if s["llm_first_token_ms"] is not None)
    lines = [
        f"# Agent evaluation — `{model_name}` (real Groq calls, text input)",
        "",
        f"Run at {datetime.now(UTC).isoformat(timespec='seconds')}. One run per item; automatic checks "
        "(see testset.json `_doc`). Rate-limit fallback to other models was enabled, as in production.",
        "",
        "| metric | egyptian | msa | all |",
        "|---|---|---|---|",
    ]
    for label, key in (
        ("overall pass", "pass"),
        ("facts correct", "facts_ok"),
        ("tool selection", "tool_ok"),
    ):
        row = [label]
        for dialect in ("egyptian", "msa", None):
            pool = [s for s in single if dialect is None or s["dialect"] == dialect]
            if key == "tool_ok":
                pool = [s for s in pool if s["tool"]]
            if key == "facts_ok":
                pool = [s for s in pool if load_lookup(data, s["id"]).get("facts")]
            row.append(pct(sum(bool(s[key]) for s in pool), len(pool)))
        lines.append("| " + " | ".join(row) + " |")
    lines += [
        "",
        f"- Tool-required items with the right tool called: {pct(sum(s['tool_ok'] for s in tool_items), len(tool_items))}",
        f"- Items with fact checks passing: {pct(sum(s['facts_ok'] for s in fact_items), len(fact_items))}",
        f"- Forbidden tool calls: {sum(bool(s['forbidden_tools_called']) for s in single)}",
        f"- Replies with invented numbers (where checked): {sum(bool(s['invented_numbers']) for s in single)}",
        f"- Errors (e.g. all models rate-limited): {sum(bool(s['errors']) for s in single)}",
        f"- Multi-turn context scenarios passed: {pct(sum(m['pass'] for m in multi), len(multi))}",
        f"- Replies to Egyptian questions containing MSA words: "
        f"{pct(sum(bool(s['msa_words']) for s in egyptian), len(egyptian))} "
        f"(words: {sorted({w for s in egyptian for w in s['msa_words']})})",
        f"- Single-turn items answered only by the primary model: {pct(len(primary), len(single))}; "
        f"pass rate on those: {pct(sum(s['pass'] for s in primary), len(primary))}",
        f"- LLM time to first token (ms): median {statistics.median(ttft):.0f}, "
        f"p90 {ttft[int(0.9 * (len(ttft) - 1))]:.0f}"
        if ttft
        else "",
        "",
        "## Failures",
        "",
    ]
    for s in single:
        if not s["pass"]:
            why = []
            if s["missing_facts"]:
                why.append(f"missing {s['missing_facts']}")
            if not s["tool_ok"]:
                why.append(f"expected tool `{s['tool']}`, called {s['tools_called']}")
            if s["forbidden_tools_called"]:
                why.append(f"forbidden {s['forbidden_tools_called']}")
            if s["invented_numbers"]:
                why.append(f"invented numbers {s['invented_numbers']}")
            if s["errors"]:
                why.append(f"errors {s['errors']}")
            lines.append(
                f"- **{s['id']}** {s['text']} → {s['reply']} — {'; '.join(why) or 'fallback reply'}"
                f" (models: {', '.join(s['models'])})"
            )
    for m in multi:
        if not m["pass"]:
            lines.append(
                f"- **{m['id']}** ({m['name']}): "
                + " ⟶ ".join(m["replies"])
                + f" (models per turn: {m['models']})"
            )
    (path / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def load_lookup(data: dict[str, Any], item_id: str) -> dict[str, Any]:
    return next(i for i in data["single_turn"] if i["id"] == item_id)


# ─── STT (real Whisper) ───────────────────────────────────────────────────


async def run_stt(directory: Path, models: list[str], tag: str) -> None:
    from app.speech.stt.groq_whisper import GroqWhisperSTT
    from app.utils.arabic import word_error_rate
    from app.utils.audio import wav_to_pcm16

    texts = {i["id"]: i for i in load_testset()["single_turn"]}
    clips = sorted(directory.glob("*.wav"))
    path = out_dir(f"stt_{tag}")
    partial = path / "partial.json"
    rows: list[dict[str, Any]] = []
    for model in models:
        stt = GroqWhisperSTT(os.environ.get("GROQ_API_KEY", "proxy-injected"), model)
        for clip in clips:
            item_id = clip.stem.split("__")[0]
            if item_id not in texts:
                continue
            wav = clip.read_bytes()
            result = await transcribe_with_retry(stt, wav, wav_to_pcm16(wav).duration_s)
            rows.append(
                {
                    "model": model,
                    "clip": clip.name,
                    "id": item_id,
                    "dialect": texts[item_id]["dialect"],
                    "reference": texts[item_id]["text"],
                    "hypothesis": result.text,
                    "latency_ms": result.latency_ms,
                    "wer": word_error_rate(texts[item_id]["text"], result.text),
                }
            )
            partial.write_text(json.dumps(rows, ensure_ascii=False))  # survive interruptions
            await asyncio.sleep(3.5)  # free tier: requests and audio-seconds per minute/hour
        await stt.aclose()

    (path / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2))
    partial.unlink(missing_ok=True)
    lines = [
        f"# Speech-to-text WER — {tag} audio",
        "",
        f"{len(clips)} clips from `{directory}`. WER on normalised Arabic (alef/yaa/taa-marbuta "
        "folding, no diacritics or punctuation). Corpus WER = total edits / total reference words.",
        "",
        "| model | dialect | clips | mean WER | corpus WER | median latency ms |",
        "|---|---|---|---|---|---|",
    ]
    from app.utils.arabic import tokenize

    for model in models:
        for dialect in ("egyptian", "msa", None):
            sub = [
                r
                for r in rows
                if r["model"] == model and (dialect is None or r["dialect"] == dialect)
            ]
            if not sub:
                continue
            words = sum(len(tokenize(r["reference"])) for r in sub)
            edits = sum(r["wer"] * len(tokenize(r["reference"])) for r in sub)
            lines.append(
                f"| {model} | {dialect or '**all**'} | {len(sub)} | "
                f"{statistics.mean(r['wer'] for r in sub):.3f} | {edits / words:.3f} | "
                f"{statistics.median(r['latency_ms'] for r in sub):.0f} |"
            )
    worst = sorted(rows, key=lambda r: -r["wer"])[:8]
    lines += ["", "Highest-error clips:", ""]
    lines += [
        f"- {r['model']} {r['clip']}: WER {r['wer']:.2f} — ref «{r['reference']}» → «{r['hypothesis']}»"
        for r in worst
    ]
    (path / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


async def transcribe_with_retry(stt, wav: bytes, seconds: float, attempts: int = 8):
    """Free-tier 429s are expected on long runs: wait and retry instead of aborting."""
    from app.core.errors import ExternalServiceError

    for attempt in range(attempts):
        try:
            return await stt.transcribe(wav, seconds)
        except ExternalServiceError as exc:
            if "429" not in exc.detail or attempt == attempts - 1:
                raise
            wait = 15 * (attempt + 1)
            print(f"  rate limited, waiting {wait}s", flush=True)
            await asyncio.sleep(wait)
    raise RuntimeError("unreachable")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="kind", required=True)
    sub.add_parser("intent")
    agent = sub.add_parser("agent")
    agent.add_argument("--model")
    agent.add_argument("--ids", help="comma-separated item ids to run (default: all)")
    agent.add_argument("--single-only", action="store_true", help="skip multi-turn scenarios")
    agent.add_argument("--no-fallback", action="store_true", help="measure the given model alone")
    stt = sub.add_parser("stt")
    stt.add_argument("directory", type=Path)
    stt.add_argument("--models", default="whisper-large-v3-turbo,whisper-large-v3")
    stt.add_argument("--tag", default="synthetic")
    args = parser.parse_args()
    if args.kind == "intent":
        run_intent()
    elif args.kind == "agent":
        asyncio.run(run_agent(args.model, args.ids, args.single_only, args.no_fallback))
    else:
        asyncio.run(run_stt(args.directory, args.models.split(","), args.tag))


if __name__ == "__main__":
    sys.exit(main())
