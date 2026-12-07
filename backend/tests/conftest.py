import os
import sys
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["RATE_LIMIT_PER_MIN"] = "100000"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "eval"))

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def dataset(tmp_path_factory):
    from generate_dataset import build
    d = tmp_path_factory.mktemp("ds")
    labels = build(str(d), n=12, seed=3)
    return str(d), labels


@pytest.fixture()
def client(monkeypatch):
    from fastapi.testclient import TestClient
    from app import jobs, main
    monkeypatch.setattr(main.jobs, "submit", lambda i: jobs.process_document(i))  # run inline
    with TestClient(main.app) as c:
        yield c
