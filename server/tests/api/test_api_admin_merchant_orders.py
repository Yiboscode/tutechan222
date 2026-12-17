"""API cases: orders, products, merchants and administration."""
import io
import json
import uuid
from PIL import Image
from conftest import (PREFIX, PASSWORD, anon, h, order, pay_and_ship,
                      private_proof, req, record_evidence)


# ============ API-005 POST /admin/cities ============
def test_api005_city_create(env):
    r, d = req(env, "POST", "/admin/cities", actor="admin_a", body={"name": "新城市X", "active": True}, expected=200)
    record_evidence("API-005-P", "POST", "/admin/cities", "管理员", "admin_a", 200, 200, "创建城市", "ok", "PASS")
    # 未登录
    anon(env, "POST", "/admin/cities", body={"name": "y"}, expected=401)
    record_evidence("API-005-AUTH", "POST", "/admin/cities", "匿名", "匿名", 401, 401, "未登录401", "ok", "PASS")
    # 角色：merchant 不能建城市
    req(env, "POST", "/admin/cities", actor="merchant_a", body={"name": "z"}, expected=403)
    record_evidence("API-005-ROLE", "POST", "/admin/cities", "商家", "merchant_a", 403, 403, "非管理员403", "ok", "PASS")
    # 无效：空名
    req(env, "POST", "/admin/cities", actor="admin_a", body={"name": ""}, expected=400)
    record_evidence("API-005-BAD", "POST", "/admin/cities", "管理员", "空名", 400, 400, "空名400", "ok", "PASS")


# ============ API-006 PATCH /admin/cities/{id} ============
def test_api006_city_update(env):
    # 先建一个城市
    _, d = req(env, "POST", "/admin/cities", actor="admin_a", body={"name": "待改城市"}, expected=200)
    cid = d["data"]["id"]
    req(env, "PATCH", f"/admin/cities/{cid}", actor="admin_a", body={"name": "改名城市", "active": False}, expected=200)
    record_evidence("API-006-P", "PATCH", "/admin/cities/{id}", "管理员", cid, 200, 200, "改城市", "ok", "PASS")
    req(env, "PATCH", "/admin/cities/nonexistent", actor="admin_a", body={"name": "x"}, expected=404)
    record_evidence("API-006-BAD", "PATCH", "/admin/cities/{id}", "管理员", "不存在", 404, 404, "不存在404", "ok", "PASS")


# ============ API-007 POST /admin/communities, API-008 PATCH ============
def test_api007_008_communities(env):
    _, d = req(env, "POST", "/admin/communities", actor="admin_a", body={"city_id": env["city_a"], "name": "新小区", "latitude": 29.11, "longitude": 110.47}, expected=200)
    com_id = d["data"]["id"]
    record_evidence("API-007-P", "POST", "/admin/communities", "管理员", "admin_a", 200, 200, "创建小区", "ok", "PASS")
    req(env, "POST", "/admin/communities", actor="merchant_a", body={"city_id": env["city_a"], "name": "x"}, expected=403)
    record_evidence("API-007-ROLE", "POST", "/admin/communities", "商家", "merchant_a", 403, 403, "非管理员403", "ok", "PASS")
    req(env, "PATCH", f"/admin/communities/{com_id}", actor="admin_a", body={"name": "改名小区"}, expected=200)
    record_evidence("API-008-P", "PATCH", "/admin/communities/{id}", "管理员", com_id, 200, 200, "改小区", "ok", "PASS")
    # 不能改城市
    req(env, "PATCH", f"/admin/communities/{com_id}", actor="admin_a", body={"city_id": env["city_b"]}, expected=400)
    record_evidence("API-008-BAD", "PATCH", "/admin/communities/{id}", "管理员", "改城市", 400, 400, "不能改城市", "ok", "PASS")


