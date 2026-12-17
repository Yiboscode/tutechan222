"""Exercise the actual FastAPI/service code and isolated real SQLite databases."""
from concurrent.futures import ThreadPoolExecutor
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import uuid
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from server import auth, commerce, db
from server.main import create_app
from server.seed import seed

PASSWORD = "Test-password-2026"
PREFIX = "/mall-api"


@pytest.fixture
def mall(tmp_path, monkeypatch):
    monkeypatch.setenv("MALL_ENV", "development")
    monkeypatch.setenv("MALL_DB", str(tmp_path / "test.sqlite3"))
    monkeypatch.setenv("MALL_MEDIA_ROOT", str(tmp_path / "media"))
    monkeypatch.setenv("MALL_SEED_PASSWORD", PASSWORD)
    seeded = seed()
    with TestClient(create_app()) as client:
        headers, users = {}, {}
        for account in seeded["accounts"]:
            response = client.post(PREFIX + "/auth/login", json={"username": account["username"], "password": PASSWORD, "client": "bearer"})
            assert response.status_code == 200, response.text
            value = response.json()["data"]
            headers[account["username"]] = {"Authorization": "Bearer " + value["token"]}
            users[account["username"]] = value["user"]
        yield client, seeded, headers, users


def request(mall, method, path, actor="demo_user", body=None, expected=200, **kwargs):
    client, _, headers, _ = mall
    response = client.request(method, PREFIX + path, headers=headers[actor], json=body, **kwargs)
    assert response.status_code == expected, response.text
    return response.json().get("data") if expected == 200 else response


def order(mall, quantity=1, index=0, kind="goods", key=None):
    _, seeded, _, _ = mall
    payload = {"address_id": seeded["customer_address_id"], "idempotency_key": key or str(uuid.uuid4()), "items": [{"product_id": seeded["product_ids"][index], "quantity": quantity}]}
    if kind == "water":
        return request(mall, "POST", "/water/orders", body={"address_id": payload["address_id"], "idempotency_key": payload["idempotency_key"], **payload["items"][0]})["orders"][0]
    return request(mall, "POST", "/orders", body=payload)["orders"][0]


def paid_shipped(mall, value, receive=False):
    request(mall, "POST", f"/orders/{value['id']}/sandbox-pay")
    shipping = {"carrier_code": "community", "tracking_no": ""} if value["kind"] in ("water", "gift") else {"carrier_code": "TEST", "tracking_no": "TEST123456"}
    request(mall, "POST", f"/merchant/orders/{value['id']}/ship", actor="demo_merchant" if value["merchant_id"] == mall[3]["demo_merchant"]["merchant_id"] else "demo_merchant_2", body=shipping)
    if value["kind"] in ("water", "gift"):
        request(mall, "POST", f"/delivery/tasks/{value['id']}/accept", actor="demo_rider")
        request(mall, "POST", f"/delivery/tasks/{value['id']}/complete", actor="demo_rider")
    if receive:
        return request(mall, "POST", f"/orders/{value['id']}/receive")


def private_proof(mall):
    image = Image.new("RGB", (10, 10), "green")
    output = io.BytesIO()
    image.save(output, "PNG")
    response = mall[0].post(PREFIX + "/media", headers=mall[2]["demo_admin"], files={"file": ("proof.png", output.getvalue(), "image/png")}, data={"kind": "license"})
    assert response.status_code == 200, response.text
    return response.json()["data"]["id"]


def test_cookie_csrf_password_revocation_and_no_register_escalation(mall):
    client = mall[0]
    response = client.post(PREFIX + "/auth/login", json={"username": "demo_user", "password": PASSWORD, "client": "bearer"})
    data = response.json()["data"]
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "csrf_token" not in data["user"] and "password_hash" not in data["user"]
    assert client.post(PREFIX + "/auth/logout").status_code == 403
    changed = client.post(PREFIX + "/auth/password", headers={"X-CSRF-Token": data["csrf_token"]}, json={"old_password": PASSWORD, "new_password": "New-password-2026"})
    assert changed.status_code == 200
    assert client.get(PREFIX + "/auth/me", headers={"Authorization": "Bearer " + data["token"]}).status_code == 401
    assert client.post(PREFIX + "/auth/register", json={"username": "intruder", "password": PASSWORD, "name": "试验", "phone": "13800000003", "role": "admin"}).status_code == 400


