"""Android checkout against a disposable test JAR, database and local provider fixtures.

Run with python -B verification/android_payments.py after a test-profile package build.
No device or external payment provider is involved. All HTTP tests target loopback.
"""
import base64
import hashlib
import json
import os
import secrets
import socket
import subprocess
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qsl

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from application import application
from business import goods
from checkout_payments import ALIPAY_TEST, callback, merchant_fixture, message
from localdb import free_port
from wechat_payments import PARENT, SERIAL, envelope, notify, parallel

BUYER = "demo_user"
MOBILE = "wx2222222222222222"
ORIGIN = "https://android.example"

# Compile inside the disposable fixture only. Replace transport for both prepay and
# query, keeping the real Java request validation, signing, notifications and ledger.
FIXTURE = """
package isolated;
import cn.jianyun.mall.MallApplication;
import cn.jianyun.mall.service.PaymentChannels;
import cn.jianyun.mall.service.WechatPayGateway;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.boot.SpringApplication;
import org.springframework.context.annotation.*;
import java.nio.file.Path;

@Configuration(proxyBeanMethods = false)
public class AndroidCheckout {
    public static void main(String[] args) {
        if (args.length != 0 || !"test".equals(System.getenv("SPRING_PROFILES_ACTIVE"))
                || !"127.0.0.1".equals(System.getenv("SERVER_ADDRESS"))
                || !"127.0.0.1".equals(System.getenv("MALL_MYSQL_HOST"))
                || !"mall_test".equals(System.getenv("MALL_MYSQL_DATABASE"))
                || !"https://android.example".equals(System.getenv("MALL_PUBLIC_BASE_URL"))
                || !"127.0.0.1".equals(System.getProperty("https.proxyHost"))
                || !Path.of("").toAbsolutePath().getFileName().toString().startsWith("liyun-isolated-"))
            throw new IllegalStateException("Expected the loopback Android fixture");
        new SpringApplication(MallApplication.class, AndroidCheckout.class).run();
    }

    @Bean @Primary
    WechatPayGateway fixtureGateway(ObjectMapper json, PaymentChannels channels) {
        return new WechatPayGateway(json, channels) {
            @Override public boolean configured() { return true; }
            @Override public JsonNode request(String method, String path, Object body) {
                JsonNode data = json.valueToTree(body);
                if ("POST".equals(method) && "/v3/pay/transactions/app".equals(path)
                        && data.path("appid").asText().equals(androidAppId())
                        && data.path("mchid").asText().equals(merchantId())
                        && data.path("notify_url").asText().equals(origin() + "/mall-api/payments/wechat/notify")
                        && data.path("out_trade_no").asText().matches("A[0-9a-f]{31}")
                        && data.path("amount").path("currency").asText().equals("CNY")
                        && data.path("amount").path("total").asLong() > 0
                        && !data.has("payer") && !data.has("sub_mchid") && !data.has("settle_info"))
                    return json.createObjectNode().put("prepay_id",
                            "fixture-" + data.path("out_trade_no").asText() + "-" + data.path("amount").path("total").asLong());
                throw new IllegalArgumentException("Unexpected operation in Android fixture");
            }
            @Override public JsonNode query(String trade) {
                if (!trade.matches("A[0-9a-f]{31}")) throw new IllegalArgumentException("Unexpected order");
                return json.createObjectNode().put("appid",androidAppId()).put("mchid",merchantId())
                    .put("out_trade_no",trade).put("trade_state","NOTPAY").put("trade_state_desc","pending");
            }
        };
    }
}
"""


def compile_fixture(base, env):
    # Only the Spring/Jackson compile dependencies in this test artifact are used.
    with zipfile.ZipFile(base / "mall.jar") as jar:
        for entry in jar.namelist():
            if entry.startswith(("BOOT-INF/lib/spring-", "BOOT-INF/lib/jackson-")) and entry.endswith(".jar"):
                (base / "lib" / Path(entry).name).write_bytes(jar.read(entry))
            elif entry.startswith("BOOT-INF/classes/cn/jianyun/mall/") and entry.endswith(
                    ("/MallApplication.class", "/WechatPayGateway.class", "/PaymentChannels.class")):
                jar.extract(entry, base)
    (base / "AndroidCheckout.java").write_text(FIXTURE, encoding="utf8")
    subprocess.run(["javac", "-proc:none", "-encoding", "UTF-8", "-cp",
                    os.pathsep.join(("BOOT-INF/classes", "lib/*")), "-d", "classes", "AndroidCheckout.java"],
                   cwd=base, env=env, check=True, timeout=60)


