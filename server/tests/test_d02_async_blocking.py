"""D02 regression: blocking handlers must not run on the event loop.

media.upload (file write + PIL re-encode + SQLite) and the WeChat notify
handlers do synchronous work; they must be plain `def` handlers so FastAPI
runs them in the threadpool. A quick structural check plus a live probe:
while uploads are in flight, GET /health (async loop path) latency stays low.
"""
import io
import time
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from PIL import Image

from server.main import create_app
from server.seed import seed

PASSWORD = "Test-password-2026"
PREFIX = "/mall-api"


def test_blocking_handlers_run_off_event_loop(tmp_path, monkeypatch):
    monkeypatch.setenv("MALL_ENV", "development")
    monkeypatch.setenv("MALL_DB", str(tmp_path / "async.sqlite3"))
    monkeypatch.setenv("MALL_MEDIA_ROOT", str(tmp_path / "media"))
    monkeypatch.setenv("MALL_SEED_PASSWORD", PASSWORD)
    seed()

    # Structural check: handlers doing blocking work must not run it on the loop.
    # media.upload is a sync def (threadpool); notify handlers are async only for
    # the tiny body read and offload verify/decrypt/DB via run_in_threadpool.
    import inspect
    from server import integrations, media
    assert not inspect.iscoroutinefunction(media.upload), "media.upload must be a sync def (threadpool)"
    source = inspect.getsource(integrations.verified_event)
    assert "run_in_threadpool" in inspect.getsource(integrations.payment_notify), \
        "payment_notify must offload verify/decrypt off the event loop"
    assert "run_in_threadpool" in inspect.getsource(integrations.refund_notify), \
        "refund_notify must offload verify/decrypt off the event loop"

    with TestClient(create_app()) as client:
        login = client.post(PREFIX + "/auth/login", json={"username": "demo_user", "password": PASSWORD, "client": "bearer"})
        assert login.status_code == 200, login.text
        token = login.json()["data"]["token"]
        auth_header = {"Authorization": "Bearer " + token}

        def image_upload():
            buffer = io.BytesIO()
            Image.new("RGB", (400, 300), (120, 60, 30)).save(buffer, "JPEG")
            return client.post(PREFIX + "/media", headers=auth_header,
                               files={"file": ("photo.jpg", buffer.getvalue(), "image/jpeg")},
                               data={"kind": "image"})

        # Warm-up health latency.
        start = time.monotonic()
        assert client.get(PREFIX + "/health").status_code == 200
        baseline_ms = (time.monotonic() - start) * 1000

        pool = ThreadPoolExecutor(max_workers=4)
        uploads = [pool.submit(image_upload) for _ in range(4)]
        time.sleep(0.1)
        start = time.monotonic()
        response = client.get(PREFIX + "/health")
        health_ms = (time.monotonic() - start) * 1000
        for future in uploads:
            assert future.result(timeout=120).status_code == 200
        pool.shutdown()

        assert response.status_code == 200
        assert health_ms < 2000, (
            f"health took {health_ms:.0f} ms during 4 uploads (baseline {baseline_ms:.0f} ms); "
            "blocking upload work still runs on the event loop")