def test_cart_inventory_scope_and_split_checkout(mall):
    seeded = mall[1]
    payload = {"address_id": seeded["customer_address_id"], "idempotency_key": str(uuid.uuid4()), "items": [{"product_id": x, "quantity": 1} for x in seeded["product_ids"][:2]]}
    created = request(mall, "POST", "/orders", body=payload)
    assert len(created["orders"]) == 2 and created["total_cents"] == 19600
    assert len({x["merchant_id"] for x in created["orders"]}) == 2
    assert all(len(x["items"]) == 1 for x in created["orders"])
    replay = request(mall, "POST", "/orders", body=payload)
    assert [x["id"] for x in replay["orders"]] == [x["id"] for x in created["orders"]]
    payload["items"][0]["quantity"] = 2
    request(mall, "POST", "/orders", body=payload, expected=409)
    foreign = next(x for x in created["orders"] if x["merchant_id"] != mall[3]["demo_merchant"]["merchant_id"])
    request(mall, "GET", "/orders/" + foreign["id"], actor="demo_merchant", expected=403)
    request(mall, "POST", f"/merchant/orders/{foreign['id']}/ship", actor="demo_merchant", body={"carrier_code": "SF", "tracking_no": "REAL123456"}, expected=403)


def test_concurrent_stock_never_oversells(mall):
    user, product_id = mall[3]["demo_user"], mall[1]["product_ids"][0]
    with db.transaction() as conn:
        conn.execute("UPDATE products SET stock=1 WHERE id=?", (product_id,))

    def attempt(index):
        try:
            with db.transaction() as conn:
                return commerce.create_orders(conn, user, {"address_id": mall[1]["customer_address_id"], "idempotency_key": "concurrent-" + str(index), "items": [{"product_id": product_id, "quantity": 1}]})
        except Exception as exc:
            return getattr(exc, "status_code", 500)

    with ThreadPoolExecutor(max_workers=8) as pool:
        values = list(pool.map(attempt, range(8)))
    assert sum(isinstance(x, dict) for x in values) == 1
    assert values.count(409) == 7
    with db.reading() as conn:
        assert conn.execute("SELECT stock FROM products WHERE id=?", (product_id,)).fetchone()[0] == 0


def test_integer_settlement_idempotency_and_refund_reversal(mall):
    value = order(mall)
    paid_shipped(mall, value, receive=True)
    first = request(mall, "GET", "/finance/summary", actor="demo_merchant")
    assert first["balance_cents"] == 5440
    assert request(mall, "GET", "/finance/summary", actor="demo_merchant_2")["balance_cents"] == 0
    request(mall, "POST", f"/orders/{value['id']}/receive")
    assert request(mall, "GET", "/finance/summary", actor="demo_merchant")["balance_cents"] == 5440
    refund = request(mall, "POST", f"/orders/{value['id']}/refunds", body={"reason": "正常退款", "type": "refund"})
    denied = request(mall, "POST", f"/refunds/{refund['id']}/decision", actor="demo_admin", body={"approve": False, "note": "请先沟通"})
    assert denied["status"] == "rejected"
    request(mall, "POST", f"/orders/{value['id']}/receive")
    assert request(mall, "GET", "/finance/summary", actor="demo_merchant")["balance_cents"] == 5440
    refund = request(mall, "POST", f"/orders/{value['id']}/refunds", body={"reason": "再次完整退款", "type": "refund"})
    approved = request(mall, "POST", f"/refunds/{refund['id']}/decision", actor="demo_admin", body={"approve": True})
    assert approved["status"] == "refunded" and approved["original_total_cents"] == 6800
    assert request(mall, "GET", "/finance/summary", actor="demo_merchant")["balance_cents"] == 0
    with db.reading() as conn:
        assert conn.execute("SELECT SUM(amount_cents) FROM ledgers").fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM settlements").fetchone()[0] == 1
        assert conn.execute("SELECT reversed FROM settlements").fetchone()[0] == 1
        assert conn.execute("SELECT SUM(amount_cents) FROM ledgers WHERE owner_type='referral'").fetchone()[0] == 0


