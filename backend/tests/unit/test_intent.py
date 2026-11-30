import pytest

from app.agents.intent import Intent, classify_confirmation, classify_intent


@pytest.mark.parametrize(
    "text,expected",
    [
        # Egyptian dialect
        ("الشحن بياخد قد إيه؟", Intent.SHIPPING),
        ("الأوردر بتاعي اتأخر ليه", Intent.ORDER_STATUS),
        ("عايز أرجع السماعة", Intent.RETURN_REFUND),
        ("الموبايل باظ بعد أسبوع", Intent.WARRANTY),
        ("ينفع أقسط اللابتوب؟", Intent.OTHER),  # "أقسط" verb form not listed: LLM handles it
        ("عايز أكلم موظف لو سمحت", Intent.HUMAN_AGENT),
        ("ده مش مقبول خالص، أنا عايز أشتكي", Intent.COMPLAINT),
        ("ابعتلي التفاصيل على الإيميل", Intent.SEND_EMAIL),
        ("ابعتلي على تليجرام", Intent.SEND_TELEGRAM),
        ("ازيك عامل إيه", Intent.GREETING),
        # Modern Standard Arabic
        ("أريد إلغاء الطلب من فضلك", Intent.CANCEL_ORDER),
        ("ما هي طرق الدفع المتاحة؟", Intent.PAYMENT),
        ("هل يوجد ضمان على المنتج؟", Intent.WARRANTY),
        ("كم تستغرق عملية التوصيل؟", Intent.SHIPPING),
        ("شكرا جزيلا", Intent.GOODBYE),
        # English
        ("I want a refund", Intent.RETURN_REFUND),
        ("", Intent.OTHER),
    ],
)
def test_classify_intent(text, expected):
    assert classify_intent(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("أيوه ابعت", Intent.CONFIRM_YES),
        ("تمام", Intent.CONFIRM_YES),
        ("نعم، أرسله", Intent.CONFIRM_YES),
        ("اه ابعته", Intent.CONFIRM_YES),
        ("لا", Intent.CONFIRM_NO),
        ("لأ مش دلوقتي", Intent.CONFIRM_NO),
        ("لا، تمام ابعت بعدين", Intent.CONFIRM_NO),  # "no" wins over "yes"
        ("بلاش", Intent.CONFIRM_NO),
        ("الشحن بياخد قد إيه؟", None),  # not an answer to the question
        (
            "أيوه بس قبل ما تبعت قولي الشحن بياخد قد إيه للإسكندرية وكام",
            None,
        ),  # too long to be a bare yes
    ],
)
def test_classify_confirmation(text, expected):
    assert classify_confirmation(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("أيوه ألغيه", Intent.CONFIRM_YES),
        ("ألغيه", Intent.CONFIRM_YES),
        ("تمام", Intent.CONFIRM_YES),
        ("لا خليه", Intent.CONFIRM_NO),
        ("لأ مش عايز ألغيه", Intent.CONFIRM_NO),
    ],
)
def test_confirmation_when_pending_action_is_a_cancellation(text, expected):
    assert classify_confirmation(text, "cancel_order") == expected


def test_cancel_word_still_means_no_for_messages():
    assert classify_confirmation("ألغيه", "email") == Intent.CONFIRM_NO


async def test_graph_uses_action_kind_for_confirmation():
    from langgraph.checkpoint.memory import InMemorySaver

    from app.agents.graph import AgentDeps, build_graph
    from app.agents.knowledge import lookup_order
    from app.integrations.actions import ActionExecutor
    from app.integrations.orders import OrderCancellationHandler
    from tests.fakes import ScriptedLLM, text_reply, tool_call

    deps = AgentDeps(
        llm=ScriptedLLM(
            tool_call("propose_order_cancellation", {"order_id": "NV-10567"}), text_reply("ألغيه؟")
        ),
        actions=ActionExecutor({"cancel_order": OrderCancellationHandler()}),
    )
    graph = build_graph(InMemorySaver())
    config = {"configurable": {"thread_id": "t", "deps": deps}}
    for text in ("ينفع ألغي NV-10567؟", "أيوه ألغيه"):
        async for _ in graph.astream({"user_text": text}, config, stream_mode="custom"):
            pass
    assert lookup_order("NV-10567")["status"] == "اتلغى"
