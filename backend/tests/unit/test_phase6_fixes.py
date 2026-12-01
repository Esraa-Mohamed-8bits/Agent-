"""Fixes driven by the Phase 6 evaluation. Inputs are REAL transcripts/replies observed there."""

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.graph import AgentDeps, build_graph
from app.agents.validators import claims_escalation
from app.utils.arabic import normalize_spoken_order_ids
from app.utils.text_chunker import sanitize_for_speech, speakable
from tests.fakes import MemoryEscalations, RecordingActions, ScriptedLLM, text_reply, tool_call


@pytest.mark.parametrize(
    "heard,expected",
    [
        ("الأوردر أن في شرطة الواحد صفر إثنان ثلاث أربعة وصل فين؟", "الأوردر NV-10234 وصل فين؟"),
        ("عايز ألغي الأوردر أن في شرطة الـ 1-0-5-6-7.", "عايز ألغي الأوردر NV-10567."),
        ("أريد معرفة حالة الطلب إن في شرطة 1-08-91.", "أريد معرفة حالة الطلب NV-10891."),
        ("الأوردر إن في شرطة 1-0234 وصل فين؟", "الأوردر NV-10234 وصل فين؟"),
        ("الأوردر NV-10234 وصل فين؟", "الأوردر NV-10234 وصل فين؟"),  # already canonical
    ],
)
def test_spoken_order_ids_recovered_from_real_whisper_output(heard, expected):
    assert normalize_spoken_order_ids(heard) == expected


def test_merged_prefix_recovered_and_plain_numbers_untouched():
    # "إن" merged into the previous word: recovered via "في شرطة" + five digits.
    garbled = "هل يمكن لغاء الطلباء في شرطة 1-0234؟"
    assert normalize_spoken_order_ids(garbled) == "هل يمكن لغاء الطلباء NV-10234؟"
    assert normalize_spoken_order_ids("في 3 أيام") == "في 3 أيام"
    assert normalize_spoken_order_ids("اتصلت على 19999") == "اتصلت على 19999"


def test_order_ids_are_spoken_digit_by_digit():
    assert speakable("طلبك NV-10234 اتشحن") == "طَلَبَكْ إن في، 1 0 2 3 4، اِتْشَحَنْ"


def test_invisible_characters_removed_before_speech():
    junk = "الطلب NV-​​​ ؟"
    assert "​" not in sanitize_for_speech(junk)


@pytest.mark.parametrize(
    "reply,expected",
    [
        (
            "معذرة على التجربة غير المرضية مع المندوب. هحول شكواك لموظف مختص وهيتواصل معاك قريبًا.",
            True,
        ),
        ("تم تحويل طلبك إلى موظف مختص وسيتواصل معك قريبًا.", True),
        ("تحب أحولك لموظف؟", False),  # an offer, not a claim
        ("الشحن للإسكندرية بياخد من 3 لـ 5 أيام.", False),
    ],
)
def test_escalation_claim_detection(reply, expected):
    assert claims_escalation(reply) is expected


async def test_claimed_escalation_without_tool_is_filed_automatically():
    llm = ScriptedLLM(text_reply("معذرة على التجربة. هحول شكواك لموظف مختص وهيتواصل معاك."))
    escalations = MemoryEscalations()
    deps = AgentDeps(llm=llm, actions=RecordingActions(), escalations=escalations)
    graph = build_graph(InMemorySaver())
    config = {"configurable": {"thread_id": "c", "deps": deps}}
    events = [
        e
        async for e in graph.astream(
            {"user_text": "أريد تقديم شكوى بخصوص المندوب"}, config, stream_mode="custom"
        )
    ]
    state = (await graph.aget_state(config)).values
    assert len(escalations.tickets) == 1
    assert any(e["type"] == "escalated" and e.get("auto") for e in events)
    assert "escalation_claim_without_tool" in state["validation_issues"]


async def test_real_escalation_is_not_duplicated():
    llm = ScriptedLLM(
        tool_call("escalate_to_human", {"reason": "r", "summary": "s", "priority": "high"}),
        text_reply("حولتك لموظف مختص."),
    )
    escalations = MemoryEscalations()
    deps = AgentDeps(llm=llm, actions=RecordingActions(), escalations=escalations)
    graph = build_graph(InMemorySaver())
    config = {"configurable": {"thread_id": "c2", "deps": deps}}
    async for _ in graph.astream({"user_text": "عايز موظف"}, config, stream_mode="custom"):
        pass
    assert len(escalations.tickets) == 1


@pytest.mark.parametrize(
    "heard,expected",
    [
        # Whisper dropped or merged "إن" (real outputs from the Phase 6 STT run).
        ("أريد معرفة حالة الطلب في شرطة 10891.", "أريد معرفة حالة الطلب NV-10891."),
        ("أريد معرفة حالة الطلب تنفي شرطة 1-08-91.", "أريد معرفة حالة الطلب NV-10891."),
        ("أود تغيير عنوان توصيل للطلب في شرطة 10567.", "أود تغيير عنوان توصيل للطلب NV-10567."),
    ],
)
def test_order_ids_without_the_spoken_letters(heard, expected):
    assert normalize_spoken_order_ids(heard) == expected


def test_shurta_without_digits_is_not_rewritten():
    assert normalize_spoken_order_ids("بلغت في شرطة المرور") == "بلغت في شرطة المرور"