@contextmanager
def local_wallets(api):
    assert api.base.name.startswith("liyun-isolated-") and api.scalar("SELECT DATABASE()") == "mall_test"
    assert Path(api.scalar("SELECT @@datadir")).resolve() == (api.base / "data").resolve()
    assert api.env["MALL_MYSQL_HOST"] == "127.0.0.1" and api.env["SPRING_PROFILES_ACTIVE"] == "test"
    assert api.env["LIYUN_MAINTENANCE_ENABLED"] == "false"
    merchant = api.scalar("SELECT merchant_id FROM products WHERE id=%s", (api.goods,))
    assert merchant == api.scalar("SELECT merchant_id FROM products WHERE id=%s", (api.water,))
    api.query("INSERT INTO settings(" + chr(96) + "key" + chr(96) + ",value) VALUES('rules_confirmed','true') "
              "ON DUPLICATE KEY UPDATE value='true'")
    port, old = free_port(), api.port
    env = dict(api.env, MALL_DIRECT_MERCHANT_IDS=merchant, MALL_PORT=str(port), SERVER_PORT=str(port),
               SERVER_ADDRESS="127.0.0.1", MALL_ALLOWED_ORIGINS=f"http://127.0.0.1:{port}",
               MALL_PUBLIC_BASE_URL=ORIGIN, MALL_ENABLE_ALIPAY="1", ALIPAY_GATEWAY=ALIPAY_TEST,
               MALL_ENABLE_ALIPAY_APP="1", WECHATPAY_MODE="direct", WECHATPAY_MCH_ID=PARENT,
               WECHATPAY_APP_ID="wx1111111111111111", WECHATPAY_ANDROID_APP_ID=MOBILE,
               WECHATPAY_CHANNELS="app,native", WECHATPAY_PLATFORM_KEY_ID=SERIAL,
               WECHATPAY_API_V3_KEY=secrets.token_hex(16))
    alipay = merchant_fixture(api.base, env, "ALIPAY_", 1)
    env.update(ALIPAY_CHANNELS="app,wap,page", MALL_ALIPAY_ANDROID_APP_ID=alipay[0])
    # Generate a separate RSA pair for each test wallet and its notification issuer.
    wx_files = {}
    _, _, wx_public, wx_issuer = merchant_fixture(api.base, wx_files, "WECHATPAY_", 2)
    env.update(WECHATPAY_PRIVATE_KEY_FILE=wx_files["WECHATPAY_PRIVATE_KEY_FILE"],
               WECHATPAY_PLATFORM_PUBLIC_KEY_FILE=wx_files["WECHATPAY_PUBLIC_KEY_FILE"])
    (api.base / "lib").mkdir()
    compile_fixture(api.base, env)
    (api.base / "hosts").write_text("127.0.0.1 localhost\n", encoding="ascii")
    # In addition to the Java fixture, disable public DNS and route any accidental
    # HTTPS request to a reserved loopback port which has no listener.
    with socket.socket() as unused, (api.base / "android.log").open("wb") as log:
        unused.bind(("127.0.0.1", 0))
        cmd = ["java", "-Dfile.encoding=UTF-8", "-Xmx384m", "-Djdk.net.hosts.file=hosts",
               "-Dhttps.proxyHost=127.0.0.1", "-Dhttps.proxyPort=" + str(unused.getsockname()[1]),
               "-Dloader.path=classes", "-Dloader.main=isolated.AndroidCheckout", "-cp", "mall.jar",
               "org.springframework.boot.loader.launch.PropertiesLauncher"]
        proc = subprocess.Popen(cmd, cwd=api.base, env=env, stdout=log, stderr=log)
        try:
            api.port = port
            for _ in range(400):
                if proc.poll() is not None:
                    raise RuntimeError("Android test application exited")
                try:
                    if api.raw("/health")[0] == 200:
                        break
                except OSError:
                    pass
                time.sleep(0.25)
            else:
                raise RuntimeError("Android test application startup timed out")
            yield alipay, (wx_public, wx_issuer, AESGCM(env["WECHATPAY_API_V3_KEY"].encode()))
        finally:
            api.port = old
            if proc.poll() is None:
                proc.terminate()
                proc.wait(20)