def test_cancel_expiry_late_payment_accounts_and_refunds_without_reconsuming(mall):
    value = order(mall)
    request(mall, "POST", f"/orders/{value['id']}/cancel")
    with db.transaction() as conn:
        restored = conn.execute("SELECT stock FROM products WHERE id=?", (value["items"][0]["product_id"],)).fetchone()[0]
        assert restored == 100
        late = commerce.mark_paid(conn, value["id"], "real-late-reference", provider="wechat", amount_cents=6800)
        assert late["status"] == "refund_pending"
        assert conn.execute("SELECT stock FROM products WHERE id=?", (value["items"][0]["product_id"],)).fetchone()[0] == 100
        refund_id = late["refund_id"]
        commerce.mark_refunded(conn, refund_id, "real-refund-reference")
        commerce.mark_refunded(conn, refund_id, "real-refund-reference")
        assert conn.execute("SELECT SUM(amount_cents) FROM ledgers").fetchone()[0] == 0
        assert conn.execute("SELECT sales_count FROM products WHERE id=?", (value["items"][0]["product_id"],)).fetchone()[0] == 0


def test_withdraw_freezes_does_not_inflate_and_manual_proof_is_idempotent(mall):
    value = order(mall)
    paid_shipped(mall, value, receive=True)
    payload = {"amount_cents": 5000, "idempotency_key": str(uuid.uuid4())}
    withdrawal = request(mall, "POST", "/finance/withdrawals", actor="demo_merchant", body=payload)
    assert request(mall, "POST", "/finance/withdrawals", actor="demo_merchant", body=payload)["id"] == withdrawal["id"]
    summary = request(mall, "GET", "/finance/summary", actor="demo_merchant")
    assert summary["balance_cents"] == 5440 and summary["held_cents"] == 5000 and summary["available_cents"] == 440
    request(mall, "POST", "/finance/withdrawals", actor="demo_merchant", body={"amount_cents": 500, "idempotency_key": str(uuid.uuid4())}, expected=409)
    request(mall, "POST", f"/admin/withdrawals/{withdrawal['id']}/decision", actor="demo_admin", body={"approve": True})
    proof = private_proof(mall)
    manual = {"reference": "BANK-REAL-VERIFIED-001", "proof_media_id": proof, "note": "管理员核对银行真实凭证", "confirm_manual": True}
    for _ in range(2):
        paid = request(mall, "POST", f"/admin/withdrawals/{withdrawal['id']}/manual-payment", actor="demo_admin", body=manual)
        assert paid["payment_confirmation"] == "confirmed_manual"
    summary = request(mall, "GET", "/finance/summary", actor="demo_merchant")
    assert summary["balance_cents"] == 440 and summary["held_cents"] == 0 and summary["paid_out_cents"] == 5000


def test_water_ten_paid_completed_gift_claim_and_refund_reduces_rights(mall):
    water = order(mall, quantity=10, index=2, kind="water")
    assert request(mall, "GET", "/water")["progress"]["available_gifts"] == 0
    paid_shipped(mall, water, receive=True)
    progress = request(mall, "GET", "/water")["progress"]
    assert progress["paid_completed_quantity"] == 10 and progress["available_gifts"] == 1
    payload = {"address_id": mall[1]["customer_address_id"], "idempotency_key": str(uuid.uuid4())}
    gift = request(mall, "POST", "/water/redeem", body=payload)
    assert gift["total_cents"] == 0 and gift["kind"] == "gift"
    assert request(mall, "POST", "/water/redeem", body=payload)["id"] == gift["id"]
    request(mall, "POST", "/water/redeem", body={**payload, "idempotency_key": str(uuid.uuid4())}, expected=409)
    refund = request(mall, "POST", f"/orders/{water['id']}/refunds", body={"reason": "退款十桶", "type": "refund"})
    request(mall, "POST", f"/refunds/{refund['id']}/decision", actor="demo_admin", body={"approve": True})
    progress = request(mall, "GET", "/water")["progress"]
    assert progress["available_gifts"] == 0 and progress["gift_debt"] == 1
    assert request(mall, "GET", "/delivery/stats", actor="demo_rider")["completed_count"] == 1


