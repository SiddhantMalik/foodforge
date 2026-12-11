import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def client(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("ff")
    os.environ["FOODFORGE_DB"] = str(tmp / "store")  # Relate Directory mode, as in production
    os.environ["FOODFORGE_CACHE_DIR"] = str(tmp / "cache")
    os.environ["LLM_PROVIDER"] = "none"  # deterministic template writer, no network
    os.environ.setdefault("FOODFORGE_KEY_SECRET", "test-secret")
    from fastapi.testclient import TestClient
    from app.api import app
    with TestClient(app) as c:  # runs the lifespan, which seeds the empty store
        yield c