def create_order(api, kind, provider):
    selection = goods(api, "android-" + kind + "-" + provider, count=2)
    endpoint = "/orders"
    if kind != "goods":
        endpoint = "/water/" + ("tickets" if kind == "ticket" else "orders")
        selection.pop("items")
        selection.update(product_id=api.water, quantity=2)
    quote = api.call("/orders/settlement?kind=" + kind, BUYER,
                     {k: v for k, v in selection.items() if k != "idempotency_key"})
    selection["quote_hash"] = quote["quote_hash"]
    row, = api.call(endpoint, BUYER, selection)["orders"]
    assert api.call(endpoint, BUYER, selection)["orders"][0]["id"] == row["id"]
    assert row["total_cents"] == quote["total_cents"] > 0 and row["kind"] == kind
    assert row["user_id"] == api.scalar("SELECT id FROM users WHERE username=%s", (BUYER,))
    assert row["status"] == "pending_payment"
    return row


def alipay_case(api, order, path, account):
    operation = path + "/payment/alipay"
    params = {"channel": "app"}
    api.call(operation, "outside", params, expected=403, code="FORBIDDEN")
    api.call(operation, BUYER, {**params, "total_cents": 1}, expected=400)
    receipt = api.call(operation, BUYER, params)
    assert receipt["method"] == "alipay" and receipt["channel"] == "app" and receipt["mode"] == "gateway"
    assert receipt["sandbox"] is True and receipt["app_id"] == account[0] and "form" not in receipt
    assert receipt["order_id"] == order["id"] and receipt["amount_cents"] == order["total_cents"]
    pairs = parse_qsl(receipt["order_info"], strict_parsing=True, keep_blank_values=True)
    fields = dict(pairs)
    assert len(fields) == len(pairs) and list(fields) == sorted(fields)
    account[2].verify(base64.b64decode(fields.pop("sign"), validate=True), message(fields),
                      padding.PKCS1v15(), hashes.SHA256())
    assert fields["app_id"] == account[0] and fields["sign_type"] == "RSA2"
    assert fields["method"] == "alipay.trade.app.pay" and "return_url" not in fields
    assert fields["notify_url"] == ORIGIN + "/mall-api/payments/alipay/notify"
    business = json.loads(fields["biz_content"])
    assert business["product_code"] == "QUICK_MSECURITY_PAY" and business["seller_id"] == account[1]
    assert business["total_amount"] == format(Decimal(order["total_cents"]) / 100, ".2f")
    assert business["out_trade_no"] == receipt["trade_no"]
    assert api.call(operation, BUYER, params)["trade_no"] == receipt["trade_no"]
    api.call(path + "/payment", BUYER, {"mode": "app"}, expected=409, code="PAYMENT_STARTED")
    assert callback(api, receipt, account, amount="0.01")[0] == 400
    assert api.call(path, BUYER)["status"] == "pending_payment"
    with ThreadPoolExecutor(12) as pool:
        replies = list(pool.map(lambda _: callback(api, receipt, account), range(12)))
    assert replies == [(200, "success")] * 12
    assert callback(api, receipt, account, reference="different")[0] == 400
    assert api.query("SELECT COUNT(*),MIN(status) FROM payment_trades WHERE order_id=%s",
                     (order["id"],))[0] == (1, "paid")
    return operation


