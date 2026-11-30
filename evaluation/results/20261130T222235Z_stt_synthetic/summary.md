# Speech-to-text WER — synthetic audio

60 clips from `/tmp/claude-0/testset_audio`. WER on normalised Arabic (alef/yaa/taa-marbuta folding, no diacritics or punctuation). Corpus WER = total edits / total reference words.

| model | dialect | clips | mean WER | corpus WER | median latency ms |
|---|---|---|---|---|---|
| whisper-large-v3-turbo | egyptian | 36 | 0.306 | 0.308 | 209 |
| whisper-large-v3-turbo | msa | 24 | 0.199 | 0.203 | 269 |
| whisper-large-v3-turbo | **all** | 60 | 0.264 | 0.263 | 235 |
| whisper-large-v3 | egyptian | 36 | 0.275 | 0.288 | 244 |
| whisper-large-v3 | msa | 24 | 0.193 | 0.196 | 252 |
| whisper-large-v3 | **all** | 60 | 0.243 | 0.249 | 248 |

Highest-error clips:

- whisper-large-v3 eg12__ar-EG-SalmaNeural.wav: WER 1.80 — ref «عايز ألغي الأوردر NV-10567» → «عايز ألغي الأوردر أن في شرطة الـ 1-0-5-6-7.»
- whisper-large-v3-turbo eg11__ar-EG-SalmaNeural.wav: WER 1.60 — ref «الأوردر NV-10234 وصل فين؟» → «الأوردر أن في شرطة الواحد صفر إثنان ثلاث أربعة وصل فين؟»
- whisper-large-v3 ms07__ar-EG-SalmaNeural.wav: WER 1.33 — ref «هل يمكن إلغاء الطلب NV-10234؟» → «هل يمكن إلغاء الطلب أن في شرطة 1-0-2-3-4؟»
- whisper-large-v3-turbo eg11__ar-EG-ShakirNeural.wav: WER 1.00 — ref «الأوردر NV-10234 وصل فين؟» → «الأوردر إن في شرطة 1-0234 وصل فين؟»
- whisper-large-v3-turbo eg12__ar-EG-SalmaNeural.wav: WER 1.00 — ref «عايز ألغي الأوردر NV-10567» → «عايز ألغي الأوردر أن في شرطة الواحد 7567.»
- whisper-large-v3-turbo ms07__ar-EG-ShakirNeural.wav: WER 1.00 — ref «هل يمكن إلغاء الطلب NV-10234؟» → «هل يمكن لغاء الطلباء في شرطة 1-0234؟»
- whisper-large-v3 ms06__ar-EG-ShakirNeural.wav: WER 1.00 — ref «أريد معرفة حالة الطلب NV-10891» → «أريد معرفة حالة الطلب إن في شرطة 1-08-91.»
- whisper-large-v3-turbo ms07__ar-EG-SalmaNeural.wav: WER 0.83 — ref «هل يمكن إلغاء الطلب NV-10234؟» → «هل يمكن إلغاء الطلب أن في شرطة 1-0234؟»
