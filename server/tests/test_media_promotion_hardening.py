import io

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from server import media, promotion
from server.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MALL_DB_ENGINE", "sqlite")
    monkeypatch.setenv("MALL_DB", str(tmp_path / "mall.sqlite3"))
    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.mark.parametrize("with_length", [True, False])
def test_multipart_request_limit(client, monkeypatch, with_length):
    monkeypatch.setattr(media, "MULTIPART_LIMIT", 96)
    declaration = {"Content-Type": "multipart/form-data; boundary=media-check"}
    body = b"--media-check\r\nContent-Disposition: form-data; name=\"file\"; filename=\"sample\"\r\n\r\n" + b"a" * 32
    if with_length:
        declaration["Content-Length"] = str(len(body))
    content = body if with_length else iter((body[:80], body[80:]))
    response = client.post("/mall-api/media", headers=declaration, content=content)
    assert response.status_code == 413, response.text
    assert response.json()["error"]["code"] == "FILE_SIZE"


def test_wxacode_accepts_bounded_raster_images(monkeypatch):
    output = io.BytesIO()
    Image.new("RGB", (16, 16), "white").save(output, format="PNG")
    data = output.getvalue()
    response_mime = "image/png"

    def request(_request):
        return httpx.Response(200, headers={"Content-Type": response_mime}, stream=httpx.ByteStream(data))

    transport = httpx.MockTransport(request)
    monkeypatch.setattr(promotion, "HTTP_CLIENT", lambda **kwargs: httpx.Client(transport=transport, **kwargs))
    monkeypatch.setattr(promotion, "access_token", lambda **_: "fixture-token")

    assert promotion.fetch_wxacode("c=home", "pages/home/index") == ("image/png", data)
    response_mime = "image/svg+xml"
    with pytest.raises(HTTPException) as error:
        promotion.fetch_wxacode("c=home", "pages/home/index")
    assert error.value.detail["code"] == "WXACODE_FAILED"

    response_mime = "image/png"
    monkeypatch.setattr(promotion, "MAX_QR_BYTES", len(data) - 1)
    with pytest.raises(HTTPException) as error:
        promotion.fetch_wxacode("c=home", "pages/home/index")
    assert error.value.detail["code"] == "WXACODE_FAILED"
