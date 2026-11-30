"""Simulated agent-workflow tests (scripted LLM, no network)."""

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.graph import AgentDeps, build_graph
from tests.fakes import MemoryEscalations, RecordingActions, ScriptedLLM, text_reply, tool_call


@pytest.fixture
def make_agent():
    def _make(*results, actions=None):
        llm = ScriptedLLM(*results)
        deps = AgentDeps(
            llm=llm,
            actions=actions or RecordingActions(),
            escalations=MemoryEscalations(),
            history_max_turns=4,
        )
        graph = build_graph(InMemorySaver())
        config = {"configurable": {"thread_id": "conv-1", "deps": deps}}

        async def turn(text="", decision=None):
            events = []
            async for event in graph.astream(
                {"user_text": text, "confirm_decision": decision}, config, stream_mode="custom"
            ):
                events.append(event)
            state = (await graph.aget_state(config)).values
            return events, state

        return turn, llm, deps

    return _make


async def test_single_turn_one_llm_call_and_streamed_text(make_agent):
    turn, llm, _ = make_agent(text_reply("أهلًا بيك في نيوروفا! أقدر أساعدك إزاي؟"))
    events, state = await turn("السلام عليكم")
    assert len(llm.requests) == 1
    streamed = "".join(e["text"] for e in events if e["type"] == "text_delta")
    assert streamed == "أهلًا بيك في نيوروفا! أقدر أساعدك إزاي؟"
    assert events[-1]["type"] == "final"
    assert state["intent"] == "greeting"
    assert [m["role"] for m in state["messages"]] == ["user", "assistant"]


async def test_order_lookup_tool_round_trip(make_agent):
    turn, llm, _ = make_agent(
        tool_call("lookup_order", {"order_id": "nv 10234"}),
        text_reply("طلبك NV-10234 اتشحن وهيوصل خلال يومين عمل."),
    )
    events, state = await turn("عايز أعرف الأوردر NV-10234 فين")
    assert len(llm.requests) == 2
    tool_result = llm.requests[1][-1]["content"][0]
    assert tool_result["type"] == "tool_result" and "اتشحن" in tool_result["content"]
    assert state["customer_profile"]["order_id"] == "NV-10234"
    assert state["response_text"].startswith("طلبك NV-10234")


async def test_context_retained_across_turns(make_agent):
    turn, llm, _ = make_agent(
        tool_call(
            "save_customer_info",
            {"name": "أحمد", "email": None, "phone": None, "order_id": None, "issue_summary": None},
        ),
        text_reply("أهلًا يا أحمد."),
        text_reply("أكيد يا أحمد."),
    )
    await turn("أنا اسمي أحمد")
    _, state = await turn("ممكن سؤال تاني؟")
    second_request = llm.requests[-1]
    assert any("أحمد" in str(m["content"]) for m in second_request[:-1])
    assert state["customer_profile"]["name"] == "أحمد"


async def test_email_requires_confirmation_then_sends(make_agent):
    actions = RecordingActions()
    turn, llm, _ = make_agent(
        tool_call(
            "propose_email",
            {
                "to": "Customer@Example.com",
                "subject": "تأكيد",
                "body": "تم استلام طلبك",
                "kind": "confirmation",
            },
        ),
        text_reply("جهزت الإيميل على customer@example.com، أبعته؟"),
        actions=actions,
    )
    events, state = await turn("ابعتلي تأكيد على الإيميل")
    assert actions.executed == []  # nothing sent yet
    assert state["pending_action"]["kind"] == "email"
    assert any(e["type"] == "pending_action" for e in events)

    events, state = await turn("أيوه ابعت")
    assert len(actions.executed) == 1  # sent only after "yes"
    assert len(llm.requests) == 2  # confirmation needed no LLM call
    assert state["pending_action"] is None
    assert any(e["type"] == "action_result" and e["status"] == "sent" for e in events)


async def test_email_declined_is_not_sent(make_agent):
    actions = RecordingActions()
    turn, _, _ = make_agent(
        tool_call("propose_telegram", {"message": "طلبك اتشحن", "kind": "update"}),
        text_reply("أبعت الرسالة على تليجرام؟"),
        actions=actions,
    )
    await turn("ابعتلي على تليجرام")
    _, state = await turn("لا مش دلوقتي")
    assert actions.executed == [] and state["pending_action"] is None


async def test_ui_button_confirmation(make_agent):
    actions = RecordingActions()
    turn, _, _ = make_agent(
        tool_call("propose_telegram", {"message": "تحديث", "kind": "update"}),
        text_reply("أبعتها؟"),
        actions=actions,
    )
    await turn("ابعت تحديث على تليجرام")
    await turn(decision="yes")
    assert len(actions.executed) == 1


async def test_invalid_email_rejected_by_tool_validation(make_agent):
    turn, llm, _ = make_agent(
        tool_call(
            "propose_email", {"to": "not-an-email", "subject": "x", "body": "y", "kind": "other"}
        ),
        text_reply("الإيميل مش صحيح، ممكن تقولهولي تاني؟"),
    )
    _, state = await turn("ابعت على not-an-email")
    result = llm.requests[1][-1]["content"][0]
    assert result.get("is_error") is True
    assert state.get("pending_action") is None


async def test_escalation_creates_ticket(make_agent):
    turn, _, deps = make_agent(
        tool_call(
            "escalate_to_human",
            {"reason": "خصم مرتين", "summary": "العميل اتخصم مرتين", "priority": "high"},
        ),
        text_reply("حولتك لموظف وهيتواصل معاك."),
    )
    events, state = await turn("الفلوس اتخصمت مرتين وعايز أكلم حد")
    assert state["escalation"]["ticket_id"].startswith("ESC-")
    assert len(deps.escalations.tickets) == 1
    assert any(e["type"] == "escalated" for e in events)


async def test_llm_failure_yields_spoken_apology_and_valid_history(make_agent):
    from app.core.errors import ExternalServiceError

    class FailingLLM:
        async def stream_turn(self, *a, **k):
            raise ExternalServiceError("down")

    turn, _, deps = make_agent()
    deps.llm = FailingLLM()
    events, state = await turn("مرحبا")
    assert any(e["type"] == "error" for e in events)
    assert state["messages"][-1]["role"] == "assistant"
    assert state["response_text"]


async def test_thinking_blocks_stripped_and_history_trimmed(make_agent):
    from app.agents.llm import LLMResult

    replies = [
        LLMResult(
            content=[
                {"type": "thinking", "thinking": "", "signature": "s"},
                {"type": "text", "text": f"رد {i}"},
            ],
            text=f"رد {i}",
            stop_reason="end_turn",
        )
        for i in range(8)
    ]
    turn, llm, _ = make_agent(*replies)
    for i in range(8):
        await turn(f"سؤال {i}")
    last_request = llm.requests[-1]
    assert all(
        b.get("type") != "thinking"
        for m in last_request
        if isinstance(m["content"], list)
        for b in m["content"]
    )
    user_turns = [m for m in last_request if m["role"] == "user"]
    assert len(user_turns) <= 6  # max_turns=4, batch trim at 1.5x
    assert last_request[0]["role"] == "user"
