"""D05 regression: uploaded JPEGs are EXIF-transposed and metadata-stripped."""
import io

from PIL import Image

from server.main import create_app
from server.seed import seed

PASSWORD = "Test-password-2026"
PREFIX = "/mall-api"


def test_upload_applies_exif_orientation(tmp_path, monkeypatch):
    monkeypatch.setenv("MALL_ENV", "development")
    monkeypatch.setenv("MALL_DB", str(tmp_path / "exif.sqlite3"))
    monkeypatch.setenv("MALL_MEDIA_ROOT", str(tmp_path / "media"))
    monkeypatch.setenv("MALL_SEED_PASSWORD", PASSWORD)
    seed()

    # Portrait photo stored as landscape with EXIF orientation 6 (rotate 90 CW).
    image = Image.new("RGB", (400, 300), (200, 30, 30))
    exif = Image.Exif()
    exif[274] = 6  # Orientation tag
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", exif=exif)
    raw = buffer.getvalue()

    with TestClient(create_app()) as client:
        login = client.post(PREFIX + "/auth/login", json={"username": "demo_user", "password": PASSWORD, "client": "bearer"})
        assert login.status_code == 200, login.text
        token = login.json()["data"]["token"]
        response = client.post(PREFIX + "/media", headers={"Authorization": "Bearer " + token},
                               files={"file": ("photo.jpg", raw, "image/jpeg")},
                               data={"kind": "image"})
        assert response.status_code == 200, response.text
        media_id = response.json()["data"]["id"]

        stored = Image.open(tmp_path / "media" / media_id)
        # After transpose the stored pixels are upright: portrait 300x400,
        # and the EXIF orientation tag is gone.
        assert stored.size == (300, 400), f"expected upright 300x400, got {stored.size}"
        exif_after = stored.getexif()
        assert 274 not in exif_after or exif_after.get(274) in (0, 1), \
            "EXIF orientation tag must be removed/normalized after re-encode"


from fastapi.testclient import TestClient  # noqa: E402  (used above)