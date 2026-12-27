import pytest
from fastapi.testclient import TestClient

from app.core.orchestrator import MultiAgentOrchestrator
from app.main import app


class _DummyClient:
    async def check_health(self):
        return {"connected": False, "loaded_models": []}


def test_truncation_detection():
    orch = MultiAgentOrchestrator(_DummyClient())
    assert orch._is_text_truncated("") is True
    assert orch._is_text_truncated("```python\nprint('hi')") is True
    assert orch._is_text_truncated("def foo(") is True
    assert orch._is_text_truncated("Réponse complète.") is False
    assert orch._is_text_truncated("```python\nprint('hi')\n```") is False


def test_stitch_continuation_deduplicates_code_fence():
    orch = MultiAgentOrchestrator(_DummyClient())
    prev = "```python\nx = 1\n"
    nxt = "```python\nprint(x)\n```"
    stitched = orch._stitch_continuation(prev, nxt)
    assert stitched.count("```") == 2
    assert "print(x)" in stitched


def test_favicon_and_health_endpoints():
    client = TestClient(app)
    fav = client.get("/favicon.ico")
    assert fav.status_code == 200
    assert "image/svg+xml" in fav.headers["content-type"]

    health = client.get("/api/health")
    assert health.status_code == 200
    data = health.json()
    assert "connected" in data
    assert "vram" in data
