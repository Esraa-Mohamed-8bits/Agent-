"""GroqLLM tests against a MOCKED HTTP transport (no network)."""

import json

import httpx
import pytest

from app.agents.groq_llm import GroqLLM, to_openai_messages, to_openai_tools
from app.agents.tools import TOOL_DEFINITIONS
from app.core.config import Settings
from app.core.errors import ExternalServiceError, ServiceNotConfiguredError


def _sse(*chunks):
    lines = [f"data: {json.dumps(c, ensure_ascii=False)}\n\n" for c in chunks] + [
        "data: [DONE]\n\n"
    ]
    return "".join(lines).encode()


def _text_chunks(text, finish="stop"):
    return [
        {"choices": [{"index": 0, "delta": {"content": part}}]} for part in (text[:5], text[5:])
    ] + [
        {
            "choices": [{"index": 0, "delta": {}, "finish_reason": finish}],
            "x_groq": {"usage": {"prompt_tokens": 1400, "completion_tokens": 20}},
        }
    ]


def _llm(handler, **overrides):
    settings = Settings(
        groq_api_key="k", groq_llm_model="m1", groq_fallback_models=["m2"], **overrides
    )
    return GroqLLM(settings, transport=httpx.MockTransport(handler))


async def _collect(llm, messages=None):
    deltas = []

    async def on_text(t):
        deltas.append(t)

    result = await llm.stream_turn(
        messages or [{"role": "user", "content": "أهلا"}], TOOL_DEFINITIONS, on_text
    )
    return result, deltas


def test_history_translation_roundtrip_shapes():
    history = [
        {"role": "user", "content": "طلبي فين؟"},
        {
            "role": "assistant",
            "content": [
                {"type": "text", "text": "ثانية."},
                {
                    "type": "tool_use",
                    "id": "c1",
                    "name": "lookup_order",
                    "input": {"order_id": "NV-10234"},
                },
            ],
        },
        {
            "role": "user",
            "content": [
                {"type": "tool_result", "tool_use_id": "c1", "content": '{"status": "اتشحن"}'},
                {"type": "text", "text": "وكمان سؤال"},
            ],
        },
        {"role": "assistant", "content": "تمام"},
    ]
    out = to_openai_messages("SYS", history)
    assert [m["role"] for m in out] == ["system", "user", "assistant", "tool", "user", "assistant"]
    call = out[2]["tool_calls"][0]
    assert call["id"] == "c1" and json.loads(call["function"]["arguments"]) == {
        "order_id": "NV-10234"
    }
    assert out[3] == {"role": "tool", "tool_call_id": "c1", "content": '{"status": "اتشحن"}'}


def test_tool_schema_translation_drops_anthropic_only_fields():
    tools = to_openai_tools(TOOL_DEFINITIONS)
    assert {t["function"]["name"] for t in tools} == {t["name"] for t in TOOL_DEFINITIONS}
    assert all(
        "strict" not in t["function"] and "eager_input_streaming" not in t["function"]
        for t in tools
    )


async def test_streams_text_and_maps_stop_reason():
    sent = {}

    def handler(request):
        sent["body"] = json.loads(request.content)
        return httpx.Response(200, content=_sse(*_text_chunks("أهلًا بيك في نيوروفا")))

    result, deltas = await _collect(_llm(handler))
    assert "".join(deltas) == "أهلًا بيك في نيوروفا" == result.text
    assert result.stop_reason == "end_turn" and result.usage["model"] == "m1"
    assert sent["body"]["stream"] is True and sent["body"]["max_completion_tokens"] == 400
    assert sent["body"]["messages"][0]["role"] == "system"