def wechat_case(api, order, path, wallet):
    public, issuer, aead = wallet
    operation = path + "/payment"
    params = {"mode": "app"}
    api.call(operation, "outside", params, expected=403, code="FORBIDDEN")
    api.call(operation, BUYER, {**params, "amount_cents": 1}, expected=400)
    receipt = api.call(operation, BUYER, params)
    assert receipt["provider"] == "wechatpay" and receipt["mode"] == "app"
    assert receipt["order_id"] == order["id"] and receipt["amount_cents"] == order["total_cents"]
    assert receipt["status"] == "pending_payment"
    payment = receipt["payment_params"]
    serial = "A" + hashlib.sha256("|".join([order["id"], order["merchant_id"], PARENT, MOBILE, ""]).encode()).hexdigest()[:31]
    assert payment["prepayid"] == f"fixture-{serial}-{order['total_cents']}"
    assert payment["appid"] == MOBILE and payment["partnerid"] == PARENT and payment["package"] == "Sign=WXPay"
    public.verify(base64.b64decode(payment["sign"], validate=True),
                  "".join(payment[k] + "\n" for k in ("appid", "timeStamp", "nonceStr", "prepayid")).encode(),
                  padding.PKCS1v15(), hashes.SHA256())
    pending = api.call(operation + "/refresh", BUYER, {})
    assert pending["provider_state"] == "NOTPAY" and pending["status"] == "pending_payment"
    assert all(pending[k] == order[k] for k in ("id", "user_id", "total_cents"))
    assert api.call(operation, BUYER, params)["payment_params"]["prepayid"] == payment["prepayid"]
    api.call(path + "/payment/alipay", BUYER, {"channel": "app"}, expected=409, code="PAYMENT_STARTED")
    api.call(operation, BUYER, {"mode": "native"}, expected=409, code="PAYMENT_STARTED")
    methods = api.call("/payments/methods?orderId=" + order["id"], BUYER)
    assert methods["pending_provider"] == "wechat"
    assert next(row for row in methods["methods"] if row["id"] == "wechat")["channels"] == ["app"]
    event = "local-app-" + order["kind"]
    paid = dict(appid=MOBILE, mchid=PARENT, out_trade_no=serial, transaction_id=event,
                trade_type="APP", trade_state="SUCCESS", amount=dict(currency="CNY", total=order["total_cents"]))
    for changed in (dict(appid="wx1111111111111111"), dict(mchid="1000000003"), dict(trade_type="JSAPI"),
                    dict(amount={"currency": "CNY", "total": 1})):
        assert notify(api, envelope(issuer, aead, {**paid, **changed}, "invalid-" + event))[0] != 200
    assert api.call(path, BUYER)["status"] == "pending_payment"
    parallel(api, envelope(issuer, aead, paid, event))
    assert api.scalar("SELECT COUNT(*) FROM integration_events WHERE entity_id=%s AND kind='payment'",
                      (order["id"],)) == 1
    return operation


def run(api):
    with local_wallets(api) as (ali, wx):
        for kind in ("goods", "water", "ticket"):
            for provider in ("alipay", "wechat"):
                order = create_order(api, kind, provider)
                path = "/orders/" + order["id"]
                methods = "/payments/methods?orderId=" + order["id"]
                api.call(methods, "outside", expected=403, code="FORBIDDEN")
                allowed = api.call(methods, BUYER)["methods"]
                assert {m["id"] for m in allowed if "app" in m.get("channels", [])} == {"wechat", "alipay"}
                operation = (alipay_case(api, order, path, ali) if provider == "alipay"
                             else wechat_case(api, order, path, wx))
                # Never request an outbound Alipay lookup. The committed payment must be present first.
                amount = order["total_cents"]
                assert api.query("SELECT status,payment_provider,paid_cents FROM orders WHERE id=%s",
                                 (order["id"],))[0] == ("paid", provider, amount)
                api.call(operation + "/refresh", "outside", {}, expected=403, code="FORBIDDEN")
                paid = api.call(operation + "/refresh", BUYER, {})
                assert all(paid[k] == order[k] for k in ("id", "user_id", "total_cents"))
                assert paid["status"] == "paid" and paid["payment_provider"] == provider
                assert paid["paid_cents"] == amount and paid["paid_at"]
                assert not api.call(methods, BUYER)["methods"]
                assert api.query("SELECT COUNT(*),MIN(amount_cents),MAX(amount_cents) FROM ledgers WHERE event_key=%s",
                                 ("payment:" + order["id"],))[0] == (2, -amount, amount)
                api.passed(f"Android {kind} {provider}: checkout, ownership, signature, same-order retry, "
                           "12 notifications, single balanced payment")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    with application() as api:
        run(api)
