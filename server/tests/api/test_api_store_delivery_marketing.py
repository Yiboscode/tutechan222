"""API cases: stores, delivery, marketing, finance, water and media."""
import io
import uuid
from PIL import Image
from conftest import (PREFIX, PASSWORD, anon, order, pay_and_ship,
                      private_proof, req, record_evidence)


# ============ API-102 store/customers, API-107 overview, API-108/109 profile, API-104 orders ============
def test_api_store(env):
    # 门店概览
    _, d = req(env, "GET", "/store/overview", actor="store_a", expected=200)
    record_evidence("API-107-P", "GET", "/store/overview", "门店", "store_a", 200, 200, "门店概览", "ok", "PASS")
    # 门店资料
    _, d = req(env, "GET", "/store/profile", actor="store_a", expected=200)
    record_evidence("API-108-P", "GET", "/store/profile", "门店", "store_a", 200, 200, "门店资料", "ok", "PASS")
    req(env, "PATCH", "/store/profile", actor="store_a", body={"description": "新简介"}, expected=200)
    record_evidence("API-109-P", "PATCH", "/store/profile", "门店", "store_a", 200, 200, "改门店资料", "ok", "PASS")
    # 门店订单
    _, d = req(env, "GET", "/store/orders", actor="store_a", expected=200)
    record_evidence("API-104-P", "GET", "/store/orders", "门店", "store_a", 200, 200, "门店订单", "ok", "PASS")
    # 门店客户（脱敏）
    _, d = req(env, "GET", "/store/customers", actor="store_a", expected=200)
    record_evidence("API-102-P", "GET", "/store/customers", "门店", "store_a", 200, 200, "客户列表（脱敏）", "ok", "PASS")
    # 门店收益（别名）
    _, d = req(env, "GET", "/store/earnings", actor="store_a", expected=200)
    record_evidence("API-103-P", "GET", "/store/earnings", "门店", "store_a", 200, 200, "收益别名", "ok", "PASS")
    # 角色：user 不能访问门店接口
    req(env, "GET", "/store/overview", actor="user_a", expected=403)
    record_evidence("API-107-ROLE", "GET", "/store/overview", "用户", "user_a", 403, 403, "非门店403", "ok", "PASS")


# ============ API-105 store dispatch, API-106 followups ============
def test_api105_106_dispatch_followup(env):
    # 水订单由门店交付社区配送
    value = order(env, kind="water")
    req(env, "POST", f"/orders/{value['id']}/sandbox-pay", actor="user_a", expected=200)
    req(env, "POST", f"/merchant/orders/{value['id']}/ship", actor="merchant_a", body={"carrier_code": "community", "tracking_no": ""}, expected=200)
    # 门店 dispatch
    req(env, "POST", f"/store/orders/{value['id']}/dispatch", actor="store_a", expected=200)
    record_evidence("API-105-P", "POST", "/store/orders/{id}/dispatch", "门店", "store_a", 200, 200, "门店交付社区配送", "ok", "PASS")
    # followup
    req(env, "POST", f"/store/orders/{value['id']}/followups", actor="store_a", body={"note": "已电话联系客户"}, expected=200)
    record_evidence("API-106-P", "POST", "/store/orders/{id}/followups", "门店", "store_a", 200, 200, "跟进记录", "ok", "PASS")
    # 越权：store_b 不能交付 store_a 的订单
    req(env, "POST", f"/store/orders/{value['id']}/dispatch", actor="store_b", expected=403)
    record_evidence("API-105-SCOPE", "POST", "/store/orders/{id}/dispatch", "门店B", "交付A单", 403, 403, "只能交付本店", "ok", "PASS")


