# VERITAS AI Lab 0.2

Research prototype for interview transcription and evidence-oriented text analysis. Install Python 3.11 and FFmpeg, then `pip install -r requirements.txt`. In production set a strong `LAB_TOKEN` through your hosting provider's secret variables. Run locally with `uvicorn app:app --host 127.0.0.1 --port 8000`. Whisper weights download on first use.

## Semantic analysis (optional)

- Set the server secret `OPENAI_API_KEY` and, optionally, `OPENAI_MODEL` (default `gpt-5-mini`). Select an available model supporting Responses API Structured Outputs; API billing is separate from ChatGPT subscriptions. Do not commit or paste keys into issues or source code.
- Process a video or audio file first. The local analysis endpoint never calls OpenAI. In the report, explicitly consent to sending the transcript and press **Разобрать утверждения**. Only the text and segment timestamps are transmitted; neither video nor audio is sent. The app requests `store=False`; provider data handling and retention policies still apply.
- The separate authenticated `POST /analyze-claims` returns a summary, checkable claims with original transcript excerpts, possible internal contradictions with two excerpts, and follow-up questions. The server validates segment IDs and constructs evidence from the supplied transcript, not model-generated quotes. Model interpretations and ASR text can still be wrong. External fact checking is not connected.
- A request is bounded to 512 KiB, at most 400 nonempty transcript segments and 60,000 characters sent to the model, and 5,000 output tokens. Oversized coverage is labelled partial. One request at a time and up to three per minute per server process; no automatic retries. Configure API project usage limits and monitoring separately. If the API fails, the original report remains usable.

## Verification

`python -m pytest -q` and `node test_timecodes.js`. The semantic tests exercise the actual OpenAI Python SDK against an HTTP mock (no credentials, live calls, or charges); assert authentication, consent, request bounds, failure handling and grounded segment references. No live GPT result is assumed until a configured API call succeeds.

The application analyzes authorized media, with temporary audio/video removed after processing. Acoustic and visual measurements cannot establish deception, intent or emotions. Do not publish personal media or sensitive transcripts without the necessary rights and consent.
