"""2026-11-27: WeChat login/registration, Alipay (simulated and gateway protocol) and simulated bank cards.

Service functions are called directly against an isolated SQLite database. The Alipay gateway test
signs fake gateway responses with a locally generated key pair; it checks the protocol, not Alipay.
"""
import base64
import json
from types import SimpleNamespace
from urllib.parse import urlencode

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi import HTTPException

PASSWORD = "Seed-password-2026"
TEST_CARD = "6222020000000000000"  # Luhn-valid test number (ICBC prefix), never a real card


def expect_error(want, fn, *args, **kwargs):
    with pytest.raises(HTTPException) as caught:
        fn(*args, **kwargs)
    assert caught.value.detail["code"] == want, caught.value.detail
    return caught.value.detail


def body_of(response):
    raw = response.body
    data = json.loads(raw) if isinstance(raw, (bytes, bytearray)) else raw
    return data["data"]


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MALL_ENV", "development")
    monkeypatch.setenv("MALL_DB", str(tmp_path / "mall.sqlite3"))
    monkeypatch.setenv("MALL_MEDIA_ROOT", str(tmp_path / "media"))
    monkeypatch.setenv("MALL_SEED_PASSWORD", PASSWORD)
    monkeypatch.setenv("MALL_PUBLIC_BASE_URL", "https://mall.example.com")
    for name in ("MALL_ENABLE_ALIPAY", "MALL_SIMULATED_PAYMENTS", "WECHATPAY_APP_ID", "WECHAT_MINIAPP_SECRET"):
        monkeypatch.delenv(name, raising=False)
    from server import auth, db, seed
    db.close_local()
    info = seed.seed()

    def user(username):
        with db.reading() as conn:
            return auth.public_user(conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone(), conn)
    yield info, user
    db.close_local()


def goods_order(info, buyer, key):
    from server import catalog
    return catalog.order_create({"items": [{"product_id": info["product_ids"][0], "quantity": 1}],
                                 "address_id": info["customer_address_id"], "idempotency_key": key}, user=buyer)["data"]["orders"][0]


def ledger_total(conn):
    return conn.execute("SELECT COALESCE(SUM(amount_cents),0) FROM ledgers").fetchone()[0]


def test_wechat_login_registers_then_signs_in(env, monkeypatch):
    from server import auth, db, main, wechat_auth
    info, user = env
    monkeypatch.setattr(wechat_auth, "code2session", lambda code: ("wx-test-app", "openid-" + code))
    request = SimpleNamespace(client=SimpleNamespace(host="10.0.0.8"))
    first = body_of(wechat_auth.wechat_login({"code": "alice"}, request))
    assert first["status"] == "need_register" and len(first["ticket"]) > 20
    referrer = user("demo_referrer")
    made = body_of(wechat_auth.wechat_register({"ticket": first["ticket"], "name": "微信用户甲", "phone": "13900000011",
                                                "referral_code": referrer["referral_code"]}, request))
    assert made["status"] == "logged_in" and made["token"] and made["user"]["username"].startswith("wx_")
    assert made["user"]["has_password"] is False and made["user"]["referrer_id"] == referrer["id"]
    expect_error("WECHAT_TICKET", wechat_auth.wechat_register, {"ticket": first["ticket"], "name": "重复", "phone": "13900000012"}, request)
    again = body_of(wechat_auth.wechat_login({"code": "alice"}, request))
    assert again["status"] == "logged_in" and again["user"]["id"] == made["user"]["id"]

    # A WeChat-only account sets its first password without an old one, then signs in with it too.
    wx_user = user(made["user"]["username"])
    assert main.change_password({"new_password": "Wechat-password-2026"}, user=wx_user)["data"]["sessions_revoked"]
    assert user(made["user"]["username"])["has_password"] is True
    expect_error("PASSWORD", main.change_password, {"old_password": "wrong-password-x", "new_password": "Another-password-2026"}, user=user(made["user"]["username"]))
    login = main.login({"username": made["user"]["username"], "password": "Wechat-password-2026", "client": "bearer"}, request)
    assert body_of(login)["user"]["id"] == made["user"]["id"]

    # Disabled accounts are refused; a password account linked to WeChat signs in by WeChat as well.
    with db.transaction() as conn:
        conn.execute("UPDATE users SET active=0 WHERE id=?", (made["user"]["id"],))
    expect_error("ACCOUNT_DISABLED", wechat_auth.wechat_login, {"code": "alice"}, request)
    from server import integrations
    monkeypatch.setattr(integrations, "code2session", lambda code: ("wx-test-app", "openid-" + code))
    integrations.link_wechat(user("demo_user")["id"], "bob")
    assert body_of(wechat_auth.wechat_login({"code": "bob"}, request))["user"]["username"] == "demo_user"
    assert auth.has_password(auth.wechat_only_password()) is False