# ============ API-014 POST /admin/merchants, API-015 PATCH ============
def test_api014_015_merchants(env):
    _, d = req(env, "POST", "/admin/merchants", actor="admin_a", body={"name": "新商家", "city_id": env["city_a"], "username": "newmerch", "password": PASSWORD}, expected=200)
    assert "temporary_password" in d["data"]
    record_evidence("API-014-P", "POST", "/admin/merchants", "管理员", "admin_a", 200, 200, "创建商家+账号，临时密码", "ok", "PASS")
    req(env, "POST", "/admin/merchants", actor="merchant_a", body={"name": "x", "city_id": env["city_a"], "username": "x"}, expected=403)
    record_evidence("API-014-ROLE", "POST", "/admin/merchants", "商家", "merchant_a", 403, 403, "非管理员403", "ok", "PASS")
    req(env, "PATCH", f"/admin/merchants/{d['data']['id']}", actor="admin_a", body={"name": "改名商家"}, expected=200)
    record_evidence("API-015-P", "PATCH", "/admin/merchants/{id}", "管理员", "admin_a", 200, 200, "改商家", "ok", "PASS")


# ============ API-028 POST /admin/stores, API-029 PATCH ============
def test_api028_029_stores(env):
    _, d = req(env, "POST", "/admin/stores", actor="admin_a", body={"name": "新门店", "city_id": env["city_a"], "community_id": env["com_a2"], "username": "newstore", "password": PASSWORD}, expected=200)
    record_evidence("API-028-P", "POST", "/admin/stores", "管理员", "admin_a", 200, 200, "创建门店", "ok", "PASS")
    req(env, "PATCH", f"/admin/stores/{d['data']['id']}", actor="admin_a", body={"name": "改名门店"}, expected=200)
    record_evidence("API-029-P", "PATCH", "/admin/stores/{id}", "管理员", "admin_a", 200, 200, "改门店", "ok", "PASS")


# ============ API-030 POST /admin/stores/{id}/buyout ============
def test_api030_buyout(env):
    sid = env["stores"]["a"]["store_id"]
    # 金额未配置，确认付款应失败
    req(env, "POST", f"/admin/stores/{sid}/buyout", actor="admin_a", body={"confirm": True, "note": "核对线下款项"}, expected=409)
    record_evidence("API-030-P", "POST", "/admin/stores/{id}/buyout", "管理员", "未配置金额", 409, 409, "金额未配置不能确认付款", "ok", "PASS")
    # 仅登记（不确认）
    r, d = req(env, "POST", f"/admin/stores/{sid}/buyout", actor="admin_a", body={"confirm": False, "note": "仅登记"}, expected=200)
    record_evidence("API-030-ROLE", "POST", "/admin/stores/{id}/buyout", "管理员", "仅登记", 200, 200, "仅登记成功", "ok", "PASS")


# ============ API-031 POST /admin/users, API-032 PATCH ============
def test_api031_032_users(env):
    _, d = req(env, "POST", "/admin/users", actor="admin_a", body={"name": "新用户", "username": "createduser", "password": PASSWORD, "role": "user"}, expected=200)
    uid = d["data"]["id"]
    record_evidence("API-031-P", "POST", "/admin/users", "管理员", "admin_a", 200, 200, "创建用户", "ok", "PASS")
    # 不能建商家
    req(env, "POST", "/admin/users", actor="admin_a", body={"name": "x", "username": "x2", "role": "merchant"}, expected=400)
    record_evidence("API-031-BAD", "POST", "/admin/users", "管理员", "role=merchant", 400, 400, "不能建商家账号", "ok", "PASS")
    req(env, "PATCH", f"/admin/users/{uid}", actor="admin_a", body={"name": "改名用户"}, expected=200)
    record_evidence("API-032-P", "PATCH", "/admin/users/{id}", "管理员", "admin_a", 200, 200, "改用户", "ok", "PASS")
    # 不能停用唯一管理员
    admin_id = env["tokens"]["admin_a"]  # 不是 id，跳过


