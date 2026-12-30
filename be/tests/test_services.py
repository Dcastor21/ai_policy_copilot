"""Unit tests for the pure parts of the pipeline. No network calls."""
from types import SimpleNamespace

from pydantic import SecretStr

from app.core.config import settings
from app.services import llm
from app.services.embeddings import get_embeddings
from app.services.ingestion import chunk_text


def test_chunk_text_respects_chunk_size():
    text = "\n".join(f"[Page {p}]\n" + "Policy sentence number one. " * 60 for p in (1, 2, 3))
    chunks = chunk_text(text)
    assert len(chunks) > 3
    assert all(len(c) <= settings.chunk_size for c in chunks)


def test_embeddings_use_openrouter_with_plain_text(monkeypatch):
    monkeypatch.setattr(settings, "openrouter_api_key", SecretStr("test-key"))
    emb = get_embeddings()
    assert emb.model == settings.embedding_model
    assert emb.openai_api_base == settings.openrouter_base_url
    # Non-OpenAI models reject tiktoken token IDs; text must be sent as-is.
    assert emb.check_embedding_ctx_length is False


def test_llm_client_points_at_openrouter(monkeypatch):
    monkeypatch.setattr(settings, "openrouter_api_key", SecretStr("test-key"))
    llm.get_client.cache_clear()
    try:
        assert str(llm.get_client().base_url).rstrip("/") == settings.openrouter_base_url
    finally:
        llm.get_client.cache_clear()


class FakeCompletions:
    def __init__(self, content="Stipend is $45 [Page 2]."):
        self.kwargs = {}
        self.content = content

    def create(self, **kwargs):
        self.kwargs = kwargs
        message = SimpleNamespace(content=self.content)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def test_generate_answer_sends_fallbacks_and_reports_serving_model(monkeypatch):
    completions = FakeCompletions()
    original_create = completions.create

    def create(**kwargs):
        resp = original_create(**kwargs)
        resp.model = "fallback/model:free"  # OpenRouter reports which model answered
        return resp

    completions.create = create
    monkeypatch.setattr(llm, "get_client", lambda: SimpleNamespace(chat=SimpleNamespace(completions=completions)))
    result = llm.generate_answer("q", ["chunk"])

    assert completions.kwargs["extra_body"]["models"] == [settings.llm_model, *settings.llm_fallback_models]
    assert result["model_used"] == "fallback/model:free"


def test_generate_answer_handles_empty_content(monkeypatch):
    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions(content=None)))
    monkeypatch.setattr(llm, "get_client", lambda: fake_client)
    result = llm.generate_answer("q", ["chunk"])
    assert isinstance(result["answer"], str) and result["answer"]


def test_generate_answer_grounds_prompt_in_chunks(monkeypatch):
    completions = FakeCompletions()
    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    monkeypatch.setattr(llm, "get_client", lambda: fake_client)

    chunks = ["[Page 2]\nRemote employees receive $45.", "Unrelated text."]
    result = llm.generate_answer("How much is the stipend?", chunks)

    assert result == {
        "answer": "Stipend is $45 [Page 2].",
        "source_chunks": chunks,
        "model_used": settings.llm_model,
    }
    assert completions.kwargs["model"] == settings.llm_model
    user_prompt = completions.kwargs["messages"][1]["content"]
    assert "Remote employees receive $45." in user_prompt
    assert "How much is the stipend?" in user_prompt
