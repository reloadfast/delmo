"""Public icons must reach browsers as images rather than the SPA fallback."""

import runpy
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.parametrize(
    ("path", "media_type"),
    [
        ("favicon.png", "image/png"),
        ("favicon.ico", "image/vnd.microsoft.icon"),
        ("apple-touch-icon.png", "image/png"),
        ("icon.png", "image/png"),
    ],
)
async def test_public_icon(tmp_path, monkeypatch, path, media_type):
    monkeypatch.setenv("DELMO_FRONTEND_DIR", str(tmp_path))
    (tmp_path / "index.html").write_text("<html>delmo</html>")
    image_bytes = b"test image content"
    (tmp_path / path).write_bytes(image_bytes)
    module = runpy.run_path(str(Path(__file__).parents[2] / "app" / "main.py"))
    isolated_app = module["app"]
    async with AsyncClient(
        transport=ASGITransport(app=isolated_app), base_url="http://test"
    ) as client:
        response = await client.get(f"/{path}")
        assert response.status_code == 200
        assert response.headers["content-type"] == media_type
        assert response.content == image_bytes
        fallback = await client.get("/settings")
        assert fallback.text == "<html>delmo</html>"