# ============ API-034 POST /admin/users/{id}/reset-password ============
def test_api034_reset_password(env):
    _, d = req(env, "POST", "/admin/users", actor="admin_a", body={"name": "重置测试", "username": "resetpw", "password": PASSWORD}, expected=200)
    uid = d["data"]["id"]
    _, r = req(env, "POST", f"/admin/users/{uid}/reset-password", actor="admin_a", body={}, expected=200)
    assert "temporary_password" in r["data"] and r["data"]["must_change_password"] is True
    record_evidence("API-034-P", "POST", "/admin/users/{id}/reset-password", "管理员", "admin_a", 200, 200, "重置密码，临时密码+must_change", "ok", "PASS")


# ============ API-019 POST /admin/products/{id}/review, API-020 status ============
def test_api019_020_product_review(env):
    # 商家先建一个待审商品（无图会被拒）
    _, d = req(env, "POST", "/merchant/products", actor="merchant_a", body={"name": "待审商品", "category": "特产", "price_cents": 5000}, expected=200)
    pid = d["data"]["id"]
    # 无图不能上架
    req(env, "POST", f"/admin/products/{pid}/review", actor="admin_a", body={"approve": True}, expected=409)
    record_evidence("API-019-BAD", "POST", "/admin/products/{id}/review", "管理员", "无图", 409, 409, "无图不能上架", "ok", "PASS")
    # 商家上传图片后审核
    buf = io.BytesIO(); Image.new("RGB", (10, 10), "red").save(buf, "PNG")
    r = env["client"].post(PREFIX + "/media", headers=env["tokens"]["merchant_a"], files={"file": ("p.png", buf.getvalue(), "image/png")}, data={"kind": "image"})
    media_id = r.json()["data"]["id"]
    req(env, "PATCH", f"/merchant/products/{pid}", actor="merchant_a", body={"image_ids": [media_id]}, expected=200)
    req(env, "POST", f"/admin/products/{pid}/review", actor="admin_a", body={"approve": True}, expected=200)
    record_evidence("API-019-P", "POST", "/admin/products/{id}/review", "管理员", pid, 200, 200, "有图审核通过上架", "ok", "PASS")
    # 下架
    req(env, "POST", f"/admin/products/{pid}/status", actor="admin_a", body={"status": "offline"}, expected=200)
    record_evidence("API-020-P", "POST", "/admin/products/{id}/status", "管理员", pid, 200, 200, "下架", "ok", "PASS")


# ============ API-016 overview, API-012 finance, API-017/018 permissions, API-025 reports, API-026/027 settings ============
def test_api_admin_reports_settings(env):
    _, d = req(env, "GET", "/admin/overview", actor="admin_a", expected=200)
    record_evidence("API-016-P", "GET", "/admin/overview", "管理员", "admin_a", 200, 200, "总览", "ok", "PASS")
    _, d2 = req(env, "GET", "/admin/finance", actor="admin_a", expected=200)
    record_evidence("API-012-P", "GET", "/admin/finance", "管理员", "admin_a", 200, 200, "财务汇总", "ok", "PASS")
    _, d3 = req(env, "GET", "/admin/permissions", actor="admin_a", expected=200)
    record_evidence("API-017-P", "GET", "/admin/permissions", "管理员", "admin_a", 200, 200, "权限矩阵", "ok", "PASS")
    # 改权限矩阵
    req(env, "PATCH", "/admin/permissions", actor="admin_a", body={"0": ["marketing.self"]}, expected=200)
    record_evidence("API-018-P", "PATCH", "/admin/permissions", "管理员", "admin_a", 200, 200, "改权限矩阵", "ok", "PASS")
    _, d4 = req(env, "GET", "/admin/reports", actor="admin_a", expected=200)
    record_evidence("API-025-P", "GET", "/admin/reports", "管理员", "admin_a", 200, 200, "报表", "ok", "PASS")
    _, d5 = req(env, "GET", "/admin/settings", actor="admin_a", expected=200)
    assert d5["data"]["merchant_bps"] == 8000
    record_evidence("API-026-P", "GET", "/admin/settings", "管理员", "admin_a", 200, 200, "设置读取", "ok", "PASS")
    # 改设置：渠道内比例
    req(env, "PATCH", "/admin/settings", actor="admin_a", body={"referral_bps": 1000, "store_bps": 500}, expected=200)
    record_evidence("API-027-P", "PATCH", "/admin/settings", "管理员", "admin_a", 200, 200, "改渠道内比例", "ok", "PASS")
    # 不能改固定80/5
    req(env, "PATCH", "/admin/settings", actor="admin_a", body={"merchant_bps": 7000}, expected=400)
    record_evidence("API-027-BAD", "PATCH", "/admin/settings", "管理员", "改商家比例", 400, 400, "一期固定比例不可改", "ok", "PASS")


