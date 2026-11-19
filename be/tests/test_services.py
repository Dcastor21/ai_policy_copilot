"""Unit tests for the pure parts of the pipeline. No network calls."""
from types import SimpleNamespace

from app.core.config import settings
from app.services import llm
from app.services.ingestion import chunk_text


def test_chunk_text_respects_chunk_size():
    text = "\n".join(f"[Page {p}]\n" + "Policy sentence number one. " * 60 for p in (1, 2, 3))
    chunks = chunk_text(text)
    assert len(chunks) > 3
    assert all(len(c) <= settings.chunk_size for c in chunks)


class FakeCompletions:
    def __init__(self):
        self.kwargs = {}

    def create(self, **kwargs):
        self.kwargs = kwargs
        message = SimpleNamespace(content="Stipend is $45 [Page 2].")
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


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