def test_simulated_alipay_and_bank_card(env):
    from server import catalog, commerce, db, integrations, payments
    info, user = env
    buyer, admin_u = user("demo_user"), user("demo_admin")
    with db.reading() as conn:
        caps = integrations.capabilities(db.settings(conn))
    assert caps["alipay"] == "simulated" and caps["bankcard"] == "simulated" and caps["online_payment"] is True
    assert [m["id"] for m in payments.payment_methods(user=buyer)["data"]["methods"]] == ["alipay", "bankcard"]

    # Alipay cashier (simulated): confirm once, refund on approval at once.
    order = goods_order(info, buyer, "alipay-key-01")
    trade = payments.alipay_create(order["id"], user=buyer)["data"]
    assert trade["mode"] == "simulated" and trade["amount_cents"] == order["total_cents"]
    expect_error("FORBIDDEN", payments.alipay_confirm, order["id"], {"trade_no": trade["trade_no"]}, user=user("demo_referrer"))
    paid = payments.alipay_confirm(order["id"], {"trade_no": trade["trade_no"]}, user=buyer)["data"]
    assert paid["status"] == "paid" and paid["payment_provider"] == "alipay_sim" and paid["payment_method_name"] == "支付宝（模拟）"
    expect_error("ORDER_STATE", payments.alipay_confirm, order["id"], {"trade_no": trade["trade_no"]}, user=buyer)
    refund = catalog.refund_create(order["id"], {"reason": "不想要了"}, user=buyer)["data"]
    assert catalog.refund_decision(refund["id"], {"approve": True, "note": "同意"}, user=admin_u)["data"]["status"] == "refunded"

    # Bank card: Luhn check, code confirmation with counted attempts, then pay with a fresh code.
    expect_error("CARD_NUMBER", payments.bind_card, {"card_number": "6222020000000000001", "holder_name": "张三", "phone": "13800000001"}, user=buyer)
    bound = payments.bind_card({"card_number": TEST_CARD[:4] + " " + TEST_CARD[4:], "holder_name": "张三", "phone": "13800000001"}, user=buyer)["data"]
    card = bound["card"]
    assert card["bank_name"] == "中国工商银行" and card["last4"] == "0000" and card["holder"] == "张*" and card["status"] == "pending"
    wrong = "000000" if bound["sandbox_code"] != "000000" else "111111"
    assert "还可尝试 4 次" in expect_error("CHALLENGE_CODE", payments.verify_card, card["id"], {"challenge_id": bound["challenge_id"], "code": wrong}, user=buyer)["message"]
    assert payments.verify_card(card["id"], {"challenge_id": bound["challenge_id"], "code": bound["sandbox_code"]}, user=buyer)["data"]["status"] == "active"
    expect_error("CHALLENGE", payments.verify_card, card["id"], {"challenge_id": bound["challenge_id"], "code": bound["sandbox_code"]}, user=buyer)
    expect_error("CARD_EXISTS", payments.bind_card, {"card_number": TEST_CARD, "holder_name": "张三", "phone": "13800000001"}, user=buyer)
    assert [c["id"] for c in payments.list_cards(user=buyer)["data"]["items"]] == [card["id"]]
    with db.reading() as conn:
        stored = dict(conn.execute("SELECT * FROM bank_cards WHERE id=?", (card["id"],)).fetchone())
    assert TEST_CARD not in json.dumps(stored), "the full card number is never stored"

    order = goods_order(info, buyer, "card-key-01")
    expect_error("CARD", payments.bankcard_create, order["id"], {"card_id": "bc_missing"}, user=buyer)
    started = payments.bankcard_create(order["id"], {"card_id": card["id"]}, user=buyer)["data"]
    paid = payments.bankcard_confirm(order["id"], {"trade_no": started["trade_no"], "challenge_id": started["challenge_id"], "code": started["sandbox_code"]}, user=buyer)["data"]
    assert paid["status"] == "paid" and paid["payment_provider"] == "bankcard_sim"
    refund = catalog.refund_create(order["id"], {"reason": "买错了"}, user=buyer)["data"]
    assert catalog.refund_decision(refund["id"], {"approve": True, "note": "同意"}, user=admin_u)["data"]["status"] == "refunded"
    assert payments.remove_card(card["id"], user=buyer)["data"]["removed"] is True
    assert payments.list_cards(user=buyer)["data"]["items"] == []
    with db.reading() as conn:
        assert ledger_total(conn) == 0
        assert commerce.get_order(conn, order["id"])["status"] == "refunded"


def test_simulation_is_off_outside_development(env, monkeypatch):
    from server import commerce, db, payments
    info, user = env
    buyer = user("demo_user")
    order = goods_order(info, buyer, "prod-key-01")
    monkeypatch.setenv("MALL_ENV", "production")
    expect_error("ALIPAY_DISABLED", payments.alipay_create, order["id"], user=buyer)
    expect_error("BANKCARD_DISABLED", payments.list_cards, user=buyer)
    with db.transaction() as conn:
        expect_error("SIMULATION_DISABLED", commerce.mark_paid, conn, order["id"], "fake", provider="alipay_sim", amount_cents=order["total_cents"])
    monkeypatch.setenv("MALL_SIMULATED_PAYMENTS", "1")
    assert payments.alipay_create(order["id"], user=buyer)["data"]["mode"] == "simulated"