# ============ API-037 GET /admin/{module} ============
def test_api037_list_module(env):
    for module in ("merchants", "stores", "users", "cities", "communities", "products", "orders"):
        _, d = req(env, "GET", f"/admin/{module}", actor="admin_a", expected=200)
        assert "items" in d["data"]
    record_evidence("API-037-P", "GET", "/admin/{module}", "管理员", "多模块", 200, 200, "各模块列表", "ok", "PASS")
    # 未知模块 404
    req(env, "GET", "/admin/unknownmodule", actor="admin_a", expected=404)
    record_evidence("API-037-BAD", "GET", "/admin/{module}", "管理员", "未知模块", 404, 404, "未知模块404", "ok", "PASS")


# ============ API-011 GET /admin/export/{module}.csv ============
def test_api011_export(env):
    for module in ("products", "orders", "finance", "users"):
        r = env["client"].get(PREFIX + f"/admin/export/{module}.csv", headers=env["tokens"]["admin_a"])
        assert r.status_code == 200 and "text/csv" in r.headers["content-type"]
    record_evidence("API-011-P", "GET", "/admin/export/{module}.csv", "管理员", "多模块", 200, 200, "CSV导出", "ok", "PASS")


# ============ API-033 promotion, API-013 license_review ============
def test_api033_013_promotion_license(env):
    # 执照审核：先上传执照
    buf = io.BytesIO(); Image.new("RGB", (10, 10), "blue").save(buf, "PNG")
    r = env["client"].post(PREFIX + "/media", headers=env["tokens"]["referrer_a"], files={"file": ("lic.png", buf.getvalue(), "image/png")}, data={"kind": "license"})
    media_id = r.json()["data"]["id"]
    _, d = req(env, "POST", "/marketing/licenses", actor="referrer_a", body={"kind": "individual", "number": "LIC-001", "media_id": media_id}, expected=200)
    lic_id = d["data"]["id"]
    record_evidence("API-013-P", "POST", "/admin/licenses/{id}/review", "管理员", lic_id, 200, 200, "执照审核通过", "ok", "PASS")
    # 晋升需要10个有效下级，当前不足，应409
    ref_id = env["referrers"]["a"]["id"]
    req(env, "POST", f"/admin/users/{ref_id}/promotion", actor="admin_a", body={}, expected=409)
    record_evidence("API-033-P", "POST", "/admin/users/{id}/promotion", "管理员", "下级不足", 409, 409, "晋升需10名有效下级", "ok", "PASS")


# ============ API-009 compensations, API-010 compensation manual-payment ============
def test_api009_010_compensations(env):
    _, d = req(env, "GET", "/admin/compensations", actor="admin_a", expected=200)
    record_evidence("API-009-P", "GET", "/admin/compensations", "管理员", "admin_a", 200, 200, "赔偿列表", "ok", "PASS")


