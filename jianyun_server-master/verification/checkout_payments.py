"""Exercise signed checkout + duplicate callbacks against disposable local MySQL.
Only posts to 127.0.0.1. The browser form is inspected, never submitted to an external gateway.
"""

import base64
import http.client
import subprocess
import time
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree
from urllib.parse import urlencode
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from application import application
from business import goods, make_water
from localdb import free_port

ALIPAY_TEST = "https://openapi-sandbox.dl.alipaydev.com/gateway.do"


def message(params):
    return "&".join(f"{k}={v}" for k, v in sorted(params.items()) if v).encode()


def merchant_fixture(folder, env, key, index):
    merchant, platform = [rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2)]
    private_file, public_file = [folder / (key + suffix) for suffix in ("test-app", "test-platform")]
    private_file.write_bytes(merchant.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                    serialization.NoEncryption()))
    public_file.write_bytes(platform.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    app = "202600000000000" + str(index)
    seller = "208800000000000" + str(index)
    env.update({key + "APP_ID": app, key + "SELLER_ID": seller, key + "CHANNELS": "wap,page",
                key + "PRIVATE_KEY_FILE": str(private_file), key + "PUBLIC_KEY_FILE": str(public_file)})
    return app, seller, merchant.public_key(), platform


@contextmanager
def local_checkout(api):
    # The fixture's context generates the only database and application secrets used here.
    assert api.scalar("SELECT DATABASE()") == "mall_test"
    assert api.env["MALL_MYSQL_HOST"] == "127.0.0.1" and api.env["SPRING_PROFILES_ACTIVE"] == "test"
    assert api.base.name.startswith("liyun-isolated-")
    api.query("INSERT INTO settings(`key`,value) VALUES('rules_confirmed','true') "
              "ON DUPLICATE KEY UPDATE value='true'")
    left, right = [api.scalar("SELECT merchant_id FROM products WHERE id=%s", (p,)) for p in (api.goods, api.other)]
    assert left != right
    port, old = free_port(), api.port
    env = dict(api.env, MALL_ENABLE_ALIPAY="1", MALL_PUBLIC_BASE_URL="https://shop.example", ALIPAY_GATEWAY=ALIPAY_TEST,
               MALL_DIRECT_MERCHANT_IDS=left, ALIPAY_MERCHANT_ROUTES=right + ":SHOPB", MALL_PORT=str(port),
               MALL_ALLOWED_ORIGINS="http://127.0.0.1:" + str(port))
    merchants = {left: merchant_fixture(api.base, env, "ALIPAY_", 1),
                 right: merchant_fixture(api.base, env, "ALIPAY_SHOPB_", 2)}
    api.port = port
    with (api.base / "payment-test.log").open("wb") as log:
        proc = subprocess.Popen(["java", "-Dfile.encoding=UTF-8", "-Xmx384m", "-jar", "mall.jar",
                                 "--server.address=127.0.0.1", "--server.port=" + str(port)],
                                cwd=api.base, env=env, stdout=log, stderr=log)
        try:
            for _ in range(350):
                if proc.poll() is not None:
                    raise RuntimeError("Local payment fixture exited")
                try:
                    if api.raw("/health")[0] == 200:
                        break
                except OSError:
                    pass
                time.sleep(0.25)
            else:
                raise RuntimeError("Local payment fixture did not become ready")
            yield merchants
        finally:
            api.port = old
            if proc.poll() is None:
                proc.terminate()
                proc.wait(20)


def callback(api, receipt, issuer, amount=None, reference=None):
    app, seller, _, platform = issuer
    fields = {
        "trade_status":"TRADE_SUCCESS", "out_trade_no":receipt["trade_no"],
        "trade_no":reference or ("fixture-" + receipt["trade_no"]), "seller_id":seller, "app_id":app,
        "total_amount":amount or format(Decimal(receipt["amount_cents"]) / 100, ".2f")
    }
    sig = platform.sign(message(fields), padding.PKCS1v15(), hashes.SHA256())
    data = urlencode(dict(fields, sign_type="RSA2", sign=base64.b64encode(sig).decode()))
    connection = http.client.HTTPConnection("127.0.0.1", api.port, timeout=30)
    try:
        connection.request("POST", "/mall-api/payments/alipay/notify", data,
                           {"Content-Type":"application/x-www-form-urlencoded; charset=utf-8"})
        result = connection.getresponse()
        return result.status, result.read().decode()[:60]
    finally:
        connection.close()


def reconcilable(api, before, since):
    # Exercise the mapper's own SQL against the temporary schema without contacting any provider.
    xml = Path(__file__).resolve().parents[1] / "src/main/resources/mapper/PaymentIntegrationMapper.xml"
    sql = ElementTree.parse(xml).find("./select[@id='awaitingAlipay']").text
    for key in ("before", "since", "limit"):
        sql = sql.replace("#{" + key + "}", "%s")
    return {row[1] for row in api.query(sql, (before, since, 20))}


def one_cent_checkout(api, accounts, buyer, kind, channel):
    # Only price a synthetic SKU in the disposable test database. The normal checkout
    # calculates the total. Do not override an order amount or submit a gateway form.
    assert api.base.name.startswith("liyun-isolated-") and api.scalar("SELECT DATABASE()") == "mall_test"
    assert api.env["MALL_MYSQL_HOST"] == "127.0.0.1" and api.env["SPRING_PROFILES_ACTIVE"] == "test"
    product = api.goods if kind == "goods" else api.water
    price = api.scalar("SELECT price_cents FROM products WHERE id=%s", (product,))
    key = f"local-one-cent-{kind}-{channel}"
    def purchase():
        if kind == "goods":
            return api.call("/orders", buyer, goods(api, key))["orders"][0]["id"]
        return make_water(api, key, 1, "tickets" if kind == "ticket" else "orders")

    try:
        api.query("UPDATE products SET price_cents=1 WHERE id=%s", (product,))
        order_id = purchase()
        assert purchase() == order_id
    finally:
        api.query("UPDATE products SET price_cents=%s WHERE id=%s", (price, product))
    path = "/orders/" + order_id
    order = api.call(path, buyer)
    assert order["total_cents"] == 1 and order["status"] == "pending_payment"
    issuer = accounts[order["merchant_id"]]
    start = path + "/payment/alipay"
    receipt = api.call(start, buyer, {"channel": channel})
    assert receipt["sandbox"] and receipt["amount_cents"] == 1 and receipt["form"]["action"] == ALIPAY_TEST
    params = receipt["form"]["fields"].copy()
    issuer[2].verify(base64.b64decode(params.pop("sign")), message(params), padding.PKCS1v15(), hashes.SHA256())
    biz = json.loads(params["biz_content"])
    assert params["app_id"] == issuer[0] and params["method"] == f"alipay.trade.{channel}.pay"
    assert receipt["channel"] == channel and receipt["order_id"] == order_id
    assert params["return_url"] == "https://shop.example/pages/liyun-work/customer?tab=orders&orderId=" + order_id
    if channel == "wap":
        assert biz["quit_url"] == params["return_url"] and biz["seller_id"] == issuer[1]
    assert biz["out_trade_no"] == receipt["trade_no"] and biz["total_amount"] == "0.01"
    assert api.call(start, buyer, {"channel": channel})["trade_no"] == receipt["trade_no"]
    for wrong in ("0.00", "0.02", "0.001"):
        assert callback(api, receipt, issuer, wrong)[0] == 400
    assert api.call(path, buyer)["status"] == "pending_payment"
    with ThreadPoolExecutor(max_workers=12) as pool:
        replies = list(pool.map(lambda _: callback(api, receipt, issuer, "0.01"), range(12)))
    assert set(replies) == {(200, "success")}
    paid = api.call(start + "/refresh", buyer, {})
    assert paid["status"] == "paid"
    if kind == "ticket":
        assert paid["ticket"]["remaining"] == 1
    assert paid["paid_cents"] == 1 and paid["payment_provider"] == "alipay"
    assert api.query("SELECT COUNT(*),MIN(amount_cents),MAX(amount_cents) FROM ledgers WHERE event_key=%s",
                     ("payment:" + order["id"],))[0] == (2, -1, 1)
    api.passed(f"Local CNY 0.01 {channel.upper()} {kind}: one order, verified signed form, three incorrect amounts rejected, "
               "12 signed notifications, one balanced payment. No gateway submission.")


def run(api):
    buyer = "demo_user"
    body = goods(api, "check-routing-0001")
    body["items"].append({"product_id":api.other,"quantity":1})
    orders = api.call("/orders", buyer, body)["orders"]
    assert len(orders) == 2
    with local_checkout(api) as accounts:
        for i, item in enumerate(orders):
            path = "/orders/" + item["id"]
            order = api.call(path, buyer)
            assert order["user_id"] and order["total_cents"] > 0
            owner = accounts[order["merchant_id"]]
            other = next(account for account in accounts.values() if account[0] != owner[0])
            methods = "/payments/methods?orderId=" + order["id"]
            api.call(methods, "outside", expected=403, code="FORBIDDEN")
            allowed = api.call(methods, buyer)["methods"]
            assert any(x["id"] == "alipay" and x.get("channels") == ["wap","page"] and x["sandbox"] for x in allowed)
            operation = path + "/payment/alipay"
            channel = ("wap", "page")[i]
            api.call(operation, buyer, {"channel":channel, "total_cents":1}, expected=400)
            api.call(operation, buyer, {"channel":channel, "merchant_id":"unrelated"}, expected=400)
            api.call(operation, buyer, {"channel":"precreate"}, expected=409)
            with ThreadPoolExecutor(max_workers=8) as pool:
                trades = list(pool.map(lambda _: api.call(operation, buyer, {"channel":channel}), range(8)))
            assert len({x["trade_no"] for x in trades}) == 1
            receipt = trades[0]
            assert receipt["form"]["action"] == ALIPAY_TEST
            params = receipt["form"]["fields"].copy()
            assert params["app_id"] == owner[0] and params["method"] == f"alipay.trade.{channel}.pay"
            assert params["notify_url"] == "https://shop.example/mall-api/payments/alipay/notify"
            signature = base64.b64decode(params.pop("sign"))
            owner[2].verify(signature, message(params), padding.PKCS1v15(), hashes.SHA256())
            biz = json.loads(params["biz_content"])
            assert Decimal(biz["total_amount"]) * 100 == order["total_cents"] == receipt["amount_cents"]
            assert api.scalar("SELECT COUNT(*) FROM payment_trades WHERE order_id=%s", (order["id"],)) == 1
            assert callback(api, receipt, other)[0] == 400
            assert callback(api, receipt, owner, "0.01")[0] == 400
            assert api.call(path, buyer)["status"] == "pending_payment"
            with ThreadPoolExecutor(max_workers=12) as pool:
                replies = list(pool.map(lambda _: callback(api, receipt, owner), range(12)))
            assert set(replies) == {(200,"success")}, set(replies)
            assert callback(api, receipt, owner, reference="different")[0] == 400
            paid = api.call(operation + "/refresh", buyer, {})
            assert paid["status"] == "paid" and paid["paid_cents"] == order["total_cents"]
            assert paid["payment_provider"] == "alipay"
            assert not api.call(methods, buyer)["methods"]
            assert api.query("SELECT COUNT(*),SUM(amount_cents) FROM ledgers WHERE event_key=%s",
                             ("payment:" + order["id"],))[0] == (2,0)
            api.passed(f"{channel} signed merchant checkout, eight retries, twelve simultaneous notices, one balanced payment")
        api.passed("Two merchants: rejected wrong recipient, wrong amount, mismatched repeat and user-supplied order fields")

        late = api.call("/orders", buyer, goods(api, "check-routing-late"))["orders"][0]
        path = "/orders/" + late["id"]
        merchant = accounts[api.call(path, buyer)["merchant_id"]]
        prepared = api.call(path + "/payment/alipay", buyer, {"channel":"wap"})
        created = api.scalar("SELECT updated_at FROM payment_trades WHERE order_id=%s", (late["id"],))
        assert not reconcilable(api, created - 1, 0)
        assert reconcilable(api, created, 0) == {late["id"]}
        api.call(path + "/cancel", buyer, {})
        expiry = api.scalar("SELECT expires_at FROM orders WHERE id=%s", (late["id"],))
        assert reconcilable(api, created, expiry) == {late["id"]}
        assert not reconcilable(api, created, expiry + 1)
        api.passed("Mapper: deferred new requests, excluded paid trades and bounded cancelled-order follow-up")

        with ThreadPoolExecutor(max_workers=12) as pool:
            replies = list(pool.map(lambda _: callback(api, prepared, merchant), range(12)))
        assert set(replies) == {(200, "success")}, set(replies)
        returned = api.call(path, buyer)
        assert returned["status"] == "refund_pending" and returned["payment_provider"] == "alipay"
        assert api.scalar("SELECT COUNT(*) FROM refunds WHERE order_id=%s", (late["id"],)) == 1
        assert api.scalar("SELECT COUNT(*) FROM outbox WHERE operation='refund' AND entity_id=%s",
                          (returned["refund_id"],)) == 1
        assert not reconcilable(api, created + 999, 0)
        assert api.query("SELECT COUNT(*),SUM(amount_cents) FROM ledgers WHERE event_key=%s",
                         ("payment:" + late["id"],))[0] == (2, 0)
        api.passed("Cancelled transaction: 12 signed late notifications produced one refund job and one balanced ledger")
        one_cent_checkout(api, accounts, buyer, "goods", "page")
        for kind in ("goods", "water", "ticket"):
            one_cent_checkout(api, accounts, buyer, kind, "wap")


if __name__ == "__main__":
    with application() as local:
        run(local)
