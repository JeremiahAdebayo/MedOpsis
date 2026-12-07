import copy
import json
from pathlib import Path

import pytest

from ai_services.chat import kb


FIXTURE = Path(__file__).parent / "fixtures/synthetic_symptom_kb.json"


@pytest.fixture(scope="module")
def base():
    return kb.load_knowledge_base(FIXTURE)


def test_loads_approved_synthetic_kb(base):
    assert base.search("fever").status == "answered"


def test_accepts_a_string_path():
    assert kb.load_knowledge_base(str(FIXTURE)).search("fever").status == "answered"


def test_evidence_quote_is_verbatim_in_its_passage(base):
    raw = json.loads(FIXTURE.read_text(encoding="utf-8"))
    passages = {}
    for association in raw["associations"]:
        passages.setdefault(association["condition_id"], []).append(association["evidence_text"])
    result = base.search("fever")
    assert result.candidates
    for candidate in result.candidates:
        quote = " ".join(candidate.evidence.quote.lower().split())
        assert any(quote in " ".join(text.lower().split()) for text in passages[candidate.condition_id])


def test_quote_must_be_verbatim_in_its_passage():
    raw = json.loads(FIXTURE.read_text(encoding="utf-8"))
    raw["associations"][0]["evidence_quote"] = "This quote is not in the passage."
    with pytest.raises(kb.KnowledgeBaseError):
        kb.KnowledgeBase(raw)


def test_unapproved_kb_is_rejected():
    raw = json.loads(FIXTURE.read_text(encoding="utf-8"))
    raw["approval_status"] = "draft"
    with pytest.raises(kb.KnowledgeBaseError):
        kb.KnowledgeBase(raw)


def test_multilingual_symptom_synonym_matches(base):
    result = base.search("ife", language="yo")
    assert result.status == "answered"
    assert result.candidates[0].condition_id == "cond-fever"
    assert "ife" in result.candidates[0].matched_symptoms


def test_declines_when_the_kb_does_not_cover_the_question(base):
    result = base.search("zzz unrelated")
    assert result.status == "declined"
    assert result.candidates == ()


def test_red_flag_is_surfaced(base):
    result = base.search("shortness of breath")
    assert result.status == "answered"
    top = result.candidates[0]
    assert top.condition_id == "cond-urgent"
    assert top.red_flag is True
    assert top.urgent_guidance == "Seek urgent care now."
    assert any(flag["condition"] == top.condition for flag in result.red_flags)


def test_endpoint_returns_grounded_differential(chat_client, monkeypatch):
    client, headers = chat_client
    monkeypatch.setenv("MEDOPSIS_SYMPTOM_KB", str(FIXTURE))
    kb._cache.clear()
    response = client.post(
        "/symptoms/differential",
        json={"language": "en", "symptoms": "fever"},
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "answered"
    assert body["candidates"][0]["condition_id"] == "cond-fever"
    assert body["candidates"][0]["evidence"]["quote"]
    assert body["disclaimer"]


def test_endpoint_returns_503_when_kb_is_unavailable(chat_client, monkeypatch):
    client, headers = chat_client
    monkeypatch.setenv("MEDOPSIS_SYMPTOM_KB", "/nonexistent/symptom_kb.json")
    kb._cache.clear()
    response = client.post(
        "/symptoms/differential",
        json={"language": "en", "symptoms": "fever"},
        headers=headers,
    )
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "kb_unavailable"