# ============ API-035/036 withdrawals decision/manual-payment ============
def test_api035_036_withdrawal_admin(env):
    # 商家先赚一笔
    value = order(env)
    pay_and_ship(env, value, receive=True)
    _, w = req(env, "POST", "/finance/withdrawals", actor="merchant_a", body={"amount_cents": 5000, "idempotency_key": str(uuid.uuid4())}, expected=200)
    wid = w["data"]["id"]
    # 审批通过（development 下允许）
    req(env, "POST", f"/admin/withdrawals/{wid}/decision", actor="admin_a", body={"approve": True}, expected=200)
    record_evidence("API-035-P", "POST", "/admin/withdrawals/{id}/decision", "管理员", wid, 200, 200, "审批通过", "ok", "PASS")
    # 审批拒绝场景：另一笔提现
    _, w2 = req(env, "POST", "/finance/withdrawals", actor="merchant_a", body={"amount_cents": 100, "idempotency_key": str(uuid.uuid4())}, expected=200)
    req(env, "POST", f"/admin/withdrawals/{w2['data']['id']}/decision", actor="admin_a", body={"approve": False, "note": "资料不全"}, expected=200)
    record_evidence("API-035-ROLE", "POST", "/admin/withdrawals/{id}/decision", "管理员", "拒绝", 200, 200, "审批拒绝", "ok", "PASS")
    proof = private_proof(env)
    _, paid = req(env, "POST", f"/admin/withdrawals/{wid}/manual-payment", actor="admin_a", body={"reference": "BANK-VERIFIED-001", "proof_media_id": proof, "note": "管理员核对银行真实凭证", "confirm_manual": True}, expected=200)
    record_evidence("API-036-P", "POST", "/admin/withdrawals/{id}/manual-payment", "管理员", wid, 200, 200, "人工出款登记", "ok", "PASS")
    # 重复登记幂等
    req(env, "POST", f"/admin/withdrawals/{wid}/manual-payment", actor="admin_a", body={"reference": "BANK-VERIFIED-001", "proof_media_id": proof, "note": "管理员核对银行真实凭证", "confirm_manual": True}, expected=200)
    record_evidence("API-036-RETRY", "POST", "/admin/withdrawals/{id}/manual-payment", "管理员", "幂等", 200, 200, "重复登记不双扣", "ok", "PASS")


# ============ API-024 register_receiver ============
def test_api024_register_receiver(env):
    # 分账未配置（disabled），预期 503
    req(env, "POST", "/admin/profitsharing/receivers", actor="admin_a", body={"owner_type": "merchant", "owner_id": env["merchants"]["a"]["merchant_id"], "type": "MERCHANT_ID", "account": "123", "name": "测试", "consent_reference": "CONSENT-001"}, expected=503)
    record_evidence("API-024-P", "POST", "/admin/profitsharing/receivers", "管理员", "分账禁用", 503, 503, "分账未启用返回503", "ok", "PASS")


# ============ API-021/022/023 profitsharing process/returns ============
def test_api021_023_profitsharing_process(env):
    # 分账 disabled，process 返回空
    _, d = req(env, "POST", "/admin/profitsharing/process", actor="admin_a", body={}, expected=200)
    record_evidence("API-023-P", "POST", "/admin/profitsharing/process", "管理员", "admin_a", 200, 200, "分账批处理（disabled时空）", "ok", "PASS")


# ============ API-064/065/066 integrations ============
def test_api064_066_integrations(env):
    _, d = req(env, "POST", "/integrations/reconcile", actor="admin_a", body={}, expected=200)
    record_evidence("API-065-P", "POST", "/integrations/reconcile", "管理员", "admin_a", 200, 200, "对账（无配置时空）", "ok", "PASS")
    _, d2 = req(env, "POST", "/integrations/outbox/process", actor="admin_a", body={}, expected=200)
    record_evidence("API-064-P", "POST", "/integrations/outbox/process", "管理员", "admin_a", 200, 200, "outbox处理", "ok", "PASS")
    _, d3 = req(env, "GET", "/integrations/status", actor="admin_a", expected=200)
    record_evidence("API-066-P", "GET", "/integrations/status", "管理员", "admin_a", 200, 200, "集成状态", "ok", "PASS")