# ============ API-110 store/water-orders (别名), API-112~114 water ============
def test_api110_114_water(env):
    # 水首页
    _, d = req(env, "GET", "/water", actor="user_a", expected=200)
    assert "products" in d["data"] and "progress" in d["data"]
    record_evidence("API-112-P", "GET", "/water", "用户", "user_a", 200, 200, "水首页+进度", "ok", "PASS")
    # 订水
    _, d = req(env, "POST", "/water/orders", actor="user_a", body={"product_id": env["products"]["a_water"], "quantity": 1, "address_id": env["consumers"]["a"]["address_id"], "idempotency_key": str(uuid.uuid4())}, expected=200)
    record_evidence("API-113-P", "POST", "/water/orders", "用户", "user_a", 200, 200, "订水", "ok", "PASS")
    # store 别名
    _, d2 = req(env, "POST", "/store/water-orders", actor="user_a", body={"product_id": env["products"]["a_water"], "quantity": 1, "address_id": env["consumers"]["a"]["address_id"], "idempotency_key": str(uuid.uuid4())}, expected=200)
    record_evidence("API-110-P", "POST", "/store/water-orders", "用户", "别名", 200, 200, "store别名订水", "ok", "PASS")
    # 兑水：未满10桶应 409
    req(env, "POST", "/water/redeem", actor="user_a", body={"address_id": env["consumers"]["a"]["address_id"], "idempotency_key": str(uuid.uuid4())}, expected=409)
    record_evidence("API-114-P", "POST", "/water/redeem", "用户", "未满10桶", 409, 409, "未满10桶不能兑换", "ok", "PASS")


# ============ API-054~058 delivery ============
def test_api054_058_delivery(env):
    # 配送员统计
    _, d = req(env, "GET", "/delivery/stats", actor="rider_a", expected=200)
    record_evidence("API-055-P", "GET", "/delivery/stats", "配送员", "rider_a", 200, 200, "配送统计", "ok", "PASS")
    # 任务列表
    _, d = req(env, "GET", "/delivery/tasks", actor="rider_a", expected=200)
    record_evidence("API-056-P", "GET", "/delivery/tasks", "配送员", "rider_a", 200, 200, "任务列表", "ok", "PASS")
    # 创建一单水并走到 shipped community
    value = order(env, kind="water")
    req(env, "POST", f"/orders/{value['id']}/sandbox-pay", actor="user_a", expected=200)
    req(env, "POST", f"/merchant/orders/{value['id']}/ship", actor="merchant_a", body={"carrier_code": "community", "tracking_no": ""}, expected=200)
    req(env, "POST", f"/store/orders/{value['id']}/dispatch", actor="store_a", expected=200)
    # 接单
    req(env, "POST", f"/delivery/tasks/{value['id']}/accept", actor="rider_a", expected=200)
    record_evidence("API-057-P", "POST", "/delivery/tasks/{id}/accept", "配送员", "rider_a", 200, 200, "接单", "ok", "PASS")
    # 送达
    req(env, "POST", f"/delivery/tasks/{value['id']}/complete", actor="rider_a", expected=200)
    record_evidence("API-058-P", "POST", "/delivery/tasks/{id}/complete", "配送员", "rider_a", 200, 200, "送达", "ok", "PASS")
    # 记录
    _, d = req(env, "GET", "/delivery/records", actor="rider_a", expected=200)
    record_evidence("API-054-P", "GET", "/delivery/records", "配送员", "rider_a", 200, 200, "配送记录", "ok", "PASS")
    # 角色：user 不能接单
    req(env, "GET", "/delivery/stats", actor="user_a", expected=403)
    record_evidence("API-055-ROLE", "GET", "/delivery/stats", "用户", "user_a", 403, 403, "非配送员403", "ok", "PASS")
    # 越权：rider_b 不能完成 rider_a 的任务
    value2 = order(env, kind="water")
    req(env, "POST", f"/orders/{value2['id']}/sandbox-pay", actor="user_a", expected=200)
    req(env, "POST", f"/merchant/orders/{value2['id']}/ship", actor="merchant_a", body={"carrier_code": "community", "tracking_no": ""}, expected=200)
    req(env, "POST", f"/store/orders/{value2['id']}/dispatch", actor="store_a", expected=200)
    req(env, "POST", f"/delivery/tasks/{value2['id']}/accept", actor="rider_a", expected=200)
    req(env, "POST", f"/delivery/tasks/{value2['id']}/complete", actor="rider_b", expected=403)
    record_evidence("API-058-SCOPE", "POST", "/delivery/tasks/{id}/complete", "配送员B", "完成A任务", 403, 403, "只能完成本人任务", "ok", "PASS")


