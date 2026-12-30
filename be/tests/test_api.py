"""HTTP-level tests. OpenAI-backed services are monkeypatched; no network calls."""
import os

import httpx
from openai import OpenAIError, RateLimitError

from app.api import routes


def test_root(client):
    assert client.get("/").status_code == 200


def test_health_reports_missing_index(client):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "index_exists": False}


def test_ask_rejects_empty_question(client):
    res = client.post("/api/v1/ask", json={"question": "   "})
    assert res.status_code == 400


def test_ask_without_index_returns_404(client):
    res = client.post("/api/v1/ask", json={"question": "What is the PTO policy?"})
    assert res.status_code == 404
    assert "upload a PDF" in res.json()["detail"]


def test_ask_returns_answer_and_sources(client, monkeypatch):
    monkeypatch.setattr(routes, "retrieve_relevant_chunks", lambda q: ["[Page 2]\nStipend is $45."])
    monkeypatch.setattr(
        routes,
        "generate_answer",
        lambda q, chunks: {"answer": "It is $45 [Page 2].", "source_chunks": chunks, "model_used": "test-model"},
    )
    res = client.post("/api/v1/ask", json={"question": "How much is the stipend?"})
    assert res.status_code == 200
    body = res.json()
    assert body["answer"] == "It is $45 [Page 2]."
    assert body["source_chunks"] == ["[Page 2]\nStipend is $45."]
    assert body["model_used"] == "test-model"


def test_ask_maps_provider_errors_to_502(client, monkeypatch):
    monkeypatch.setattr(routes, "retrieve_relevant_chunks", lambda q: ["chunk"])

    def boom(q, chunks):
        raise OpenAIError("model not found")

    monkeypatch.setattr(routes, "generate_answer", boom)
    res = client.post("/api/v1/ask", json={"question": "anything"})
    assert res.status_code == 502


def _rate_limit_error():
    request = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
    return RateLimitError("rate limited", response=httpx.Response(429, request=request), body=None)


def test_ask_maps_rate_limit_to_429(client, monkeypatch):
    monkeypatch.setattr(routes, "retrieve_relevant_chunks", lambda q: ["chunk"])

    def limited(q, chunks):
        raise _rate_limit_error()

    monkeypatch.setattr(routes, "generate_answer", limited)
    res = client.post("/api/v1/ask", json={"question": "anything"})
    assert res.status_code == 429
    assert "rate limit" in res.json()["detail"]


def test_upload_maps_rate_limit_to_429(client, monkeypatch):
    def limited(path):
        raise _rate_limit_error()

    monkeypatch.setattr(routes, "ingest_document", limited)
    res = client.post("/api/v1/upload", files={"file": ("policy.pdf", b"%PDF-1.4", "application/pdf")})
    assert res.status_code == 429


def test_upload_rejects_non_pdf(client):
    res = client.post("/api/v1/upload", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert res.status_code == 400


def test_upload_indexes_pdf(client, monkeypatch):
    monkeypatch.setattr(routes, "ingest_document", lambda path: {"chunks_indexed": 3, "status": "success"})
    res = client.post("/api/v1/upload", files={"file": ("policy.pdf", b"%PDF-1.4", "application/pdf")})
    assert res.status_code == 200
    assert res.json() == {"message": "Successfully indexed 'policy.pdf'", "chunks_indexed": 3}


def test_upload_strips_directory_from_filename(client, monkeypatch, isolated_storage):
    saved = {}

    def fake_ingest(path):
        saved["path"] = path
        return {"chunks_indexed": 1}

    monkeypatch.setattr(routes, "ingest_document", fake_ingest)
    res = client.post("/api/v1/upload", files={"file": ("../../evil.pdf", b"%PDF-1.4", "application/pdf")})
    assert res.status_code == 200
    upload_dir = isolated_storage / "uploads"
    assert os.path.dirname(os.path.abspath(saved["path"])) == str(upload_dir)
    assert not (isolated_storage / "evil.pdf").exists()


def test_upload_unreadable_pdf_returns_400(client, monkeypatch):
    def no_text(path):
        raise ValueError("Could not extract text from this PDF.")

    monkeypatch.setattr(routes, "ingest_document", no_text)
    res = client.post("/api/v1/upload", files={"file": ("scan.pdf", b"%PDF-1.4", "application/pdf")})
    assert res.status_code == 400