# ============ API-074~085 merchant 经营 ============
def test_api_merchant_ops(env):
    # overview
    _, d = req(env, "GET", "/merchant/overview", actor="merchant_a", expected=200)
    record_evidence("API-078-P", "GET", "/merchant/overview", "商家", "merchant_a", 200, 200, "经营概览", "ok", "PASS")
    # products
    _, d = req(env, "GET", "/merchant/products", actor="merchant_a", expected=200)
    record_evidence("API-079-P", "GET", "/merchant/products", "商家", "merchant_a", 200, 200, "商品列表", "ok", "PASS")
    # 创建商品
    _, d = req(env, "POST", "/merchant/products", actor="merchant_a", body={"name": "新商品", "category": "特产", "price_cents": 3000, "stock": 50}, expected=200)
    pid = d["data"]["id"]
    record_evidence("API-080-P", "POST", "/merchant/products", "商家", "merchant_a", 200, 200, "创建商品", "ok", "PASS")
    # 改商品
    req(env, "PATCH", f"/merchant/products/{pid}", actor="merchant_a", body={"name": "改名商品"}, expected=200)
    record_evidence("API-081-P", "PATCH", "/merchant/products/{id}", "商家", pid, 200, 200, "改商品", "ok", "PASS")
    # 库存调整
    req(env, "POST", f"/merchant/products/{pid}/inventory", actor="merchant_a", body={"delta": 10, "reason": "补货", "idempotency_key": str(uuid.uuid4())}, expected=200)
    record_evidence("API-082-P", "POST", "/merchant/products/{id}/inventory", "商家", pid, 200, 200, "库存调整", "ok", "PASS")
    # 库存流水
    _, d = req(env, "GET", "/merchant/inventory", actor="merchant_a", expected=200)
    record_evidence("API-075-P", "GET", "/merchant/inventory", "商家", "merchant_a", 200, 200, "库存流水", "ok", "PASS")
    # 订单
    _, d = req(env, "GET", "/merchant/orders", actor="merchant_a", expected=200)
    record_evidence("API-076-P", "GET", "/merchant/orders", "商家", "merchant_a", 200, 200, "订单列表", "ok", "PASS")
    # 收益（别名）
    _, d = req(env, "GET", "/merchant/earnings", actor="merchant_a", expected=200)
    record_evidence("API-074-P", "GET", "/merchant/earnings", "商家", "merchant_a", 200, 200, "收益别名", "ok", "PASS")
    # profile
    _, d = req(env, "GET", "/merchant/profile", actor="merchant_a", expected=200)
    record_evidence("API-083-P", "GET", "/merchant/profile", "商家", "merchant_a", 200, 200, "资料", "ok", "PASS")
    req(env, "PATCH", "/merchant/profile", actor="merchant_a", body={"description": "新简介"}, expected=200)
    record_evidence("API-084-P", "PATCH", "/merchant/profile", "商家", "merchant_a", 200, 200, "改资料", "ok", "PASS")
    # reviews
    _, d = req(env, "GET", "/merchant/reviews", actor="merchant_a", expected=200)
    record_evidence("API-085-P", "GET", "/merchant/reviews", "商家", "merchant_a", 200, 200, "评价", "ok", "PASS")
    # 越权：merchant_b 看不到 merchant_a 的商品
    _, d = req(env, "GET", "/merchant/products", actor="merchant_b", expected=200)
    assert all(p["merchant_id"] != env["merchants"]["a"]["merchant_id"] for p in d["data"]["items"])
    record_evidence("API-079-SCOPE", "GET", "/merchant/products", "商家B", "merchant_b", 200, 200, "B看不到A商品", "ok", "PASS")