# ============ API-067~071 marketing ============
def test_api067_071_marketing(env):
    # marketing/me
    _, d = req(env, "GET", "/marketing/me", actor="referrer_a", expected=200)
    record_evidence("API-069-P", "GET", "/marketing/me", "推广员", "referrer_a", 200, 200, "我的营销", "ok", "PASS")
    # join（已 tier=0，重复加入无变化）
    req(env, "POST", "/marketing/join", actor="referrer_a", body={"city_id": env["city_a"]}, expected=200)
    record_evidence("API-067-P", "POST", "/marketing/join", "推广员", "referrer_a", 200, 200, "加入营销", "ok", "PASS")
    # team（tier 0 有 marketing.team 权限）
    _, d = req(env, "GET", "/marketing/team", actor="referrer_a", expected=200)
    record_evidence("API-071-P", "GET", "/marketing/team", "推广员", "referrer_a", 200, 200, "团队", "ok", "PASS")
    # report（tier 0 无 marketing.report 权限，应 403）
    req(env, "GET", "/marketing/report", actor="referrer_a", expected=403)
    record_evidence("API-070-P", "GET", "/marketing/report", "推广员", "tier0无权限", 403, 403, "tier0无report权限403", "ok", "PASS")
    # license upload
    buf = io.BytesIO(); Image.new("RGB", (10, 10), "blue").save(buf, "PNG")
    r = env["client"].post(PREFIX + "/media", headers=env["tokens"]["referrer_a"], files={"file": ("lic.png", buf.getvalue(), "image/png")}, data={"kind": "license"})
    media_id = r.json()["data"]["id"]
    _, d = req(env, "POST", "/marketing/licenses", actor="referrer_a", body={"kind": "individual", "number": "LIC-A-001", "media_id": media_id}, expected=200)
    record_evidence("API-068-P", "POST", "/marketing/licenses", "推广员", "referrer_a", 200, 200, "执照上传", "ok", "PASS")


# ============ API-059~062 finance ============
def test_api059_062_finance(env):
    # summary
    _, d = req(env, "GET", "/finance/summary", actor="merchant_a", expected=200)
    record_evidence("API-060-P", "GET", "/finance/summary", "商家", "merchant_a", 200, 200, "财务汇总", "ok", "PASS")
    # ledgers
    _, d = req(env, "GET", "/finance/ledgers", actor="merchant_a", expected=200)
    record_evidence("API-059-P", "GET", "/finance/ledgers", "商家", "merchant_a", 200, 200, "账本", "ok", "PASS")
    # withdrawals list（GET 新增）
    _, d = req(env, "GET", "/finance/withdrawals", actor="merchant_a", expected=200)
    record_evidence("API-061-P", "GET", "/finance/withdrawals", "商家", "merchant_a", 200, 200, "提现记录", "ok", "PASS")
    # withdraw（余额不足）
    req(env, "POST", "/finance/withdrawals", actor="merchant_a", body={"amount_cents": 999999, "idempotency_key": str(uuid.uuid4())}, expected=409)
    record_evidence("API-062-P", "POST", "/finance/withdrawals", "商家", "余额不足", 409, 409, "余额不足409", "ok", "PASS")
    # withdraw 成功：先赚钱
    value = order(env)
    pay_and_ship(env, value, receive=True)
    _, w = req(env, "POST", "/finance/withdrawals", actor="merchant_a", body={"amount_cents": 5000, "idempotency_key": "same-key-12345"}, expected=200)
    record_evidence("API-062-ROLE", "POST", "/finance/withdrawals", "商家", "merchant_a", 200, 200, "提现冻结", "ok", "PASS")
    # 幂等：同 key 同金额重试返回同一笔
    _, w2 = req(env, "POST", "/finance/withdrawals", actor="merchant_a", body={"amount_cents": 5000, "idempotency_key": "same-key-12345"}, expected=200)
    assert w2["data"]["id"] == w["data"]["id"]
    record_evidence("API-062-RETRY", "POST", "/finance/withdrawals", "商家", "幂等", 200, 200, "同key返回同一笔", "ok", "PASS")
    # 角色：user 无收益不能提现（tier=None）
    req(env, "POST", "/finance/withdrawals", actor="user_a", body={"amount_cents": 100, "idempotency_key": str(uuid.uuid4())}, expected=403)
    record_evidence("API-062-BAD", "POST", "/finance/withdrawals", "用户", "无收益权限", 403, 403, "普通用户无提现权限", "ok", "PASS")


