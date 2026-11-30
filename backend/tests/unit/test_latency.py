from app.utils import latency as lt


def test_tracker_stage_math(monkeypatch):
    times = iter([0.0, 0.5, 1.2, 1.4, 1.7, 1.75, 2.5])
    monkeypatch.setattr(lt.LatencyTracker, "_clock", staticmethod(lambda: next(times)))
    tracker = lt.LatencyTracker("t1")
    for mark in (
        lt.AUDIO_RECEIVED,
        lt.STT_DONE,
        lt.LLM_FIRST_TOKEN,
        lt.FIRST_CLAUSE_READY,
        lt.TTS_FIRST_AUDIO,
        lt.AUDIO_FIRST_BYTE_SENT,
        lt.LLM_DONE,
    ):
        tracker.mark(mark)
    stages = tracker.stages()
    assert stages["stt_ms"] == 500.0
    assert stages["llm_first_token_ms"] == 700.0
    assert stages["first_clause_ms"] == 200.0
    assert stages["tts_first_audio_ms"] == 300.0
    assert stages["server_to_first_audio_ms"] == 1750.0
    assert stages["llm_total_ms"] == 2000.0


def test_first_mark_wins():
    tracker = lt.LatencyTracker("t2")
    tracker.mark("x")
    first = tracker.marks["x"]
    tracker.mark("x")
    assert tracker.marks["x"] == first


def test_missing_stage_is_none():
    tracker = lt.LatencyTracker("t3")
    tracker.mark(lt.AUDIO_RECEIVED)
    assert tracker.stages()["stt_ms"] is None


def test_stats_percentiles():
    stats = lt.LatencyStats()
    for v in range(1, 11):
        stats.add({"stt_ms": float(v * 100), "tts_first_audio_ms": None})
    summary = stats.summary()
    assert summary["stt_ms"]["count"] == 10
    assert summary["stt_ms"]["p50"] == 550.0
    assert summary["stt_ms"]["p90"] == 900.0
    assert "tts_first_audio_ms" not in summary