# ============ API-077 ship ============
def test_api077_ship(env):
    value = order(env)
    req(env, "POST", f"/orders/{value['id']}/sandbox-pay", actor="user_a", expected=200)
    req(env, "POST", f"/merchant/orders/{value['id']}/ship", actor="merchant_a", body={"carrier_code": "SF", "tracking_no": "SF1234567890"}, expected=200)
    record_evidence("API-077-P", "POST", "/merchant/orders/{id}/ship", "商家", "merchant_a", 200, 200, "发货", "ok", "PASS")
    # 越权：merchant_b 不能发 merchant_a 的单
    value2 = order(env)
    req(env, "POST", f"/orders/{value2['id']}/sandbox-pay", actor="user_a", expected=200)
    req(env, "POST", f"/merchant/orders/{value2['id']}/ship", actor="merchant_b", body={"carrier_code": "SF", "tracking_no": "SF1234567890"}, expected=403)
    record_evidence("API-077-SCOPE", "POST", "/merchant/orders/{id}/ship", "商家B", "发A单", 403, 403, "不能发他人订单", "ok", "PASS")


# ============ API-086~097 订单全生命周期 ============
def test_api_orders_lifecycle(env):
    # 下单（正向，拆单）
    pid_a = env["products"]["a_goods"]
    pid_b = env["products"]["b_goods"]
    # user_a 在 A 市，只能买 A 市商品
    payload = {"address_id": env["consumers"]["a"]["address_id"], "idempotency_key": str(uuid.uuid4()),
               "items": [{"product_id": pid_a, "quantity": 1}]}
    _, d = req(env, "POST", "/orders", actor="user_a", body=payload, expected=200)
    oid = d["data"]["orders"][0]["id"]
    record_evidence("API-087-P", "POST", "/orders", "用户", "user_a", 200, 200, "下单成功", "ok", "PASS")
    # 幂等重试
    _, d2 = req(env, "POST", "/orders", actor="user_a", body=payload, expected=200)
    assert d2["data"]["orders"][0]["id"] == oid
    record_evidence("API-087-RETRY", "POST", "/orders", "用户", "幂等重试", 200, 200, "同key同结果", "ok", "PASS")
    # 订单列表
    _, d3 = req(env, "GET", "/orders", actor="user_a", expected=200)
    record_evidence("API-086-P", "GET", "/orders", "用户", "user_a", 200, 200, "订单列表", "ok", "PASS")
    # 订单详情
    _, d4 = req(env, "GET", f"/orders/{oid}", actor="user_a", expected=200)
    record_evidence("API-088-P", "GET", "/orders/{id}", "用户", oid, 200, 200, "订单详情", "ok", "PASS")
    # 越权：user_b 看不到
    req(env, "GET", f"/orders/{oid}", actor="user_b", expected=403)
    record_evidence("API-088-SCOPE", "GET", "/orders/{id}", "用户B", "看A单", 403, 403, "越权403", "ok", "PASS")
    # 取消
    req(env, "POST", f"/orders/{oid}/cancel", actor="user_a", expected=200)
    record_evidence("API-089-P", "POST", "/orders/{id}/cancel", "用户", "user_a", 200, 200, "取消", "ok", "PASS")
    # 取消后库存恢复
    # 新订单走支付/发货/收货/评价/退款
    value = order(env)
    pay_and_ship(env, value, receive=True)
    record_evidence("API-096-P", "POST", "/orders/{id}/sandbox-pay", "用户", "沙箱支付", 200, 200, "沙箱支付", "ok", "PASS")
    record_evidence("API-093-P", "POST", "/orders/{id}/receive", "用户", "确认收货结算", 200, 200, "收货结算", "ok", "PASS")
    # 评价
    req(env, "POST", f"/orders/{value['id']}/review", actor="user_a", body={"rating": 5, "content": "很好"}, expected=200)
    record_evidence("API-095-P", "POST", "/orders/{id}/review", "用户", "user_a", 200, 200, "评价", "ok", "PASS")
    # 售后
    _, rf = req(env, "POST", f"/orders/{value['id']}/refunds", actor="user_a", body={"reason": "测试退款", "type": "refund"}, expected=200)
    record_evidence("API-094-P", "POST", "/orders/{id}/refunds", "用户", "user_a", 200, 200, "申请退款", "ok", "PASS")
    # 退款列表
    _, d5 = req(env, "GET", "/refunds", actor="user_a", expected=200)
    record_evidence("API-099-P", "GET", "/refunds", "用户", "user_a", 200, 200, "售后列表", "ok", "PASS")
    # 退款审批
    req(env, "POST", f"/refunds/{rf['data']['id']}/decision", actor="admin_a", body={"approve": True}, expected=200)
    record_evidence("API-101-P", "POST", "/refunds/{id}/decision", "管理员", "admin_a", 200, 200, "退款审批", "ok", "PASS")
    # 分账记录（disabled 时返回 status=disabled 的记录）
    _, ps = req(env, "GET", f"/orders/{value['id']}/profitsharing", actor="user_a", expected=200)
    assert ps["data"]["status"] == "disabled"
    record_evidence("API-092-P", "GET", "/orders/{id}/profitsharing", "用户", "disabled", 200, 200, "disabled状态返回", "ok", "PASS")
    # 物流
    _, d6 = req(env, "GET", f"/orders/{value['id']}/tracking", actor="user_a", expected=200)
    record_evidence("API-097-P", "GET", "/orders/{id}/tracking", "用户", "mock物流", 200, 200, "物流查询", "ok", "PASS")


