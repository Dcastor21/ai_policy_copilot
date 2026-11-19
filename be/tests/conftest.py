import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path, monkeypatch):
    """Point uploads and the FAISS index at a temp dir so tests never touch real data."""
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "index_path", str(tmp_path / "faiss_index"))
    return tmp_path


@pytest.fixture
def client():
    return TestClient(app)