async def test_parses_streamed_tool_call_fragments():
    chunks = [
        {
            "choices": [
                {
                    "index": 0,
                    "delta": {
                        "tool_calls": [
                            {
                                "index": 0,
                                "id": "call_1",
                                "function": {"name": "lookup_order", "arguments": '{"order'},
                            }
                        ]
                    },
                }
            ]
        },
        {
            "choices": [
                {
                    "index": 0,
                    "delta": {
                        "tool_calls": [{"index": 0, "function": {"arguments": '_id": "NV-10234"}'}}]
                    },
                }
            ]
        },
        {"choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}]},
    ]
    result, _ = await _collect(_llm(lambda r: httpx.Response(200, content=_sse(*chunks))))
    assert result.stop_reason == "tool_use"
    assert result.tool_uses == [
        {
            "type": "tool_use",
            "id": "call_1",
            "name": "lookup_order",
            "input": {"order_id": "NV-10234"},
        }
    ]


async def test_malformed_tool_arguments_kept_as_string_for_validation():
    chunks = [
        {
            "choices": [
                {
                    "index": 0,
                    "delta": {
                        "tool_calls": [
                            {
                                "index": 0,
                                "id": "c",
                                "function": {"name": "lookup_order", "arguments": "{bad"},
                            }
                        ]
                    },
                    "finish_reason": "tool_calls",
                }
            ]
        }
    ]
    result, _ = await _collect(_llm(lambda r: httpx.Response(200, content=_sse(*chunks))))
    assert result.tool_uses[0]["input"] == "{bad"  # run_tool rejects non-dict input


async def test_rate_limit_falls_back_to_next_model():
    models = []

    def handler(request):
        model = json.loads(request.content)["model"]
        models.append(model)
        if model == "m1":
            return httpx.Response(429, json={"error": {"message": "TPM limit"}})
        return httpx.Response(200, content=_sse(*_text_chunks("رد من الموديل التاني")))

    result, _ = await _collect(_llm(handler))
    assert models == ["m1", "m2"] and result.usage["model"] == "m2"


async def test_all_models_rate_limited_raises_with_arabic_message():
    llm = _llm(lambda r: httpx.Response(429, json={"error": {"message": "TPM"}}))
    with pytest.raises(ExternalServiceError) as info:
        await _collect(llm)
    assert "ضغط" in info.value.message_ar


@pytest.mark.parametrize(
    "status,error", [(401, ServiceNotConfiguredError), (500, ExternalServiceError)]
)
async def test_error_statuses(status, error):
    with pytest.raises(error):
        await _collect(_llm(lambda r: httpx.Response(status, json={"error": {"message": "x"}})))


async def test_missing_key():
    llm = GroqLLM(Settings(groq_api_key=None), transport=httpx.MockTransport(lambda r: None))
    with pytest.raises(ServiceNotConfiguredError):
        await _collect(llm)


def _guarded(deltas):
    from app.agents.groq_llm import SpeechTextGuard

    guard = SpeechTextGuard()
    forwarded = "".join(guard.accept(d) for d in deltas)
    return forwarded, guard


def test_guard_drops_json_tail_observed_from_gpt_oss():
    forwarded, guard = _guarded(
        ["الأوردر اتشحن. لو محتاج", " أي مساعدة قول لي. ", "\n\n", "{", ' "name": null, ']
    )
    assert forwarded.strip() == "الأوردر اتشحن. لو محتاج أي مساعدة قول لي."
    assert guard.truncated and "{" not in guard.text


def test_guard_keeps_normal_multiline_text_and_braces_mid_line():
    forwarded, guard = _guarded(["السطر الأول.\n", "السطر التاني فيه {قوس} عادي."])
    assert forwarded == "السطر الأول.\nالسطر التاني فيه {قوس} عادي."
    assert not guard.truncated


async def test_stream_turn_never_forwards_json_tail():
    chunks = [
        {"choices": [{"index": 0, "delta": {"content": c}}]}
        for c in ["تمام، طلبك اتشحن.", "\n\n", '{ "name": null }']
    ]
    chunks.append({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
    result, deltas = await _collect(_llm(lambda r: httpx.Response(200, content=_sse(*chunks))))
    assert "{" not in "".join(deltas) and result.text == "تمام، طلبك اتشحن."


async def test_empty_reply_falls_back_to_next_model():
    models = []

    def handler(request):
        model = json.loads(request.content)["model"]
        models.append(model)
        if model == "m1":
            return httpx.Response(
                200, content=_sse({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
            )
        return httpx.Response(200, content=_sse(*_text_chunks("طلبك اتشحن.")))

    result, deltas = await _collect(_llm(handler))
    assert models == ["m1", "m2"] and result.text == "طلبك اتشحن."
