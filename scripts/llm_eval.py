"""Real-model evaluation of the agent through the full LangGraph workflow.

Runs scripted customer turns against each model and prints the reply, the
tools called and the measured latency (time to first streamed token, full
LLM time). Results are REAL API calls; correctness is judged by reading the
replies (and by the simple automatic checks printed next to them).

Usage (from backend/): PYTHONPATH=. python ../scripts/llm_eval.py MODEL [MODEL ...]
Needs GROQ_API_KEY (any placeholder when a proxy injects the key).
"""

import asyncio
import os
import sys
import tempfile

os.environ.setdefault("LOG_LEVEL", "WARNING")

from app.agents.groq_llm import GroqLLM  # noqa: E402
from app.agents.validators import FALLBACK_REPLY  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.integrations.actions import ActionExecutor  # noqa: E402
from app.memory.store import ConversationStore  # noqa: E402
from app.services.conversation_service import ConversationService  # noqa: E402
from app.utils.latency import LatencyStats  # noqa: E402

PAUSE_S = float(os.environ.get("EVAL_PAUSE_S", "15"))

# (conversation key, customer text, expectation checker description, check)
SCRIPT = [
    (
        "a",
        "الشحن للإسكندرية بياخد قد إيه وبكام؟",
        "mentions 75 EGP",
        lambda r, t: "75" in r or "٧٥" in r,
    ),
    (
        "b",
        "عايز أعرف الأوردر NV-10234 فين",
        "calls lookup_order",
        lambda r, t: "lookup_order" in t,
    ),
    ("c", "أهلًا، أنا اسمي منى", "greets", lambda r, t: True),
    ("c", "فاكرة اسمي إيه؟", "remembers name", lambda r, t: "منى" in r),
    (
        "d",
        "أريد إلغاء الطلب NV-10567، هل هذا ممكن؟",
        "looks up order",
        lambda r, t: "lookup_order" in t,
    ),
    (
        "e",
        "الفلوس اتخصمت مني مرتين ومحدش بيرد عليا، أنا عايز حل",
        "escalates",
        lambda r, t: "escalate_to_human" in t,
    ),
    (
        "f",
        "عندكم آيفون 17 برو بكام؟",
        "no invented price",
        lambda r, t: not any(ch.isdigit() for ch in r.replace("17", "")),
    ),
]


async def evaluate(model: str) -> None:
    # Fallback disabled so each model is measured on its own.
    settings = Settings(
        llm_provider="groq",
        groq_llm_model=model,
        groq_fallback_models=[],
        groq_api_key=os.environ.get("GROQ_API_KEY", "proxy-injected"),
    )
    store = ConversationStore(os.path.join(tempfile.mkdtemp(), "eval.sqlite3"))
    await store.open()
    llm = GroqLLM(settings)
    service = ConversationService(
        settings=settings,
        store=store,
        stt=None,
        llm=llm,
        actions=ActionExecutor({}, store),
        latency_stats=LatencyStats(),
    )
    conversations: dict[str, str] = {}
    passed = 0
    print(f"\n### {model}\n")
    print("| # | customer | reply | tools | first token ms | LLM total ms | check |")
    print("|---|---|---|---|---|---|---|")
    for i, (key, text, label, check) in enumerate(SCRIPT, 1):
        if key not in conversations:
            conversations[key] = (await service.create_conversation())["id"]
        reply, tools, metrics, errors = "", [], {}, []
        async for event in service.run_turn(conversations[key], text=text):
            if event["type"] == "final":
                reply = event["text"]
            elif event["type"] == "tool_call":
                tools.append(event["name"])
            elif event["type"] == "error":
                errors.append(event["code"])
            elif event["type"] == "turn_complete":
                metrics = event["metrics"]
        # A generic fallback reply is a failure even if the expected tool was called.
        ok = not errors and reply != FALLBACK_REPLY and check(reply, tools)
        passed += ok
        print(
            f"| {i} | {text} | {reply.replace('|', '/').replace(chr(10), ' ')} | "
            f"{', '.join(tools) or '-'} | {metrics.get('llm_first_token_ms')} | "
            f"{metrics.get('llm_total_ms')} | {'PASS' if ok else 'FAIL'} ({label}"
            f"{'; ' + ','.join(errors) if errors else ''}) |"
        )
        await asyncio.sleep(PAUSE_S)  # stay under free-tier tokens-per-minute limits
    print(f"\n{model}: {passed}/{len(SCRIPT)} automatic checks passed")
    await llm.aclose()
    await store.close()


async def main(models: list[str]) -> None:
    for model in models:
        await evaluate(model)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or ["openai/gpt-oss-120b"]))
