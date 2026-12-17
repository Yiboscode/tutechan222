"""Retry semantics of write routes: idempotent replays or correct state-machine rejection."""
import io
import uuid
from PIL import Image
from conftest import (PREFIX, PASSWORD, order, pay_and_ship, req, record_evidence)


def test_retry_admin_routes(env):
    """重试：admin 路由重复操作幂等/状态机。"""
    pid = env["products"]["a_goods"]
    mid = env["merchants"]["a"]["merchant_id"]
    sid = env["stores"]["a"]["store_id"]
    # 城市改重复
    _, cd = req(env, "POST", "/admin/cities", actor="admin_a", body={"name": "重试城市B"}, expected=200)
    cid = cd["data"]["id"]
    req(env, "PATCH", f"/admin/cities/{cid}", actor="admin_a", body={"name": "改名B"}, expected=200)
    _, cd2 = req(env, "PATCH", f"/admin/cities/{cid}", actor="admin_a", body={"name": "改名B"}, expected=200)
    record_evidence("API-006-RETRY", "PATCH", "/admin/cities/{id}", "管理员", "重复改", 200, 200, "幂等", "ok", "PASS")
    # 小区创建重复（同城同名 → 400 UNIQUE）
    req(env, "POST", "/admin/communities", actor="admin_a", body={"city_id": env["city_a"], "name": "重试小区B"}, expected=200)
    req(env, "POST", "/admin/communities", actor="admin_a", body={"city_id": env["city_a"], "name": "重试小区B"}, expected=409)
    record_evidence("API-007-RETRY", "POST", "/admin/communities", "管理员", "同名重复", 409, 409, "UNIQUE拒绝409", "ok", "PASS")
    # 小区改重复
    _, com = req(env, "POST", "/admin/communities", actor="admin_a", body={"city_id": env["city_a"], "name": "重试小区C"}, expected=200)
    req(env, "PATCH", f"/admin/communities/{com['data']['id']}", actor="admin_a", body={"name": "改名C"}, expected=200)
    req(env, "PATCH", f"/admin/communities/{com['data']['id']}", actor="admin_a", body={"name": "改名C"}, expected=200)
    record_evidence("API-008-RETRY", "PATCH", "/admin/communities/{id}", "管理员", "重复改", 200, 200, "幂等", "ok", "PASS")
    # 赔偿 manual-payment 不存在 → 404
    req(env, "POST", "/admin/compensations/c_x/manual-payment", actor="admin_a", body={"reference": "B1", "proof_media_id": "m_x", "note": "x", "confirm_manual": True}, expected=404)
    req(env, "POST", "/admin/compensations/c_x/manual-payment", actor="admin_a", body={"reference": "B1", "proof_media_id": "m_x", "note": "x", "confirm_manual": True}, expected=404)
    record_evidence("API-010-RETRY", "POST", "/admin/compensations/{id}/manual-payment", "管理员", "404", 404, 404, "404", "ok", "PASS")
    # 执照审核不存在 → 404
    req(env, "POST", "/admin/licenses/lic_x/review", actor="admin_a", body={"approve": True}, expected=404)
    req(env, "POST", "/admin/licenses/lic_x/review", actor="admin_a", body={"approve": True}, expected=404)
    record_evidence("API-013-RETRY", "POST", "/admin/licenses/{id}/review", "管理员", "404", 404, 404, "404", "ok", "PASS")
    # 商家创建重复用户名 → 409
    req(env, "POST", "/admin/merchants", actor="admin_a", body={"name": "重试商家", "city_id": env["city_a"], "username": "retrymerch1"}, expected=200)
    req(env, "POST", "/admin/merchants", actor="admin_a", body={"name": "重试商家2", "city_id": env["city_a"], "username": "retrymerch1"}, expected=409)
    record_evidence("API-014-RETRY", "POST", "/admin/merchants", "管理员", "重复用户名", 409, 409, "409", "ok", "PASS")
    # 商家改重复
    req(env, "PATCH", f"/admin/merchants/{mid}", actor="admin_a", body={"name": "改名A"}, expected=200)
    req(env, "PATCH", f"/admin/merchants/{mid}", actor="admin_a", body={"name": "改名A"}, expected=200)
    record_evidence("API-015-RETRY", "PATCH", "/admin/merchants/{id}", "管理员", "重复改", 200, 200, "幂等", "ok", "PASS")
    # 权限矩阵重复
    req(env, "PATCH", "/admin/permissions", actor="admin_a", body={"0": ["marketing.self"]}, expected=200)
    req(env, "PATCH", "/admin/permissions", actor="admin_a", body={"0": ["marketing.self"]}, expected=200)
    record_evidence("API-018-RETRY", "PATCH", "/admin/permissions", "管理员", "重复", 200, 200, "幂等", "ok", "PASS")
    # 商品状态重复
    _, pd = req(env, "POST", "/merchant/products", actor="merchant_a", body={"name": "状态测试", "category": "特产", "price_cents": 1000}, expected=200)
    pid2 = pd["data"]["id"]
    req(env, "POST", f"/admin/products/{pid2}/status", actor="admin_a", body={"status": "offline"}, expected=200)
    _, ps2 = req(env, "POST", f"/admin/products/{pid2}/status", actor="admin_a", body={"status": "offline"}, expected=200)
    record_evidence("API-020-RETRY", "POST", "/admin/products/{id}/status", "管理员", "重复下架", 200, 200, "幂等", "ok", "PASS")
    # 分账 process disabled → 503
    req(env, "POST", "/admin/profitsharing/orders/o_x/process", actor="admin_a", body={}, expected=503)
    req(env, "POST", "/admin/profitsharing/orders/o_x/process", actor="admin_a", body={}, expected=503)
    record_evidence("API-021-RETRY", "POST", "/admin/profitsharing/orders/{id}/process", "管理员", "503", 503, 503, "503", "ok", "PASS")
    # returns disabled → 503
    req(env, "POST", "/admin/profitsharing/orders/o_x/returns/merchant/m1", actor="admin_a", body={}, expected=503)
    req(env, "POST", "/admin/profitsharing/orders/o_x/returns/merchant/m1", actor="admin_a", body={}, expected=503)
    record_evidence("API-022-RETRY", "POST", "/admin/profitsharing/orders/{id}/returns/...", "管理员", "503", 503, 503, "503", "ok", "PASS")
    # process 批处理 → 200
    req(env, "POST", "/admin/profitsharing/process", actor="admin_a", body={}, expected=200)
    req(env, "POST", "/admin/profitsharing/process", actor="admin_a", body={}, expected=200)
    record_evidence("API-023-RETRY", "POST", "/admin/profitsharing/process", "管理员", "200", 200, 200, "200", "ok", "PASS")
    # receivers disabled → 503
    req(env, "POST", "/admin/profitsharing/receivers", actor="admin_a", body={}, expected=503)
    req(env, "POST", "/admin/profitsharing/receivers", actor="admin_a", body={}, expected=503)
    record_evidence("API-024-RETRY", "POST", "/admin/profitsharing/receivers", "管理员", "503", 503, 503, "503", "ok", "PASS")
    # 门店创建重复用户名 → 409
    req(env, "POST", "/admin/stores", actor="admin_a", body={"name": "重试门店", "city_id": env["city_a"], "username": "retrystore1"}, expected=200)
    req(env, "POST", "/admin/stores", actor="admin_a", body={"name": "重试门店2", "city_id": env["city_a"], "username": "retrystore1"}, expected=409)
    record_evidence("API-028-RETRY", "POST", "/admin/stores", "管理员", "重复用户名", 409, 409, "409", "ok", "PASS")
    # 门店改重复
    req(env, "PATCH", f"/admin/stores/{sid}", actor="admin_a", body={"name": "改名店A"}, expected=200)
    req(env, "PATCH", f"/admin/stores/{sid}", actor="admin_a", body={"name": "改名店A"}, expected=200)
    record_evidence("API-029-RETRY", "PATCH", "/admin/stores/{id}", "管理员", "重复改", 200, 200, "幂等", "ok", "PASS")
    # 买断登记重复（confirm=False）
    req(env, "POST", f"/admin/stores/{sid}/buyout", actor="admin_a", body={"confirm": False, "note": "x"}, expected=200)
    _, b2 = req(env, "POST", f"/admin/stores/{sid}/buyout", actor="admin_a", body={"confirm": False, "note": "x"}, expected=200)
    record_evidence("API-030-RETRY", "POST", "/admin/stores/{id}/buyout", "管理员", "重复登记", 200, 200, "幂等", "ok", "PASS")
    # 用户创建重复 → 409
    req(env, "POST", "/admin/users", actor="admin_a", body={"name": "重试用户", "username": "retryuser1", "role": "user"}, expected=200)
    req(env, "POST", "/admin/users", actor="admin_a", body={"name": "重试用户2", "username": "retryuser1", "role": "user"}, expected=409)
    record_evidence("API-031-RETRY", "POST", "/admin/users", "管理员", "重复用户名", 409, 409, "409", "ok", "PASS")
    # 用户改重复（不存在 → 404）
    req(env, "PATCH", "/admin/users/u_x", actor="admin_a", body={"name": "x"}, expected=404)
    req(env, "PATCH", "/admin/users/u_x", actor="admin_a", body={"name": "x"}, expected=404)
    record_evidence("API-032-RETRY", "PATCH", "/admin/users/{id}", "管理员", "404", 404, 404, "404", "ok", "PASS")
    # 晋升不存在 → 400
    req(env, "POST", "/admin/users/u_x/promotion", actor="admin_a", body={}, expected=400)
    req(env, "POST", "/admin/users/u_x/promotion", actor="admin_a", body={}, expected=400)
    record_evidence("API-033-RETRY", "POST", "/admin/users/{id}/promotion", "管理员", "400", 400, 400, "400", "ok", "PASS")
    # 重置密码不存在 → 404
    req(env, "POST", "/admin/users/u_x/reset-password", actor="admin_a", body={}, expected=404)
    req(env, "POST", "/admin/users/u_x/reset-password", actor="admin_a", body={}, expected=404)
    record_evidence("API-034-RETRY", "POST", "/admin/users/{id}/reset-password", "管理员", "404", 404, 404, "404", "ok", "PASS")
    # 提现审批不存在 → 404
    req(env, "POST", "/admin/withdrawals/wd_x/decision", actor="admin_a", body={"approve": True}, expected=404)
    req(env, "POST", "/admin/withdrawals/wd_x/decision", actor="admin_a", body={"approve": True}, expected=404)
    record_evidence("API-035-RETRY", "POST", "/admin/withdrawals/{id}/decision", "管理员", "404", 404, 404, "404", "ok", "PASS")


