import json
import os
from types import SimpleNamespace
from unittest.mock import patch
import httpx
import pytest
from fastapi.testclient import TestClient
from openai import OpenAI
from app import app
from semantic import (DEFAULT_MODEL, MAX_ANALYSIS_SEGMENTS, MAX_REQUEST_BYTES, GATE,
                      RequestGate, prepare_transcript, grounded_result, analyze_transcript,
                      InvalidModelResult, InvalidTranscript)

TOKEN = {"X-Lab-Token": "test-only"}
TRANSCRIPT = [
    {"start": 15.25, "end": 17.5, "text": "В 2021 году мы открыли пять объектов."},
    {"start": 21.0, "end": 25.0, "text": "В 2021 году открыли три объекта."},
]
MODEL_RESULT = {
    "summary": "В интервью приведены две разные цифры.",
    "claims": [{"claim": "Открыли пять объектов в 2021 году", "segment_id": 1,
                "why_check": "Нужно сравнить с отчётом за год.", "question": "Сколько объектов открыто?",
                "source_type": "Годовой отчёт организации"}],
    "contradictions": [{"first_segment_id": 1, "second_segment_id": 2,
                        "explanation": "Различается число объектов.", "alternative": "Могут различаться критерии учёта.",
                        "question": "О каких объектах идёт речь?"}],
    "questions": ["Что считалось объектом?"],
}

@pytest.fixture(autouse=True)
def fake_config(monkeypatch):
    monkeypatch.setenv("LAB_TOKEN", "test-only")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-real")
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    with GATE.lock:
        GATE.times.clear()
        GATE.active = False
    yield

def sdk_factory(result, captured, *, status=200, response_status="completed"):
    def handler(request):
        captured.append(json.loads(request.content))
        assert str(request.url) == "https://api.openai.com/v1/responses"
        if status != 200:
            return httpx.Response(status, json={"error": {"message": "private provider error", "type": "test"}})
        return httpx.Response(200, json={
            "id": "resp_test", "object": "response", "created_at": 1, "model": DEFAULT_MODEL,
            "status": response_status, "output": [{"type": "message", "id": "msg_test", "role": "assistant",
                  "status": "completed", "content": [{"type": "output_text", "text": json.dumps(result), "annotations": []}]}],
        })
    def factory(**kwargs):
        assert kwargs["api_key"] == "test-key-not-real"
        assert kwargs["base_url"] == "https://api.openai.com/v1"
        assert kwargs["max_retries"] == 0
        return OpenAI(**kwargs, http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    return factory

def test_sdk_request_and_grounded_result():
    rows,total=prepare_transcript(TRANSCRIPT)
    captured=[]
    result=analyze_transcript(rows,total,sdk_factory(MODEL_RESULT,captured))
    assert result["status"]=="ok"
    assert result["claims"][0]["evidence"]=={"id":1,**TRANSCRIPT[0]}
    assert result["contradictions"][0]["second"]=={"id":2,**TRANSCRIPT[1]}
    assert result["verification"]=="not_performed"
    assert result["coverage"]["partial"] is False
    assert len(captured)==1
    assert captured[0]["store"] is False
    assert captured[0]["text"]["format"]["strict"] is True
    assert captured[0]["max_output_tokens"]==5000
    assert json.loads(captured[0]["input"])=={"segments":rows}
    assert "tools" not in captured[0]
    assert captured[0]["model"]==DEFAULT_MODEL

def test_fabricated_or_same_evidence_rejected():
    rows,total=prepare_transcript(TRANSCRIPT)
    with pytest.raises(InvalidModelResult):
        grounded_result({**MODEL_RESULT,"claims":[{**MODEL_RESULT["claims"][0],"segment_id":99}]},rows,total,DEFAULT_MODEL)
    with pytest.raises(InvalidModelResult):
        grounded_result({**MODEL_RESULT,"contradictions":[{**MODEL_RESULT["contradictions"][0],"second_segment_id":1}]},rows,total,DEFAULT_MODEL)
    result=analyze_transcript(rows,total,sdk_factory({**MODEL_RESULT,"claims":[{**MODEL_RESULT["claims"][0],"segment_id":99}]},[]))
    assert result["status"]=="invalid_response"
    assert "claims" not in result

def test_api_failures_and_no_key_are_non_destructive(monkeypatch):
    rows,total=prepare_transcript(TRANSCRIPT)
    for status,expected in [(401,"provider_auth"),(429,"provider_limit"),(500,"provider_error")]:
        captured=[]
        result=analyze_transcript(rows,total,sdk_factory(MODEL_RESULT,captured,status=status),RequestGate())
        assert result["status"]==expected and "private provider error" not in json.dumps(result)
        assert len(captured)==1
    result=analyze_transcript(rows,total,sdk_factory(MODEL_RESULT,[],response_status="incomplete"),RequestGate())
    assert result["status"]=="incomplete"
    monkeypatch.delenv("OPENAI_API_KEY")
    with patch("openai.OpenAI") as factory:
        assert analyze_transcript(rows,total)["status"]=="not_configured"
        factory.assert_not_called()

def test_input_limits_and_coverage():
    rows,total=prepare_transcript([{"start":i,"end":i+1,"text":"Реплика"} for i in range(MAX_ANALYSIS_SEGMENTS+5)])
    assert len(rows)==MAX_ANALYSIS_SEGMENTS and total==MAX_ANALYSIS_SEGMENTS+5
    result=grounded_result(MODEL_RESULT,rows,total,DEFAULT_MODEL)
    assert result["coverage"]["partial"] is True
    for value in [float("nan"),float("inf"),-1,True,10**400]:
        with pytest.raises(InvalidTranscript):
            prepare_transcript([{"start":value,"end":25,"text":"Тест"}])
    assert prepare_transcript([{"start":0,"end":1,"text":" "}])==([],0)

def test_authenticated_endpoint_and_consent(monkeypatch):
    client=TestClient(app)
    body={"transcript":TRANSCRIPT,"consent":True}
    with patch("app.analyze_transcript",return_value={"status":"ok"}) as fn:
        assert client.post("/analyze-claims",json=body).status_code==401
        assert client.post("/analyze-claims",headers=TOKEN,json={**body,"consent":False}).status_code==422
        assert client.post("/analyze-claims",headers=TOKEN,json={"transcript":[{"text":"bad"}],"consent":True}).status_code==422
        assert client.post("/analyze-claims",headers=TOKEN,content=b"x"*(MAX_REQUEST_BYTES+1)).status_code==413
        fn.assert_not_called()
        response=client.post("/analyze-claims",headers=TOKEN,json=body)
        assert response.status_code==200 and response.json()["status"]=="ok"
        fn.assert_called_once_with(*prepare_transcript(TRANSCRIPT))
    monkeypatch.delenv("OPENAI_API_KEY")
    assert client.post("/analyze-claims",headers=TOKEN,json=body).json()["status"]=="not_configured"
    monkeypatch.delenv("LAB_TOKEN")
    assert client.post("/analyze-claims",headers=TOKEN,json=body).status_code==503

def test_cost_gate():
    rows,total=prepare_transcript(TRANSCRIPT)
    gate=RequestGate(calls=1)
    captured=[]
    factory=sdk_factory(MODEL_RESULT,captured)
    assert analyze_transcript(rows,total,factory,gate)["status"]=="ok"
    assert analyze_transcript(rows,total,factory,gate)["status"]=="busy"
    assert len(captured)==1