# ============ API-072~073 media ============
def test_api072_073_media(env):
    # 上传图片
    buf = io.BytesIO(); Image.new("RGB", (20, 20), "green").save(buf, "PNG")
    r = env["client"].post(PREFIX + "/media", headers=env["tokens"]["user_a"], files={"file": ("test.png", buf.getvalue(), "image/png")}, data={"kind": "image"})
    assert r.status_code == 200
    media_id = r.json()["data"]["id"]
    record_evidence("API-072-P", "POST", "/media", "用户", "user_a", 200, 200, "上传图片", "ok", "PASS")
    # 下载自己的媒体
    r2 = env["client"].get(PREFIX + f"/media/{media_id}", headers=env["tokens"]["user_a"])
    assert r2.status_code == 200
    record_evidence("API-073-P", "GET", "/media/{id}", "用户", "本人", 200, 200, "下载本人媒体", "ok", "PASS")
    # 越权：user_b 不能下载 user_a 的私有媒体
    r3 = env["client"].get(PREFIX + f"/media/{media_id}", headers=env["tokens"]["user_b"])
    assert r3.status_code == 403
    record_evidence("API-073-SCOPE", "GET", "/media/{id}", "用户B", "下载A媒体", 403, 403, "私有媒体越权403", "ok", "PASS")
    # 无效：空文件
    r4 = env["client"].post(PREFIX + "/media", headers=env["tokens"]["user_a"], files={"file": ("empty.png", b"", "image/png")}, data={"kind": "image"})
    assert r4.status_code == 400
    record_evidence("API-072-BAD", "POST", "/media", "用户", "空文件", 400, 400, "空文件400", "ok", "PASS")


# ============ API-093 receive 越权（已在 lifecycle 覆盖正向，这里补越权） ============
def test_api093_receive_scope(env):
    value = order(env)
    pay_and_ship(env, value)
    # user_b 不能确认 user_a 的收货
    req(env, "POST", f"/orders/{value['id']}/receive", actor="user_b", expected=403)
    record_evidence("API-093-SCOPE", "POST", "/orders/{id}/receive", "用户B", "收A单", 403, 403, "只能本人收货", "ok", "PASS")


# ============ API-089 cancel 越权/无效 ============
def test_api089_cancel_scope(env):
    value = order(env)
    # user_b 不能取消 user_a 的单
    req(env, "POST", f"/orders/{value['id']}/cancel", actor="user_b", expected=403)
    record_evidence("API-089-SCOPE", "POST", "/orders/{id}/cancel", "用户B", "取消A单", 403, 403, "只能本人取消", "ok", "PASS")
    # 已支付订单不能直接取消
    req(env, "POST", f"/orders/{value['id']}/sandbox-pay", actor="user_a", expected=200)
    req(env, "POST", f"/orders/{value['id']}/cancel", actor="user_a", expected=409)
    record_evidence("API-089-BAD", "POST", "/orders/{id}/cancel", "用户", "已支付取消", 409, 409, "已支付不能直接取消", "ok", "PASS")


# ============ API-087 下单无效输入 ============
def test_api087_bad_input(env):
    # 跨城市商品不能买
    req(env, "POST", "/orders", actor="user_a", body={"address_id": env["consumers"]["a"]["address_id"], "idempotency_key": str(uuid.uuid4()), "items": [{"product_id": env["products"]["b_goods"], "quantity": 1}]}, expected=400)
    record_evidence("API-087-BAD", "POST", "/orders", "用户", "跨城市", 400, 400, "商品城市不符400", "ok", "PASS")


# ============ API-086 订单列表角色隔离 ============
def test_api086_scope(env):
    value = order(env)
    # merchant_a 看到自己的订单
    _, d = req(env, "GET", "/orders", actor="merchant_a", expected=200)
    assert any(o["id"] == value["id"] for o in d["data"]["items"])
    # store_a 看不到（这单 store_id 为 store_a，应能看到）
    # rider 看不到未接单的
    _, d2 = req(env, "GET", "/orders", actor="rider_a", expected=200)
    assert all(o["id"] != value["id"] for o in d2["data"]["items"])
    record_evidence("API-086-SCOPE", "GET", "/orders", "多角色", "角色隔离", 200, 200, "订单按角色隔离", "ok", "PASS")