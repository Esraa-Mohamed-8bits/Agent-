"""Order cancellation: confirmation-gated, policy-checked, spoken outcome from the system.

SIMULATED LLM; real graph, real executor, real demo order book.
"""

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.graph import AgentDeps, build_graph
from app.agents.knowledge import lookup_order
from app.integrations.actions import ActionExecutor
from app.integrations.orders import OrderCancellationHandler
from tests.fakes import ScriptedLLM, text_reply, tool_call


@pytest.fixture
def agent_with_orders():
    def _make(*results):
        llm = ScriptedLLM(*results)
        deps = AgentDeps(
            llm=llm, actions=ActionExecutor({"cancel_order": OrderCancellationHandler()})
        )
        graph = build_graph(InMemorySaver())
        config = {"configurable": {"thread_id": "c", "deps": deps}}

        async def turn(text):
            events = [
                e async for e in graph.astream({"user_text": text}, config, stream_mode="custom")
            ]
            return events, (await graph.aget_state(config)).values

        return turn, llm

    return _make


async def test_processing_order_cancelled_only_after_yes(agent_with_orders):
    turn, llm = agent_with_orders(
        tool_call("propose_order_cancellation", {"order_id": "NV-10567"}),
        text_reply("متأكد إنك عايز تلغي الطلب NV-10567؟"),
    )
    _, state = await turn("عايز ألغي الطلب NV-10567")
    assert state["pending_action"]["kind"] == "cancel_order"
    assert lookup_order("NV-10567")["status"] == "قيد التجهيز"  # not cancelled yet

    events, state = await turn("أيوه")
    assert lookup_order("NV-10567")["status"] == "اتلغى"
    assert "NV-10567 اتلغى" in state["response_text"] and "7 أيام" in state["response_text"]
    assert len(llm.requests) == 2  # outcome spoken by the system


async def test_declined_cancellation_keeps_order(agent_with_orders):
    turn, _ = agent_with_orders(
        tool_call("propose_order_cancellation", {"order_id": "NV-10567"}),
        text_reply("ألغيه؟"),
    )
    await turn("ألغي NV-10567")
    _, state = await turn("لا خلاص")
    assert lookup_order("NV-10567")["status"] == "قيد التجهيز"
    assert state["response_text"].startswith("تمام، مش هلغي")


async def test_shipped_order_cannot_be_cancelled(agent_with_orders):
    turn, llm = agent_with_orders(
        tool_call("propose_order_cancellation", {"order_id": "NV-10234"}),
        text_reply("الطلب اتشحن، فتقدر ترجعه بعد الاستلام."),
    )
    _, state = await turn("ألغي NV-10234")
    tool_result = llm.requests[1][-1]["content"][0]["content"]
    assert "already_shipped" in tool_result
    assert state.get("pending_action") is None


async def test_space_inserted_between_preface_and_post_tool_text(agent_with_orders):
    turn, _ = agent_with_orders(
        tool_call("lookup_order", {"order_id": "NV-10567"}, preface="ثانية أشوفلك."),
        text_reply("طلبك قيد التجهيز."),
    )
    events, state = await turn("طلبي NV-10567 فين؟")
    streamed = "".join(e["text"] for e in events if e["type"] == "text_delta")
    assert streamed == "ثانية أشوفلك. طلبك قيد التجهيز."
    assert state["response_text"] == "ثانية أشوفلك. طلبك قيد التجهيز."
