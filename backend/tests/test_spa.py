from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app


def test_client_routes_fall_back_to_index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "index.html").write_text("<html>app</html>")
    (tmp_path / "asset.js").write_text("console.log(1)")
    monkeypatch.setattr(get_settings(), "static_dir", tmp_path)
    client = TestClient(create_app())
    assert client.get("/decks/123").text == "<html>app</html>"
    assert client.get("/asset.js").text == "console.log(1)"
    assert client.get("/api/unknown").status_code == 404
