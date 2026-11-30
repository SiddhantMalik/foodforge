from pathlib import Path

import pytest

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


@pytest.mark.skipif(not DIST.exists(), reason="frontend not built")
@pytest.mark.parametrize("path", ["/../../.env.example", "/%2e%2e/%2e%2e/README.md", "/..%2f..%2fREADME.md"])
def test_spa_fallback_cannot_escape_dist(client, path):
    r = client.get(path)
    assert "FoodForge is a culinary" not in r.text and "GEMINI_API_KEY" not in r.text
