# Neurova AI — Measured Benchmarks

Every number on this page was **measured**. Each table says how it was
measured, on what data, and from where. Planning estimates live in
`architecture.md` and are labelled as estimates there.

## STT — Groq Whisper (first real run, 2026-11-30)

**Setup.** Measured from the dev container (claude.ai cloud environment,
behind an HTTPS proxy) with the project's own `GroqWhisperSTT` client.
Latency is the wall-clock time of the transcription request. 3 runs per clip.
The first run includes connection setup.

**Data (caveats).** These are three **synthetic** clips generated with Microsoft
neural voices (`scripts/make_synthetic_clips.py`): two Egyptian (`ar-EG`
Salma / Shakir) and one MSA (`ar-SA` Hamed). Synthetic speech is cleaner than real
callers, so these WER values are **optimistic**, and three sentences are far too few
to estimate WER. Clip `eg1` also contains the order number `NV-10234`, which
appears in the STT domain prompt. That biases `eg1` in Whisper's favour.

| model | clip | audio s | latency ms (3 runs) | median ms | WER |
|---|---|---|---|---|---|
| whisper-large-v3-turbo | eg1 | 7.5 | 711, 271, 242 | 271 | 0.11 |
| whisper-large-v3-turbo | eg2 | 3.8 | 328, 202, 198 | 202 | 0.50 |
| whisper-large-v3-turbo | msa1 | 5.1 | 204, 299, 275 | 275 | 0.00 |
| whisper-large-v3 | eg1 | 7.5 | 374, 292, 289 | 292 | 0.00 |
| whisper-large-v3 | eg2 | 3.8 | 244, 422, 239 | 244 | 0.50 |
| whisper-large-v3 | msa1 | 5.1 | 258, 267, 272 | 267 | 0.00 |

**Observations.**
* STT latency is about **0.2–0.3 s** once the connection is warm, within the
  0.3–0.7 s budget in `architecture.md`. The cold first request (0.7 s) shows
  why the service should warm its connection at startup.
* Both models fail the same Egyptian colloquial phrase: "بياخد قد إيه" became
  "بيخقد A". Egyptian colloquial speech is the main STT accuracy risk, as expected.
* `turbo` dropped a digit from the order number (`NV-1234`). The agent must read
  order numbers back to the customer before acting on them.
* MSA was transcribed perfectly by both models.

**Next.** Record the human Egyptian + MSA test set (Phase 6), then compare
against Azure `ar-EG` STT before fixing the default model.