def test_product_media_upload_review_supplier_revocation_and_true_csv(mall):
    image = Image.new("RGB", (20, 20), "red")
    output = io.BytesIO()
    image.save(output, "PNG")
    response = mall[0].post(PREFIX + "/media", headers=mall[2]["demo_merchant"], files={"file": ("real.png", output.getvalue(), "image/png")})
    assert response.status_code == 200
    medium = response.json()["data"]
    body = {"name": "只测试搜索商品", "category": "茶", "city_id": mall[1]["city_id"], "price_cents": 1234, "stock": 7, "image_ids": [medium["id"]], "description": "真实保存详情"}
    product = request(mall, "POST", "/merchant/products", actor="demo_merchant", body=body)
    assert product["status"] == "pending"
    request(mall, "POST", f"/merchant/products/{product['id']}/inventory", actor="demo_merchant", body={"delta": -10, "reason": "不能伪造减10", "idempotency_key": str(uuid.uuid4())}, expected=409)
    request(mall, "POST", f"/admin/products/{product['id']}/review", actor="demo_admin", body={"approve": True})
    request(mall, "PATCH", "/merchant/products/" + product["id"], actor="demo_merchant_2", body={"price_cents": 1}, expected=404)
    csv = mall[0].get(PREFIX + "/admin/export/products.csv?q=不存在的商品", headers=mall[2]["demo_admin"])
    assert csv.status_code == 200 and "attachment" in csv.headers["content-disposition"]
    assert len(csv.text.strip().splitlines()) == 1
    request(mall, "PATCH", "/admin/merchants/" + product["merchant_id"], actor="demo_admin", body={"status": "rejected"})
    request(mall, "GET", "/merchant/products", actor="demo_merchant", expected=401)
    assert mall[0].get(PREFIX + "/catalog/products/" + product["id"]).status_code == 404


def test_media_private_license_and_invalid_video_cannot_fake_upload(mall):
    proof = private_proof(mall)
    response = mall[0].get(PREFIX + "/media/" + proof, headers=mall[2]["demo_user"])
    assert response.status_code == 403
    fake = mall[0].post(PREFIX + "/media", headers=mall[2]["demo_merchant"], files={"file": ("fake.mp4", b"not a video", "video/mp4")}, data={"kind": "video"})
    assert fake.status_code in (400, 503)


def test_permissions_and_qualifications_cannot_be_set_by_client(mall):
    user = mall[3]["demo_user"]
    joined = request(mall, "POST", "/marketing/join", body={"city_id": mall[1]["city_id"]})
    assert joined["tier"] == 0
    request(mall, "POST", f"/admin/users/{user['id']}/promotion", actor="demo_admin", body={}, expected=409)
    request(mall, "PATCH", "/admin/users/" + user["id"], actor="demo_admin", body={"tier": 5}, expected=400)
    request(mall, "GET", "/marketing/report?city_id=" + mall[1]["city_id"], expected=403)
    request(mall, "PATCH", "/admin/permissions", actor="demo_admin", body={"0": ["admin.all"]}, expected=400)


def test_production_sandbox_and_seed_rejected(mall, monkeypatch):
    value = order(mall)
    monkeypatch.setenv("MALL_ENV", "production")
    request(mall, "POST", f"/orders/{value['id']}/sandbox-pay", expected=403)
    with pytest.raises(Exception) as caught:
        seed()
    assert caught.value.status_code == 403


