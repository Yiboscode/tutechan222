"""Shared fixtures for the API suite.

Every role has two subjects (A and B: two merchants, stores, riders, consumers and
promoters) in different cities and communities; each case creates its own data.
Set MALL_TEST_EVIDENCE_DIR to also write one JSON record per checked case.
"""
import io
import json
import os
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from server import auth, commerce, db
from server.main import create_app

PASSWORD = "Test-password-2026"
PREFIX = "/mall-api"
# Optional per-case JSON records; nothing is written unless the directory is configured.
EVIDENCE_DIR = Path(os.environ["MALL_TEST_EVIDENCE_DIR"]) if os.environ.get("MALL_TEST_EVIDENCE_DIR") else None
_evidence_seq = 0


def record_evidence(case_id, method, path, role, subject, expected_http, actual_http,
                    expected_business, actual_business, status, notes=""):
    """Record one checked case (only when MALL_TEST_EVIDENCE_DIR is set)."""
    global _evidence_seq
    _evidence_seq += 1
    evidence = {
        "case_id": case_id, "method": method, "path": path, "role": role,
        "subject": subject, "expected_http": expected_http, "actual_http": actual_http,
        "expected_business": expected_business, "actual_business": actual_business,
        "status": status, "notes": notes,
    }
    fname = f"{case_id}-{_evidence_seq:05d}.json"
    if EVIDENCE_DIR is None:
        return fname
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    (EVIDENCE_DIR / fname).write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    return fname


def _mysql_fixture(monkeypatch, request):
    from server import mysql_db

    config = mysql_db.configuration()
    if config["host"] not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("MySQL API fixtures require an isolated loopback MySQL instance")
    schema = "mall_api_test_" + uuid.uuid4().hex
    with mysql_db.open_connection(config).raw as connection:
        with connection.cursor() as cursor:
            cursor.execute(f"CREATE DATABASE `{schema}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin")
    def remove_fixture():
        db.close_local()
        with mysql_db.open_connection(config).raw as connection:
            with connection.cursor() as cursor:
                cursor.execute(f"DROP DATABASE `{schema}`")
    request.addfinalizer(remove_fixture)
    monkeypatch.setenv("MALL_DB_ENGINE", "mysql")
    monkeypatch.setenv("MALL_MYSQL_DATABASE", schema)
    db.initialize_mysql()


@pytest.fixture
def env(tmp_path, monkeypatch, request):
    """隔离环境：两个城市、两个小区、A/B 双主体全套角色。"""
    monkeypatch.setattr(auth, "PASSWORD_ITERATIONS", 10_000)
    monkeypatch.setenv("MALL_ENV", "development")
    monkeypatch.setenv("MALL_DB", str(tmp_path / "test.sqlite3"))
    monkeypatch.setenv("MALL_MEDIA_ROOT", str(tmp_path / "media"))
    monkeypatch.setenv("MALL_SEED_PASSWORD", PASSWORD)
    monkeypatch.setenv("MALL_LOGISTICS_PROVIDER", "mock")
    monkeypatch.setenv("MALL_PROFITSHARING_PROVIDER", "disabled")
    if os.environ.get("MALL_TEST_MYSQL") == "1":
        _mysql_fixture(monkeypatch, request)
    db.init_db()
    with TestClient(create_app()) as client:
        fixtures = _build_fixtures(client, tmp_path)
        # 干净 client 用于匿名请求（不携带 cookie）
        with TestClient(create_app()) as anon_client:
            fixtures["anon_client"] = anon_client
            yield fixtures


def _mkhash(pw):
    return auth.password_hash(pw)


def _login(client, username, password=PASSWORD, bearer=True):
    body = {"username": username, "password": password}
    if bearer:
        body["client"] = "bearer"
    r = client.post(PREFIX + "/auth/login", json=body)
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _build_fixtures(client, tmp_path):
    """构建 A/B 双主体夹具，返回 dict。"""
    pw_hash = _mkhash(PASSWORD)
    with db.transaction() as conn:
        _insert_all_fixtures(conn, tmp_path, pw_hash)
    # 事务提交后再登录（避免嵌套连接锁冲突）
    tokens = {}
    for uname in ("admin_a", "admin_b", "merchant_a", "merchant_b", "store_a", "store_b",
                  "rider_a", "rider_b", "user_a", "user_b", "referrer_a", "referrer_b"):
        data = _login(client, uname)
        tokens[uname] = {"Authorization": "Bearer " + data["token"], "csrf": data["csrf_token"]}
    return {
        "client": client, "city_a": _STATE["city_a"], "city_b": _STATE["city_b"],
        "com_a1": _STATE["com_a1"], "com_a2": _STATE["com_a2"], "com_b1": _STATE["com_b1"], "com_b2": _STATE["com_b2"],
        "admin": tokens["admin_a"], "admin_b": tokens["admin_b"],
        "merchants": _STATE["merchants"], "stores": _STATE["stores"], "riders": _STATE["riders"],
        "consumers": _STATE["consumers"], "referrers": _STATE["referrers"],
        "products": _STATE["products"], "tokens": tokens,
    }