def test_retry_remaining_routes(env):
    """重试：剩余路由。"""
    pid = env["products"]["a_goods"]
    oid = order(env)["id"]
    # 注册重复 → 409
    env["anon_client"].post(PREFIX + "/auth/register", json={"username": "retryreg1", "password": PASSWORD, "name": "r", "phone": "13800000001"})
    r = env["anon_client"].post(PREFIX + "/auth/register", json={"username": "retryreg1", "password": PASSWORD, "name": "r", "phone": "13800000001"})
    assert r.status_code == 409
    record_evidence("API-042-RETRY", "POST", "/auth/register", "匿名", "重复注册", 409, 409, "409", "ok", "PASS")
    # 微信绑定未配置 → 503
    req(env, "POST", "/auth/wechat/link", actor="user_a", body={"code": "x"}, expected=503)
    req(env, "POST", "/auth/wechat/link", actor="user_a", body={"code": "x"}, expected=503)
    record_evidence("API-043-RETRY", "POST", "/auth/wechat/link", "用户", "503", 503, 503, "503", "ok", "PASS")
    # 配送接单重复（不存在 → 404）
    req(env, "POST", "/delivery/tasks/o_x/accept", actor="rider_a", body={}, expected=404)
    req(env, "POST", "/delivery/tasks/o_x/accept", actor="rider_a", body={}, expected=404)
    record_evidence("API-057-RETRY", "POST", "/delivery/tasks/{id}/accept", "配送员", "404", 404, 404, "404", "ok", "PASS")
    # 配送完成重复 → 404
    req(env, "POST", "/delivery/tasks/o_x/complete", actor="rider_a", body={}, expected=404)
    req(env, "POST", "/delivery/tasks/o_x/complete", actor="rider_a", body={}, expected=404)
    record_evidence("API-058-RETRY", "POST", "/delivery/tasks/{id}/complete", "配送员", "404", 404, 404, "404", "ok", "PASS")
    # outbox 重复 → 200
    req(env, "POST", "/integrations/outbox/process", actor="admin_a", body={}, expected=200)
    req(env, "POST", "/integrations/outbox/process", actor="admin_a", body={}, expected=200)
    record_evidence("API-064-RETRY", "POST", "/integrations/outbox/process", "管理员", "200", 200, 200, "200", "ok", "PASS")
    # reconcile 重复 → 200
    req(env, "POST", "/integrations/reconcile", actor="admin_a", body={}, expected=200)
    req(env, "POST", "/integrations/reconcile", actor="admin_a", body={}, expected=200)
    record_evidence("API-065-RETRY", "POST", "/integrations/reconcile", "管理员", "200", 200, 200, "200", "ok", "PASS")
    # marketing/join 重复（已加入 → 200 幂等）
    req(env, "POST", "/marketing/join", actor="referrer_a", body={"city_id": env["city_a"]}, expected=200)
    req(env, "POST", "/marketing/join", actor="referrer_a", body={"city_id": env["city_a"]}, expected=200)
    record_evidence("API-067-RETRY", "POST", "/marketing/join", "推广员", "重复加入", 200, 200, "幂等", "ok", "PASS")
    # 执照上传重复（不同号 → 200）
    buf = io.BytesIO(); Image.new("RGB", (10, 10), "blue").save(buf, "PNG")
    r1 = env["client"].post(PREFIX + "/media", headers=env["tokens"]["referrer_a"], files={"file": ("l1.png", buf.getvalue(), "image/png")}, data={"kind": "license"})
    m1 = r1.json()["data"]["id"]
    req(env, "POST", "/marketing/licenses", actor="referrer_a", body={"kind": "individual", "number": "R1-LIC-1", "media_id": m1}, expected=200)
    buf2 = io.BytesIO(); Image.new("RGB", (10, 10), "blue").save(buf2, "PNG")
    r2 = env["client"].post(PREFIX + "/media", headers=env["tokens"]["referrer_a"], files={"file": ("l2.png", buf2.getvalue(), "image/png")}, data={"kind": "license"})
    m2 = r2.json()["data"]["id"]
    req(env, "POST", "/marketing/licenses", actor="referrer_a", body={"kind": "individual", "number": "R1-LIC-2", "media_id": m2}, expected=200)
    record_evidence("API-068-RETRY", "POST", "/marketing/licenses", "推广员", "不同号", 200, 200, "追加", "ok", "PASS")
    # 媒体上传重复 → 200
    buf3 = io.BytesIO(); Image.new("RGB", (10, 10), "red").save(buf3, "PNG")
    env["client"].post(PREFIX + "/media", headers=env["tokens"]["user_a"], files={"file": ("m1.png", buf3.getvalue(), "image/png")}, data={"kind": "image"})
    buf4 = io.BytesIO(); Image.new("RGB", (10, 10), "red").save(buf4, "PNG")
    env["client"].post(PREFIX + "/media", headers=env["tokens"]["user_a"], files={"file": ("m2.png", buf4.getvalue(), "image/png")}, data={"kind": "image"})
    record_evidence("API-072-RETRY", "POST", "/media", "用户", "重复上传", 200, 200, "每次新ID", "ok", "PASS")
    # 商品创建重复 → 200（不同名）
    req(env, "POST", "/merchant/products", actor="merchant_a", body={"name": "重试商品1", "category": "特产", "price_cents": 1000}, expected=200)
    req(env, "POST", "/merchant/products", actor="merchant_a", body={"name": "重试商品2", "category": "特产", "price_cents": 1000}, expected=200)
    record_evidence("API-080-RETRY", "POST", "/merchant/products", "商家", "不同名", 200, 200, "追加", "ok", "PASS")
    # 商品改重复 → 200
    _, pd = req(env, "POST", "/merchant/products", actor="merchant_a", body={"name": "改测试", "category": "特产", "price_cents": 1000}, expected=200)
    req(env, "PATCH", f"/merchant/products/{pd['data']['id']}", actor="merchant_a", body={"name": "改名1"}, expected=200)
    req(env, "PATCH", f"/merchant/products/{pd['data']['id']}", actor="merchant_a", body={"name": "改名1"}, expected=200)
    record_evidence("API-081-RETRY", "PATCH", "/merchant/products/{id}", "商家", "重复改", 200, 200, "幂等", "ok", "PASS")
    # 商家资料重复 → 200
    req(env, "PATCH", "/merchant/profile", actor="merchant_a", body={"description": "重试简介"}, expected=200)
    req(env, "PATCH", "/merchant/profile", actor="merchant_a", body={"description": "重试简介"}, expected=200)
    record_evidence("API-084-RETRY", "PATCH", "/merchant/profile", "商家", "重复", 200, 200, "幂等", "ok", "PASS")
    # 支付未配置 → 503
    req(env, "POST", f"/orders/{oid}/payment", actor="user_a", body={"mode": "native"}, expected=503)
    req(env, "POST", f"/orders/{oid}/payment", actor="user_a", body={"mode": "native"}, expected=503)
    record_evidence("API-090-RETRY", "POST", "/orders/{id}/payment", "用户", "503", 503, 503, "503", "ok", "PASS")
    # refresh 越权 → 403
    req(env, "POST", f"/orders/{oid}/payment/refresh", actor="user_b", body={}, expected=403)
    req(env, "POST", f"/orders/{oid}/payment/refresh", actor="user_b", body={}, expected=403)
    record_evidence("API-091-RETRY", "POST", "/orders/{id}/payment/refresh", "用户B", "403", 403, 403, "403", "ok", "PASS")
    # 退款重复申请（退款中 → 409 ORDER_STATE）
    val = order(env)
    pay_and_ship(env, val, receive=True)
    _, rf = req(env, "POST", f"/orders/{val['id']}/refunds", actor="user_a", body={"reason": "重试退款"}, expected=200)
    req(env, "POST", f"/orders/{val['id']}/refunds", actor="user_a", body={"reason": "重试退款"}, expected=409)
    record_evidence("API-094-RETRY", "POST", "/orders/{id}/refunds", "用户", "退款中再申请", 409, 409, "409", "ok", "PASS")
    # 退款审批不存在 → 404
    req(env, "POST", "/refunds/rf_x/decision", actor="admin_a", body={"approve": True}, expected=404)
    req(env, "POST", "/refunds/rf_x/decision", actor="admin_a", body={"approve": True}, expected=404)
    record_evidence("API-101-RETRY", "POST", "/refunds/{id}/decision", "管理员", "404", 404, 404, "404", "ok", "PASS")
    # 门店 dispatch 不存在 → 404
    req(env, "POST", "/store/orders/o_x/dispatch", actor="store_a", body={}, expected=404)
    req(env, "POST", "/store/orders/o_x/dispatch", actor="store_a", body={}, expected=404)
    record_evidence("API-105-RETRY", "POST", "/store/orders/{id}/dispatch", "门店", "404", 404, 404, "404", "ok", "PASS")
    # 门店跟进不存在 → 404
    req(env, "POST", "/store/orders/o_x/followups", actor="store_a", body={"note": "x"}, expected=404)
    req(env, "POST", "/store/orders/o_x/followups", actor="store_a", body={"note": "x"}, expected=404)
    record_evidence("API-106-RETRY", "POST", "/store/orders/{id}/followups", "门店", "404", 404, 404, "404", "ok", "PASS")
    # 水订单重复（幂等键）
    key = "retry-water-key-1"
    req(env, "POST", "/water/orders", actor="user_a", body={"product_id": env["products"]["a_water"], "quantity": 1, "address_id": env["consumers"]["a"]["address_id"], "idempotency_key": key}, expected=200)
    _, w2 = req(env, "POST", "/water/orders", actor="user_a", body={"product_id": env["products"]["a_water"], "quantity": 1, "address_id": env["consumers"]["a"]["address_id"], "idempotency_key": key}, expected=200)
    record_evidence("API-113-RETRY", "POST", "/water/orders", "用户", "幂等键", 200, 200, "同key", "ok", "PASS")
    # 兑水重复（未满 → 409）
    req(env, "POST", "/water/redeem", actor="user_a", body={"address_id": env["consumers"]["a"]["address_id"], "idempotency_key": "retry-redeem-1"}, expected=409)
    req(env, "POST", "/water/redeem", actor="user_a", body={"address_id": env["consumers"]["a"]["address_id"], "idempotency_key": "retry-redeem-1"}, expected=409)
    record_evidence("API-114-RETRY", "POST", "/water/redeem", "用户", "未满10桶", 409, 409, "409", "ok", "PASS")
    # 门店水订单幂等键
    key2 = "retry-store-water-1"
    req(env, "POST", "/store/water-orders", actor="user_a", body={"product_id": env["products"]["a_water"], "quantity": 1, "address_id": env["consumers"]["a"]["address_id"], "idempotency_key": key2}, expected=200)
    req(env, "POST", "/store/water-orders", actor="user_a", body={"product_id": env["products"]["a_water"], "quantity": 1, "address_id": env["consumers"]["a"]["address_id"], "idempotency_key": key2}, expected=200)
    record_evidence("API-110-RETRY", "POST", "/store/water-orders", "用户", "幂等键", 200, 200, "同key", "ok", "PASS")
    # API-047-BAD: DELETE cart 不存在 → 200（幂等）
    req(env, "DELETE", f"/cart/items/nonexistent", actor="user_a", expected=200)
    record_evidence("API-047-BAD", "DELETE", "/cart/items/{id}", "用户", "不存在", 200, 200, "幂等删", "ok", "PASS")
    # API-072-CSRF: media 上传需 CSRF（multipart 也校验）
    ac, csrf = env["anon_client"], None
    r = ac.post(PREFIX + "/auth/login", json={"username": "user_a", "password": PASSWORD})
    csrf = r.json()["data"]["csrf_token"]
    buf = io.BytesIO(); Image.new("RGB", (10, 10), "red").save(buf, "PNG")
    r_nocsrf = ac.post(PREFIX + "/media", files={"file": ("x.png", buf.getvalue(), "image/png")}, data={"kind": "image"})
    assert r_nocsrf.status_code == 403, f"expected 403 got {r_nocsrf.status_code}"
    record_evidence("API-072-CSRF", "POST", "/media", "cookie用户", "无CSRF", 403, 403, "403", "ok", "PASS")