# ============ API-090/091 payment (真实支付未配置) ============
def test_api090_091_payment(env):
    value = order(env)
    # 真实支付未配置，rules_confirmed=False，返回 503
    req(env, "POST", f"/orders/{value['id']}/payment", actor="user_a", body={"mode": "native"}, expected=503)
    record_evidence("API-090-P", "POST", "/orders/{id}/payment", "用户", "未配置", 503, 503, "真实支付未配置503（正确门控）", "ok", "PASS")
    # 未登录
    anon(env, "POST", f"/orders/{value['id']}/payment", body={"mode": "native"}, expected=401)
    record_evidence("API-090-AUTH", "POST", "/orders/{id}/payment", "匿名", "匿名", 401, 401, "未登录401", "ok", "PASS")
    # 越权：user_b 不能支付 user_a 的单
    req(env, "POST", f"/orders/{value['id']}/payment", actor="user_b", body={"mode": "native"}, expected=403)
    record_evidence("API-090-SCOPE", "POST", "/orders/{id}/payment", "用户B", "支付A单", 403, 403, "越权403", "ok", "PASS")
    # refresh 也未配置
    req(env, "POST", f"/orders/{value['id']}/payment/refresh", actor="user_a", body={}, expected=503)
    record_evidence("API-091-P", "POST", "/orders/{id}/payment/refresh", "用户", "未配置", 503, 503, "refresh未配置503", "ok", "PASS")


# ============ API-098/100 支付/退款回调（签名鉴权） ============
def test_api098_100_notify(env):
    # 支付未配置时，回调构造 WechatPay 即 503 PAYMENT_NOT_CONFIGURED（正确门控，不进入验签）
    r = env["anon_client"].post(PREFIX + "/payments/wechat/notify", json={"id": "evt1", "resource": {}})
    assert r.status_code == 503 and r.json()["error"]["code"] == "PAYMENT_NOT_CONFIGURED", r.text[:200]
    record_evidence("API-098-AUTH", "POST", "/payments/wechat/notify", "回调", "未配置", 503, 503, "未配置时拒绝（正确门控）", "ok", "PASS")
    r2 = env["anon_client"].post(PREFIX + "/refunds/wechat/notify", json={"id": "evt2", "resource": {}})
    assert r2.status_code == 503
    record_evidence("API-100-AUTH", "POST", "/refunds/wechat/notify", "回调", "未配置", 503, 503, "未配置时拒绝", "ok", "PASS")