_STATE = {}


def _insert_all_fixtures(conn, tmp_path, pw_hash):
    city_a = db.uid("city_"); city_b = db.uid("city_")
    conn.execute("INSERT INTO cities VALUES(?,?,1)", (city_a, "A市"))
    conn.execute("INSERT INTO cities VALUES(?,?,1)", (city_b, "B市"))
    com_a1 = db.uid("com_"); com_a2 = db.uid("com_")
    com_b1 = db.uid("com_"); com_b2 = db.uid("com_")
    for cid, name in ((com_a1, "A市1号小区"), (com_a2, "A市2号小区")):
        conn.execute("INSERT INTO communities VALUES(?,?,?,?,?,1)", (cid, city_a, name, 29.11, 110.47))
    for cid, name in ((com_b1, "B市1号小区"), (com_b2, "B市2号小区")):
        conn.execute("INSERT INTO communities VALUES(?,?,?,?,?,1)", (cid, city_b, name, 30.11, 111.47))
    auth.create_user(conn, username="admin_a", password=PASSWORD, name="管理员A", role="admin", city_id=city_a, password_hash_value=pw_hash)
    auth.create_user(conn, username="admin_b", password=PASSWORD, name="管理员B", role="admin", city_id=city_b, password_hash_value=pw_hash)
    merchants = {}
    for tag, city, com in (("a", city_a, com_a1), ("b", city_b, com_b1)):
        mid = db.uid("mer_")
        conn.execute("INSERT INTO merchants(id,name,city_id,source,status) VALUES(?,?,?,?,?)", (mid, f"商家{tag.upper()}", city, "本地测试", "approved"))
        m = auth.create_user(conn, username=f"merchant_{tag}", password=PASSWORD, name=f"商家{tag.upper()}", role="merchant", city_id=city, merchant_id=mid, password_hash_value=pw_hash)
        m_addr = db.uid("ad_")
        conn.execute("INSERT INTO addresses(id,user_id,name,phone,city_id,community_id,detail,latitude,longitude,is_default) VALUES(?,?,?,?,?,?,?,?,?,1)",
                     (m_addr, m["id"], f"商家{tag.upper()}", "13800000001", city, com, f"商家地址{tag.upper()}", 29.11, 110.47))
        merchants[tag] = {"user": m, "merchant_id": mid, "city_id": city, "community_id": com, "address_id": m_addr}
    stores = {}
    for tag, city, com in (("a", city_a, com_a1), ("b", city_b, com_b1)):
        sid = db.uid("st_")
        conn.execute("INSERT INTO stores(id,name,city_id,community_id,latitude,longitude) VALUES(?,?,?,?,?,?)", (sid, f"门店{tag.upper()}", city, com, 29.11, 110.47))
        s = auth.create_user(conn, username=f"store_{tag}", password=PASSWORD, name=f"店长{tag.upper()}", role="store", city_id=city, store_id=sid, password_hash_value=pw_hash)
        stores[tag] = {"user": s, "store_id": sid, "city_id": city, "community_id": com}
    riders = {}
    for tag, city in (("a", city_a), ("b", city_b)):
        r = auth.create_user(conn, username=f"rider_{tag}", password=PASSWORD, name=f"配送员{tag.upper()}", role="rider", city_id=city, password_hash_value=pw_hash)
        riders[tag] = r
    consumers = {}
    for tag, city, com in (("a", city_a, com_a1), ("b", city_b, com_b1)):
        u = auth.create_user(conn, username=f"user_{tag}", password=PASSWORD, name=f"消费者{tag.upper()}", phone="13800000001", role="user", city_id=city, password_hash_value=pw_hash)
        addr = db.uid("ad_")
        conn.execute("INSERT INTO addresses(id,user_id,name,phone,city_id,community_id,detail,latitude,longitude,is_default) VALUES(?,?,?,?,?,?,?,?,?,1)",
                     (addr, u["id"], f"消费者{tag.upper()}", "13800000001", city, com, f"测试地址{tag.upper()}", 29.11, 110.47))
        consumers[tag] = {"user": u, "address_id": addr, "city_id": city, "community_id": com}
    referrers = {}
    for tag, city in (("a", city_a), ("b", city_b)):
        ref = auth.create_user(conn, username=f"referrer_{tag}", password=PASSWORD, name=f"推广员{tag.upper()}", role="user", city_id=city, password_hash_value=pw_hash)
        conn.execute("UPDATE users SET tier=0 WHERE id=?", (ref["id"],))
        ref["tier"] = 0
        referrers[tag] = ref
    products = {}
    for tag in ("a", "b"):
        m = merchants[tag]
        for kind, idx in (("goods", 0), ("water", 1)):
            pid = db.uid("p_")
            mid_media = db.uid("m_")
            path = Path(tmp_path) / "media" / mid_media
            path.parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (64, 48), (10, 60, 30)).save(path, "PNG")
            conn.execute("INSERT INTO media VALUES(?,?,?,?,?,?,?,?)", (mid_media, m["user"]["id"], "image", "image/png", str(path), path.stat().st_size, None, db.now()))
            conn.execute("INSERT INTO products(id,name,category,city_id,merchant_id,kind,price_cents,stock,status,description,images,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (pid, f"{tag.upper()}{'商品' if kind=='goods' else '水'}", "分类", m["city_id"], m["merchant_id"], kind, 6800 if kind=="goods" else 1600, 100, "approved", "测试商品", commerce.serial([mid_media]), db.now(), db.now()))
            products[f"{tag}_{kind}"] = pid
    _STATE.clear()
    _STATE.update({"city_a": city_a, "city_b": city_b, "com_a1": com_a1, "com_a2": com_a2,
                   "com_b1": com_b1, "com_b2": com_b2, "merchants": merchants,
                   "stores": stores, "riders": riders, "consumers": consumers,
                   "referrers": referrers, "products": products})


def h(env, actor="user_a"):
    """取某账号的认证头。actor 可为 username 或 ('role', tag) 形式。"""
    return env["tokens"][actor]


def req(env, method, path, actor="user_a", body=None, expected=None, **kwargs):
    """发起请求。actor 为 username。返回 (response, json_data)。"""
    headers = dict(env["tokens"][actor])
    r = env["client"].request(method, PREFIX + path, headers=headers, json=body, **kwargs)
    data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if expected is not None:
        assert r.status_code == expected, f"{method} {path} expected {expected} got {r.status_code}: {r.text[:300]}"
    return r, data


def anon(env, method, path, body=None, expected=None, **kwargs):
    """匿名请求（无认证头、无 cookie，使用干净的 anon_client）。"""
    r = env["anon_client"].request(method, PREFIX + path, json=body, **kwargs)
    data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if expected is not None:
        assert r.status_code == expected, f"ANON {method} {path} expected {expected} got {r.status_code}: {r.text[:300]}"
    return r, data


def order(env, actor="user_a", quantity=1, product=None, kind="goods", key=None, address=None):
    """创建订单。"""
    consumer = env["consumers"]["a" if actor == "user_a" else "b"]
    pid = product or (env["products"]["a_water" if kind == "water" else "a_goods"] if actor == "user_a" else env["products"]["b_water" if kind == "water" else "b_goods"])
    payload = {"address_id": address or consumer["address_id"], "idempotency_key": key or str(uuid.uuid4()), "items": [{"product_id": pid, "quantity": quantity}]}
    if kind == "water":
        payload = {"address_id": payload["address_id"], "idempotency_key": payload["idempotency_key"], "product_id": pid, "quantity": quantity}
        r, d = req(env, "POST", "/water/orders", actor=actor, body=payload, expected=200)
    else:
        r, d = req(env, "POST", "/orders", actor=actor, body=payload, expected=200)
    return d["data"]["orders"][0] if kind != "water" else d["data"]["orders"][0]


def pay_and_ship(env, value, actor="user_a", receive=False):
    """沙箱支付 + 发货（+ 社区配送流转）。"""
    req(env, "POST", f"/orders/{value['id']}/sandbox-pay", actor=actor, expected=200)
    m_actor = "merchant_a" if value["merchant_id"] == env["merchants"]["a"]["merchant_id"] else "merchant_b"
    if value["kind"] in ("water", "gift"):
        req(env, "POST", f"/merchant/orders/{value['id']}/ship", actor=m_actor, body={"carrier_code": "community", "tracking_no": ""}, expected=200)
        r_actor = "rider_a" if env["riders"]["a"]["city_id"] == value.get("city_id", env["city_a"]) else "rider_b"
        req(env, "POST", f"/delivery/tasks/{value['id']}/accept", actor=r_actor, expected=200)
        req(env, "POST", f"/delivery/tasks/{value['id']}/complete", actor=r_actor, expected=200)
    else:
        req(env, "POST", f"/merchant/orders/{value['id']}/ship", actor=m_actor, body={"carrier_code": "SF", "tracking_no": "SF1234567890"}, expected=200)
    if receive:
        req(env, "POST", f"/orders/{value['id']}/receive", actor=actor, expected=200)
    return value


def private_proof(env, actor="admin_a"):
    """上传管理员私有凭证（kind=license）。"""
    buf = io.BytesIO()
    Image.new("RGB", (10, 10), "green").save(buf, "PNG")
    r = env["client"].post(PREFIX + "/media", headers=env["tokens"][actor],
                           files={"file": ("proof.png", buf.getvalue(), "image/png")}, data={"kind": "license"})
    assert r.status_code == 200, r.text
    return r.json()["data"]["id"]