class FakeAlipay:
    """Answers gateway calls like Alipay: JSON node signed with the 'Alipay' private key."""
    def __init__(self, key, calls):
        self.key, self.calls = key, calls

    def __call__(self, *args, **kwargs):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def sign(self, content):
        return base64.b64encode(self.key.sign(content.encode(), padding.PKCS1v15(), hashes.SHA256())).decode()

    def post(self, url, data=None, headers=None):
        self.calls.append(data)
        biz = json.loads(data["biz_content"])
        if data["method"] == "alipay.trade.precreate":
            node = {"code": "10000", "msg": "Success", "out_trade_no": biz["out_trade_no"], "qr_code": "https://qr.alipay.com/test-qr"}
        else:
            node = {"code": "10000", "msg": "Success", "out_trade_no": biz["out_trade_no"], "trade_no": "2026112722001", "fund_change": "Y", "refund_fee": biz["refund_amount"]}
        content = json.dumps(node, separators=(",", ":"))
        text = '{"%s_response":%s,"sign":"%s"}' % (data["method"].replace(".", "_"), content, self.sign(content))
        return SimpleNamespace(text=text, raise_for_status=lambda: None)


def test_alipay_gateway_protocol(env, monkeypatch, tmp_path):
    from server import catalog, commerce, db, payments
    info, user = env
    buyer, admin_u = user("demo_user"), user("demo_admin")
    app_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    alipay_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    # Alipay's key tool exports bare base64 (no PEM header); both forms are accepted.
    bare = b"".join(app_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).splitlines()[1:-1])
    (tmp_path / "app_private.txt").write_bytes(bare)
    (tmp_path / "alipay_public.pem").write_bytes(alipay_key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    monkeypatch.setenv("MALL_ENABLE_ALIPAY", "1")
    monkeypatch.setenv("ALIPAY_APP_ID", "9021000000000000")
    monkeypatch.setenv("ALIPAY_PRIVATE_KEY_FILE", str(tmp_path / "app_private.txt"))
    monkeypatch.setenv("ALIPAY_PUBLIC_KEY_FILE", str(tmp_path / "alipay_public.pem"))
    calls = []
    monkeypatch.setattr(payments, "HTTP_CLIENT", FakeAlipay(alipay_key, calls))
    with db.transaction() as conn:
        conn.execute("UPDATE settings SET value='true' WHERE key='rules_confirmed'")

    order = goods_order(info, buyer, "gateway-key-01")
    created = payments.alipay_create(order["id"], user=buyer)["data"]
    assert created["mode"] == "gateway" and created["sandbox"] is True and created["qr_code"] == "https://qr.alipay.com/test-qr"
    request = calls[-1]
    signed = payments.sign_content(request)
    app_key.public_key().verify(base64.b64decode(request["sign"]), signed.encode(), padding.PKCS1v15(), hashes.SHA256())
    assert json.loads(request["biz_content"])["total_amount"] == payments.yuan(order["total_cents"])
    assert request["notify_url"] == "https://mall.example.com/mall-api/payments/alipay/notify"

    def notify(params, key=alipay_key):
        params = {**params, "sign_type": "RSA2"}
        params["sign"] = base64.b64encode(key.sign(payments.sign_content(params, ("sign", "sign_type")).encode(), padding.PKCS1v15(), hashes.SHA256())).decode()
        return payments.handle_alipay_notify(urlencode(params).encode())

    base = {"app_id": "9021000000000000", "out_trade_no": created["trade_no"], "trade_no": "2026112722001",
            "trade_status": "TRADE_SUCCESS", "total_amount": payments.yuan(order["total_cents"])}
    assert notify(base, key=app_key).status_code == 400, "a notification not signed by Alipay is rejected"
    with db.reading() as conn:
        assert commerce.get_order(conn, order["id"])["status"] == "pending_payment"
    expect_error("PAYMENT_AMOUNT", payments.handle_alipay_notify, urlencode({**base, "total_amount": "0.01", "sign_type": "RSA2",
                 "sign": base64.b64encode(alipay_key.sign(payments.sign_content({**base, "total_amount": "0.01"}).encode(), padding.PKCS1v15(), hashes.SHA256())).decode()}).encode())
    for attempt in range(2):
        response = notify(base)
        assert response.status_code == 200
        assert response.body == b"success", "both the original and retried notifications must return the exact HTTP bytes"
    with db.reading() as conn:
        paid = commerce.get_order(conn, order["id"])
    assert paid["status"] == "paid" and paid["payment_provider"] == "alipay" and paid["paid_reference"] == "2026112722001"

    # Approval submits the refund to Alipay at once (synchronous result).
    refund = catalog.refund_create(order["id"], {"reason": "不想要了"}, user=buyer)["data"]
    decided = catalog.refund_decision(refund["id"], {"approve": True, "note": "同意"}, user=admin_u)["data"]
    assert decided["status"] == "refunded"
    assert calls[-1]["method"] == "alipay.trade.refund" and json.loads(calls[-1]["biz_content"])["refund_amount"] == payments.yuan(order["total_cents"])
    with db.reading() as conn:
        assert ledger_total(conn) == 0