def test_community_dispatch_scope_followups_and_courier_privacy(mall):
    courier = order(mall)
    paid_shipped(mall, courier)
    assert not request(mall, "GET", "/delivery/tasks?status=available", actor="demo_rider")["items"]
    request(mall, "POST", f"/delivery/tasks/{courier['id']}/accept", actor="demo_rider", expected=409)
    community = order(mall)
    request(mall, "POST", f"/orders/{community['id']}/sandbox-pay")
    request(mall, "POST", f"/merchant/orders/{community['id']}/ship", actor="demo_merchant", body={"carrier_code": "community", "tracking_no": ""})
    tasks = request(mall, "GET", "/delivery/tasks?status=available", actor="demo_rider")["items"]
    assert [x["id"] for x in tasks] == [community["id"]]
    assert "phone" not in tasks[0]["address"] and "detail" not in tasks[0]["address"]
    request(mall, "POST", f"/orders/{community['id']}/receive", expected=409)
    request(mall, "POST", f"/delivery/tasks/{community['id']}/accept", actor="demo_rider")
    request(mall, "POST", f"/delivery/tasks/{community['id']}/complete", actor="demo_rider")
    request(mall, "POST", f"/orders/{community['id']}/receive")
    water = order(mall, index=2, kind="water")
    request(mall, "POST", f"/orders/{water['id']}/sandbox-pay")
    for _ in range(2):
        assert request(mall, "POST", f"/store/orders/{water['id']}/dispatch", actor="demo_store")["status"] == "shipped"
    request(mall, "POST", f"/store/orders/{water['id']}/followups", actor="demo_store", body={"note": "门店内部真实跟进"})
    store_orders = request(mall, "GET", "/store/orders?status=shipped&page=1&page_size=1", actor="demo_store")
    assert store_orders["total"] == 2 and len(store_orders["items"]) == 1
    all_orders = request(mall, "GET", "/store/orders", actor="demo_store")["items"]
    assert next(x for x in all_orders if x["id"] == water["id"])["followups"][0]["note"] == "门店内部真实跟进"
    assert "followups" not in request(mall, "GET", "/orders/" + water["id"])
    with db.transaction() as conn:
        conn.execute("UPDATE stores SET active=0 WHERE id=?", (community["store_id"],))
    assert not request(mall, "GET", "/delivery/tasks?status=available", actor="demo_rider")["items"]
    request(mall, "POST", f"/delivery/tasks/{water['id']}/accept", actor="demo_rider", expected=409)


def test_order_rule_snapshot_fixed_base_and_counterfeit_manual_evidence(mall):
    value = order(mall)
    request(mall, "PATCH", "/admin/settings", actor="demo_admin", body={"merchant_bps": 7000, "platform_bps": 1500}, expected=400)
    request(mall, "PATCH", "/admin/settings", actor="demo_admin", body={"water_gift_every": 11}, expected=400)
    request(mall, "PATCH", "/admin/settings", actor="demo_admin", body={"referral_bps": 600, "store_bps": 900, "counterfeit_multiplier": 2})
    paid_shipped(mall, value, receive=True)
    assert request(mall, "GET", "/finance/summary", actor="demo_store")["balance_cents"] == 408
    assert request(mall, "GET", "/finance/summary", actor="demo_referrer")["balance_cents"] == 612
    refund = request(mall, "POST", f"/orders/{value['id']}/refunds", body={"reason": "提交假货证据后人工核查", "type": "counterfeit"})
    fetched = request(mall, "GET", "/orders/" + value["id"])
    assert fetched["refund"]["expected_compensation_cents"] == 680000
    request(mall, "POST", f"/refunds/{refund['id']}/decision", actor="demo_admin", body={"approve": True, "approved_compensation_cents": 100}, expected=400)
    request(mall, "POST", f"/refunds/{refund['id']}/decision", actor="demo_admin", body={"approve": True, "approved_compensation_cents": 680000})
    compensation = request(mall, "GET", "/admin/compensations", actor="demo_admin")["items"][0]
    assert compensation["status"] == "pending_payment" and compensation["amount_cents"] == 680000
    proof = private_proof(mall)
    payload = {"reference": "BANK-COMPENSATION-REAL-001", "proof_media_id": proof, "note": "管理员已核查真实银行赔偿流水", "confirm_manual": True}
    for _ in range(2):
        assert request(mall, "POST", f"/admin/compensations/{compensation['id']}/manual-payment", actor="demo_admin", body=payload)["status"] == "paid_manual"
    with db.reading() as conn:
        assert conn.execute("SELECT SUM(amount_cents) FROM ledgers").fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM manual_payments").fetchone()[0] == 1


