"""Offline WeChat API v3 contract checks. Disposable test classpath, loopback, synthetic keys, no WX login."""
import base64
import hashlib
import http.client
import json
import secrets
import shutil
import subprocess
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from application import ROOT, application
from localdb import free_port
from business import goods

APP = "wxLocalFixture"
PARENT = "1000000001"
SHOP = "1000000002"
SERIAL = "PUB_KEY_ID_LOCAL_ONLY"


@contextmanager
def local_sandbox(api):
    assert api.scalar("SELECT DATABASE()") == "mall_test"
    assert api.env["MALL_MYSQL_HOST"] == "127.0.0.1" and api.env["SPRING_PROFILES_ACTIVE"] == "test"
    assert api.base.name.startswith("liyun-isolated-")
    with zipfile.ZipFile(api.base / "mall.jar") as jar:
        assert not any("WechatSandboxApplication" in name for name in jar.namelist())
    folder = api.base / "classes" / "isolated"
    folder.mkdir(parents=True)
    for source in (ROOT/"target/test-classes/isolated").glob("WechatSandboxApplication*.class"):
        shutil.copy2(source, folder/source.name)
    assert (folder/"WechatSandboxApplication.class").exists(), "Run the Java build with tests first"
    api.query("INSERT INTO settings(" + chr(96) + "key" + chr(96) + ",value) VALUES('rules_confirmed','true') "
              "ON DUPLICATE KEY UPDATE value='true'")
    merchant = api.scalar("SELECT merchant_id FROM products WHERE id=%s",(api.goods,))
    buyer = api.scalar("SELECT id FROM users WHERE username='demo_user'")
    api.query("INSERT INTO integration_bindings(user_id,app_id,openid,created_at) VALUES(%s,%s,'local-buyer',UNIX_TIMESTAMP())",
              (buyer,APP))
    signing, issuer = [rsa.generate_private_key(public_exponent=65537,key_size=2048) for _ in range(2)]
    app_file, platform_file = api.base/"wx-app",api.base/"wx-platform"
    app_file.write_bytes(signing.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                                               serialization.NoEncryption()))
    platform_file.write_bytes(issuer.public_key().public_bytes(serialization.Encoding.PEM,
                                                               serialization.PublicFormat.SubjectPublicKeyInfo))
    secret=secrets.token_hex(16)
    port,old=free_port(),api.port
    env = dict(api.env, SERVER_ADDRESS="127.0.0.1", SERVER_PORT=str(port), MALL_PORT=str(port),
        MALL_ALLOWED_ORIGINS="http://127.0.0.1:"+str(port), MALL_PUBLIC_BASE_URL="https://wx.example",
        WECHATPAY_MODE="partner", WECHATPAY_MCH_ID=PARENT,WECHATPAY_APP_ID=APP,WECHATPAY_SUB_MERCHANTS=merchant+":"+SHOP,
        WECHATPAY_CHANNELS="jsapi",WECHAT_MINIAPP_SECRET="unused-in-offline-check",
        WECHATPAY_PRIVATE_KEY_FILE=str(app_file),WECHATPAY_PLATFORM_KEY_ID=SERIAL,
        WECHATPAY_PLATFORM_PUBLIC_KEY_FILE=str(platform_file),WECHATPAY_API_V3_KEY=secret)
    api.port=port
    with (api.base/"wx-local.log").open("wb") as dest:
        proc=subprocess.Popen(["java","-Dfile.encoding=UTF-8","-Xmx384m","-Dloader.path=classes",
            "-Dloader.main=isolated.WechatSandboxApplication","-cp","mall.jar",
            "org.springframework.boot.loader.launch.PropertiesLauncher"],cwd=api.base,env=env,stdout=dest,stderr=dest)
        try:
            for _ in range(400):
                if proc.poll() is not None:
                    diagnostics=(api.base/"wx-local.log").read_text(encoding="utf8",errors="replace")
                    print([x[:170] for x in diagnostics.splitlines() if "Caused by:" in x or "Exception:" in x][-3:])
                    raise RuntimeError("WeChat fixture startup failed")
                try:
                    if api.raw("/health")[0]==200: break
                except OSError: pass
                time.sleep(0.25)
            else: raise RuntimeError("WeChat fixture startup timeout")
            yield signing.public_key(),issuer,AESGCM(secret.encode())
        finally:
            api.port=old
            if proc.poll() is None:
                proc.terminate()
                proc.wait(20)


def envelope(issuer,aead,receipt,event_id,refund=False,age=0,broken=False):
    associated="refund" if refund else "transaction"
    nonce=secrets.token_hex(6)
    blob=aead.encrypt(nonce.encode(),json.dumps(receipt).encode(),associated.encode())
    if broken: blob=blob[:-1]+bytes([blob[-1]^1])
    body=json.dumps({"id":event_id,"event_type":"REFUND.SUCCESS" if refund else "TRANSACTION.SUCCESS",
        "resource_type":"encrypt-resource","resource":{"algorithm":"AEAD_AES_256_GCM","nonce":nonce,
            "associated_data":associated, "original_type":associated,"ciphertext":base64.b64encode(blob).decode()}}).encode()
    ts=str(int(time.time())-age)
    salt=secrets.token_hex(12)
    signature=issuer.sign((ts+"\n"+salt+"\n").encode()+body+b"\n",padding.PKCS1v15(),hashes.SHA256())
    return body,{"Wechatpay-Timestamp":ts,"Wechatpay-Nonce":salt,"Wechatpay-Serial":SERIAL,
                 "Wechatpay-Signature":base64.b64encode(signature).decode(),"Content-Type":"application/json"}