def test_real_ffprobe_mp4_streaming_webm_and_duration_limits(mall, tmp_path, monkeypatch):
    tools = Path(__file__).resolve().parents[2] / "runtime/tools/ffmpeg/ffmpeg-9.0.2-essentials_build/bin"
    probe = Path(os.environ.get("FFPROBE") or shutil.which("ffprobe") or str(tools / "ffprobe.exe"))
    ffmpeg = Path(os.environ.get("FFMPEG") or shutil.which("ffmpeg") or str(probe.with_name("ffmpeg.exe" if os.name == "nt" else "ffmpeg")))
    assert probe.is_file() and ffmpeg.is_file(), "此测试须使用真实ffmpeg/ffprobe，不得用mock通过"
    monkeypatch.setenv("FFPROBE", str(probe))
    monkeypatch.setenv("FFMPEG", str(ffmpeg))
    for name, duration, codec, extra, expected in (
        ("actual-30.mp4", 30, "libx264", ["-preset", "ultrafast"], 200),
        ("actual-recorder.webm", 30, "libvpx", ["-f", "webm", "-live", "1"], 200),
        ("actual-444.mp4", 30, "libx264", ["-preset", "ultrafast", "-pix_fmt", "yuv444p"], 200),
        ("too-short.mp4", 1, "libx264", ["-preset", "ultrafast"], 400),
        ("too-long.mp4", 41, "libx264", ["-preset", "ultrafast"], 400),
    ):
        path = tmp_path / name
        generated = subprocess.run([str(ffmpeg), "-v", "error", "-f", "lavfi", "-i", "color=c=green:s=64x64:r=10", "-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=48000", "-t", str(duration), "-c:v", codec, "-c:a", "libopus" if name.endswith("webm") else "aac", *extra, "-y", str(path)], capture_output=True, timeout=30)
        assert generated.returncode == 0, generated.stderr
        if name.endswith("webm"):
            metadata = subprocess.run([str(probe), "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)], capture_output=True, timeout=15, check=True)
            assert "duration" not in json.loads(metadata.stdout).get("format", {})
        response = mall[0].post(PREFIX + "/media", headers=mall[2]["demo_merchant"], files={"file": (name, path.read_bytes(), "video/webm" if name.endswith("webm") else "video/mp4")}, data={"kind": "video"})
        assert response.status_code == expected, response.text
        if expected == 200:
            medium = response.json()["data"]
            assert medium["mime"] == "video/mp4" and 29.8 <= medium["duration_seconds"] <= 30.2
            with db.reading() as conn:
                actual_path = Path(conn.execute("SELECT path FROM media WHERE id=?", (medium["id"],)).fetchone()[0])
            output = subprocess.run([str(probe), "-v", "error", "-show_entries", "stream=codec_type,codec_name,pix_fmt,width,height", "-of", "json", str(actual_path)], capture_output=True, timeout=15, check=True)
            streams = json.loads(output.stdout)["streams"]
            video = next(x for x in streams if x["codec_type"] == "video")
            audio = next(x for x in streams if x["codec_type"] == "audio")
            assert video["codec_name"] == "h264" and video["pix_fmt"] == "yuv420p" and max(video["width"], video["height"]) <= 1920
            assert audio["codec_name"] == "aac" and actual_path.stat().st_size == medium["size_bytes"]
            content = actual_path.read_bytes()
            assert content[4:8] == b"ftyp" and content.index(b"moov") < content.index(b"mdat")
            if name.endswith("webm"):
                directory = actual_path.parent
                before = set(directory.iterdir())
                with monkeypatch.context() as unavailable:
                    unavailable.setenv("FFMPEG", str(tmp_path / "missing-ffmpeg"))
                    failed = mall[0].post(PREFIX + "/media", headers=mall[2]["demo_merchant"], files={"file": (name, path.read_bytes(), "video/webm")}, data={"kind": "video"})
                    assert failed.status_code == 503 and failed.json()["error"]["code"] == "FFMPEG_UNAVAILABLE"
                assert set(directory.iterdir()) == before


def test_six_tier_promotions_require_distinct_recruits_and_reviewed_licenses(mall):
    user = request(mall, "POST", "/marketing/join", body={"city_id": mall[1]["city_id"]})
    with db.transaction() as conn:
        for index in range(10):
            child = auth.create_user(conn, username=f"real-child-{index}", password=PASSWORD, name=f"直属{index}", city_id=mall[1]["city_id"], referrer_id=user["id"])
            conn.execute("UPDATE users SET tier=0,active=? WHERE id=?", (0 if index == 9 else 1, child["id"]))
    promote = f"/admin/users/{user['id']}/promotion"
    request(mall, "POST", promote, actor="demo_admin", body={}, expected=409)
    with db.transaction() as conn:
        conn.execute("UPDATE users SET active=1 WHERE referrer_id=?", (user["id"],))
    assert request(mall, "POST", promote, actor="demo_admin", body={})["tier"] == 1
    licenses = {}
    for target in range(2, 6):
        with db.transaction() as conn:
            conn.execute("UPDATE users SET tier=? WHERE referrer_id=?", (target - 1, user["id"]))
        kind = "individual" if target == 2 else "company"
        if kind not in licenses:
            request(mall, "POST", promote, actor="demo_admin", body={}, expected=409)
            response = mall[0].post(PREFIX + "/media", headers=mall[2]["demo_user"], files={"file": ("license.pdf", b"%PDF-1.7\nTEST PRIVATE LICENSE\n%%EOF", "application/pdf")}, data={"kind": "license"})
            assert response.status_code == 200
            license_row = request(mall, "POST", "/marketing/licenses", body={"kind": kind, "number": "VERIFIED-LICENSE-" + kind, "media_id": response.json()["data"]["id"]})
            licenses[kind] = license_row["id"]
            request(mall, "POST", promote, actor="demo_admin", body={}, expected=409)
            request(mall, "POST", f"/admin/licenses/{license_row['id']}/review", actor="demo_admin", body={"approve": True, "note": "人工核验营业执照"})
        assert request(mall, "POST", promote, actor="demo_admin", body={})["tier"] == target
    request(mall, "POST", promote, actor="demo_admin", body={}, expected=409)
    request(mall, "POST", f"/admin/licenses/{licenses['company']}/review", actor="demo_admin", body={"approve": False, "note": "执照失效"})
    request(mall, "GET", "/auth/me", expected=401)


def test_buyout_manual_payment_is_private_immutable_and_snapshot_amount(mall):
    store_id = mall[3]["demo_store"]["store_id"]
    path = f"/admin/stores/{store_id}/buyout"
    request(mall, "PATCH", "/admin/settings", actor="demo_admin", body={"buyout_price_cents": 100000})
    request(mall, "POST", path, actor="demo_admin", body={"confirm": False})
    with db.reading() as conn:
        public_image = conn.execute("SELECT id FROM media WHERE kind='image' LIMIT 1").fetchone()[0]
    request(mall, "POST", path, actor="demo_admin", body={"confirm": True, "proof_media_id": public_image, "note": "不允许公开商品图当付款凭证"}, expected=409)
    proof = private_proof(mall)
    payload = {"confirm": True, "proof_media_id": proof, "note": "已核对线下真实经营权付款"}
    confirmed = request(mall, "POST", path, actor="demo_admin", body=payload)
    assert confirmed["amount_cents"] == 100000 and confirmed["status"] == "confirmed_manual"
    request(mall, "PATCH", "/admin/settings", actor="demo_admin", body={"buyout_price_cents": 200000})
    assert request(mall, "POST", path, actor="demo_admin", body=payload)["amount_cents"] == 100000
    request(mall, "POST", path, actor="demo_admin", body={"confirm": False}, expected=409)
    request(mall, "POST", path, actor="demo_admin", body={**payload, "proof_media_id": private_proof(mall)}, expected=409)