def notify(api,notice,refund=False):
    conn=http.client.HTTPConnection("127.0.0.1",api.port,timeout=20)
    try:
        path="/mall-api/"+("refunds" if refund else "payments")+"/wechat/notify"
        conn.request("POST",path,*notice)
        res=conn.getresponse()
        body=json.loads(res.read())
        return res.status,body.get("code",body.get("error",{}).get("code","unknown"))
    finally: conn.close()


def parallel(api,notice,refund=False):
    with ThreadPoolExecutor(12) as pool:
        results=list(pool.map(lambda _:notify(api,notice,refund),range(12)))
    assert results==[(200,"SUCCESS")]*12, results


def run(api):
    initial=api.scalar("SELECT stock FROM products WHERE id=%s",(api.goods,))
    oid=api.call("/orders","demo_user",goods(api,"wx-local-001"))["orders"][0]["id"]
    path="/orders/"+oid
    with local_sandbox(api) as (public,issuer,aead):
        prepay=api.call(path+"/payment","demo_user",{"mode":"jsapi"})
        payload=prepay["payment_params"]
        assert payload["signType"]=="RSA" and payload["appId"]==APP
        public.verify(base64.b64decode(payload["paySign"]),
                      "".join(payload[field]+"\n" for field in ("appId","timeStamp","nonceStr","package")).encode(),
                      padding.PKCS1v15(),hashes.SHA256())
        number=api.scalar("SELECT external_no FROM integration_attempts WHERE kind='payment' AND entity_id=%s",(oid,))
        assert payload["package"]=="prepay_id=fixture-"+number
        assert api.scalar("SELECT status FROM orders WHERE id=%s",(oid,))=="pending_payment"
        api.passed("Local WeChat v3 JSAPI prepay, bound buyer, sub-merchant and independent verification of paySign")
        payment={"out_trade_no":number,"transaction_id":"LOCAL_WX_001","sp_mchid":PARENT,"sp_appid":APP,
                 "sub_mchid":SHOP,"trade_state":"SUCCESS","amount":{"currency":"CNY","total":6800}}
        notice=envelope(issuer,aead,payment,"local-pay")
        assert notify(api,(notice[0]+b" ",notice[1]))[0]!=200
        assert notify(api,envelope(issuer,aead,payment,"stale",age=600))[0]!=200
        assert notify(api,envelope(issuer,aead,payment,"broken",broken=True))[0]!=200
        for changed in [dict(sub_mchid="1000000003"),dict(amount={"currency":"CNY","total":1}),
                        dict(sp_appid="other"),dict(trade_state="CLOSED")]:
            assert notify(api,envelope(issuer,aead,dict(payment,**changed),"bad"))[0]!=200
        assert api.scalar("SELECT COUNT(*) FROM integration_events WHERE kind='payment'")==0
        assert api.scalar("SELECT status FROM orders WHERE id=%s",(oid,))=="pending_payment"
        api.passed("Rejected bad signatures, stale callbacks, AEAD failures, wrong sub-merchant, app, amount and trade state")
        parallel(api,notice)
        assert notify(api,envelope(issuer,aead,dict(payment,transaction_id="other"),"local-pay"))[0]==409
        assert api.scalar("SELECT COUNT(*) FROM integration_events WHERE event_id='local-pay'")==1
        assert api.query("SELECT status,payment_provider,paid_cents FROM orders WHERE id=%s",(oid,))[0]==("paid","wechat",6800)
        assert api.query("SELECT COUNT(*),SUM(amount_cents) FROM ledgers WHERE event_key=%s",("payment:"+oid,))[0]==(2,0)
        api.passed("12 signed WeChat payment notifications produced a single balanced payment")
        rid="local_refund_1"
        refund_no="R"+hashlib.sha256(rid.encode()).hexdigest()[:31]
        api.query("""INSERT INTO refunds(id,order_id,reason,type,status,original_status,original_total_cents,created_at)
                  VALUES(%s,%s,'local','refund','approved','paid',6800,UNIX_TIMESTAMP())""",(rid,oid))
        api.query("""INSERT INTO integration_attempts(kind,entity_id,external_no,updated_at)
                  VALUES('refund',%s,%s,UNIX_TIMESTAMP())""",(rid,refund_no))
        receipt={"out_refund_no":refund_no,"refund_id":"LOCAL_REFUND_1","transaction_id":"LOCAL_WX_001",
                 "sp_mchid":PARENT,"sub_mchid":SHOP,"refund_status":"SUCCESS",
                 "amount":{"total":6800,"refund":6800,"currency":"CNY"}}
        wrong=dict(receipt,transaction_id="unrelated")
        assert notify(api,envelope(issuer,aead,wrong,"bad-refund",True),True)[0]!=200
        assert api.scalar("SELECT status FROM orders WHERE id=%s",(oid,))=="paid"
        parallel(api,envelope(issuer,aead,receipt,"local-refund",True),True)
        assert api.scalar("SELECT status FROM orders WHERE id=%s",(oid,))=="refunded"
        assert api.query("SELECT COUNT(*),SUM(amount_cents) FROM ledgers WHERE event_key=%s",("refund:"+oid,))[0]==(2,0)
        assert api.scalar("SELECT stock FROM products WHERE id=%s",(api.goods,))==initial
        api.passed("12 signed WeChat refund notifications restored stock exactly once and balanced the refund ledger")


if __name__=="__main__":
    if not __debug__: raise RuntimeError("Assertions required")
    with application() as api: run(api)
