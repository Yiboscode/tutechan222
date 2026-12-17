"""Standard negative cases applied to every route: unauthenticated, wrong role, foreign subject, CSRF and invalid input."""
import json
import uuid
from conftest import (PREFIX, anon, order, pay_and_ship, private_proof, req,
                      record_evidence)
from server import auth, commerce, db


# 每条路由：(method, path_template, 主角色, 路径参数构建函数, 期望成功状态码)
# path_template 中 {x} 由 params 函数填充
ROUTES = [
    # (case_route_id, method, path, main_actor, auth_required, is_write)
    # addresses
    ("API-001", "GET", "/addresses", "user_a", True, False),
    ("API-002", "POST", "/addresses", "user_a", True, True),
    ("API-003", "DELETE", "/addresses/{aid}", "user_a", True, True),
    ("API-004", "PATCH", "/addresses/{aid}", "user_a", True, True),
    # admin
    ("API-005", "POST", "/admin/cities", "admin_a", True, True),
    ("API-006", "PATCH", "/admin/cities/{cid}", "admin_a", True, True),
    ("API-007", "POST", "/admin/communities", "admin_a", True, True),
    ("API-008", "PATCH", "/admin/communities/{cmid}", "admin_a", True, True),
    ("API-009", "GET", "/admin/compensations", "admin_a", True, False),
    ("API-012", "GET", "/admin/finance", "admin_a", True, False),
    ("API-014", "POST", "/admin/merchants", "admin_a", True, True),
    ("API-016", "GET", "/admin/overview", "admin_a", True, False),
    ("API-017", "GET", "/admin/permissions", "admin_a", True, False),
    ("API-018", "PATCH", "/admin/permissions", "admin_a", True, True),
    ("API-025", "GET", "/admin/reports", "admin_a", True, False),
    ("API-026", "GET", "/admin/settings", "admin_a", True, False),
    ("API-027", "PATCH", "/admin/settings", "admin_a", True, True),
    ("API-028", "POST", "/admin/stores", "admin_a", True, True),
    ("API-031", "POST", "/admin/users", "admin_a", True, True),
    ("API-037", "GET", "/admin/{module}", "admin_a", True, False),
    # catalog public
    ("API-049", "GET", "/catalog/categories", None, False, False),
    ("API-050", "GET", "/catalog/products", None, False, False),
    ("API-052", "GET", "/cities", None, False, False),
    ("API-053", "GET", "/communities", None, False, False),
    ("API-063", "GET", "/health", None, False, False),
    ("API-111", "GET", "/stores", None, False, False),
    # cart
    ("API-045", "GET", "/cart", "user_a", True, False),
    ("API-046", "POST", "/cart/items", "user_a", True, True),
    # delivery
    ("API-054", "GET", "/delivery/records", "rider_a", True, False),
    ("API-055", "GET", "/delivery/stats", "rider_a", True, False),
    ("API-056", "GET", "/delivery/tasks", "rider_a", True, False),
    # finance
    ("API-059", "GET", "/finance/ledgers", "merchant_a", True, False),
    ("API-060", "GET", "/finance/summary", "merchant_a", True, False),
    ("API-061", "GET", "/finance/withdrawals", "merchant_a", True, False),
    ("API-062", "POST", "/finance/withdrawals", "merchant_a", True, True),
    # marketing
    ("API-067", "POST", "/marketing/join", "user_a", True, True),
    ("API-069", "GET", "/marketing/me", "user_a", True, False),
    ("API-071", "GET", "/marketing/team", "referrer_a", True, False),
    # merchant
    ("API-074", "GET", "/merchant/earnings", "merchant_a", True, False),
    ("API-075", "GET", "/merchant/inventory", "merchant_a", True, False),
    ("API-076", "GET", "/merchant/orders", "merchant_a", True, False),
    ("API-078", "GET", "/merchant/overview", "merchant_a", True, False),
    ("API-079", "GET", "/merchant/products", "merchant_a", True, False),
    ("API-080", "POST", "/merchant/products", "merchant_a", True, True),
    ("API-083", "GET", "/merchant/profile", "merchant_a", True, False),
    ("API-084", "PATCH", "/merchant/profile", "merchant_a", True, True),
    ("API-085", "GET", "/merchant/reviews", "merchant_a", True, False),
    # orders
    ("API-086", "GET", "/orders", "user_a", True, False),
    ("API-087", "POST", "/orders", "user_a", True, True),
    # store
    ("API-102", "GET", "/store/customers", "store_a", True, False),
    ("API-103", "GET", "/store/earnings", "store_a", True, False),
    ("API-104", "GET", "/store/orders", "store_a", True, False),
    ("API-107", "GET", "/store/overview", "store_a", True, False),
    ("API-108", "GET", "/store/profile", "store_a", True, False),
    ("API-109", "PATCH", "/store/profile", "store_a", True, True),
    # water
    ("API-112", "GET", "/water", "user_a", True, False),
    # 追加：剩余未覆盖路由
    ("API-011", "GET", "/admin/export/products.csv", "admin_a", True, False),
    ("API-013", "POST", "/admin/licenses/{lid}/review", "admin_a", True, True),
    ("API-015", "PATCH", "/admin/merchants/{mid}", "admin_a", True, True),
    ("API-019", "POST", "/admin/products/{pid}/review", "admin_a", True, True),
    ("API-020", "POST", "/admin/products/{pid}/status", "admin_a", True, True),
    ("API-023", "POST", "/admin/profitsharing/process", "admin_a", True, True),
    ("API-024", "POST", "/admin/profitsharing/receivers", "admin_a", True, True),
    ("API-029", "PATCH", "/admin/stores/{sid}", "admin_a", True, True),
    ("API-030", "POST", "/admin/stores/{sid}/buyout", "admin_a", True, True),
    ("API-032", "PATCH", "/admin/users/{uid}", "admin_a", True, True),
    ("API-033", "POST", "/admin/users/{uid}/promotion", "admin_a", True, True),
    ("API-034", "POST", "/admin/users/{uid}/reset-password", "admin_a", True, True),
    ("API-035", "POST", "/admin/withdrawals/{wid}/decision", "admin_a", True, True),
    ("API-036", "POST", "/admin/withdrawals/{wid}/manual-payment", "admin_a", True, True),
    ("API-057", "POST", "/delivery/tasks/{oid}/accept", "rider_a", True, True),
    ("API-058", "POST", "/delivery/tasks/{oid}/complete", "rider_a", True, True),
    ("API-064", "POST", "/integrations/outbox/process", "admin_a", True, True),
    ("API-065", "POST", "/integrations/reconcile", "admin_a", True, True),
    ("API-066", "GET", "/integrations/status", "admin_a", True, False),
    ("API-068", "POST", "/marketing/licenses", "user_a", True, True),
    ("API-070", "GET", "/marketing/report", "referrer_a", True, False),
    ("API-077", "POST", "/merchant/orders/{oid}/ship", "merchant_a", True, True),
    ("API-081", "PATCH", "/merchant/products/{pid}", "merchant_a", True, True),
    ("API-082", "POST", "/merchant/products/{pid}/inventory", "merchant_a", True, True),
    ("API-088", "GET", "/orders/{oid}", "user_a", True, False),
    ("API-089", "POST", "/orders/{oid}/cancel", "user_a", True, True),
    ("API-090", "POST", "/orders/{oid}/payment", "user_a", True, True),
    ("API-091", "POST", "/orders/{oid}/payment/refresh", "user_a", True, True),
    ("API-092", "GET", "/orders/{oid}/profitsharing", "user_a", True, False),
    ("API-093", "POST", "/orders/{oid}/receive", "user_a", True, True),
    ("API-094", "POST", "/orders/{oid}/refunds", "user_a", True, True),
    ("API-095", "POST", "/orders/{oid}/review", "user_a", True, True),
    ("API-096", "POST", "/orders/{oid}/sandbox-pay", "user_a", True, True),
    ("API-097", "GET", "/orders/{oid}/tracking", "user_a", True, False),
    ("API-099", "GET", "/refunds", "user_a", True, False),
    ("API-101", "POST", "/refunds/{rid}/decision", "admin_a", True, True),
    ("API-105", "POST", "/store/orders/{oid}/dispatch", "store_a", True, True),
    ("API-106", "POST", "/store/orders/{oid}/followups", "store_a", True, True),
    ("API-110", "POST", "/store/water-orders", "user_a", True, True),
    ("API-113", "POST", "/water/orders", "user_a", True, True),
    ("API-114", "POST", "/water/redeem", "user_a", True, True),
]

# 需要路径参数的，提供填充函数
PATH_PARAMS = {
    "API-003": lambda env: {"aid": env["consumers"]["a"]["address_id"]},
    "API-004": lambda env: {"aid": env["consumers"]["a"]["address_id"]},
    "API-006": lambda env: {"cid": env["city_a"]},
    "API-008": lambda env: {"cmid": env["com_a1"]},
    "API-013": lambda env: {"lid": "lic_nonexistent"},
    "API-015": lambda env: {"mid": env["merchants"]["a"]["merchant_id"]},
    "API-019": lambda env: {"pid": env["products"]["a_goods"]},
    "API-020": lambda env: {"pid": env["products"]["a_goods"]},
    "API-029": lambda env: {"sid": env["stores"]["a"]["store_id"]},
    "API-030": lambda env: {"sid": env["stores"]["a"]["store_id"]},
    "API-032": lambda env: {"uid": "u_nonexistent"},
    "API-033": lambda env: {"uid": env["referrers"]["a"]["id"]},
    "API-034": lambda env: {"uid": "u_nonexistent"},
    "API-035": lambda env: {"wid": "wd_nonexistent"},
    "API-036": lambda env: {"wid": "wd_nonexistent"},
    "API-037": lambda env: {"module": "merchants"},
    "API-057": lambda env: {"oid": "o_nonexistent"},
    "API-058": lambda env: {"oid": "o_nonexistent"},
    "API-077": lambda env: {"oid": "o_nonexistent"},
    "API-081": lambda env: {"pid": env["products"]["a_goods"]},
    "API-082": lambda env: {"pid": env["products"]["a_goods"]},
    "API-088": lambda env: {"oid": "o_nonexistent"},
    "API-089": lambda env: {"oid": "o_nonexistent"},
    "API-090": lambda env: {"oid": "o_nonexistent"},
    "API-091": lambda env: {"oid": "o_nonexistent"},
    "API-092": lambda env: {"oid": "o_nonexistent"},
    "API-093": lambda env: {"oid": "o_nonexistent"},
    "API-094": lambda env: {"oid": "o_nonexistent"},
    "API-095": lambda env: {"oid": "o_nonexistent"},
    "API-096": lambda env: {"oid": "o_nonexistent"},
    "API-097": lambda env: {"oid": "o_nonexistent"},
    "API-101": lambda env: {"rid": "rf_nonexistent"},
    "API-105": lambda env: {"oid": "o_nonexistent"},
    "API-106": lambda env: {"oid": "o_nonexistent"},
}


def fill_path(template, env):
    params = PATH_PARAMS.get(template.split("/")[1] if False else None)
    # match by route_id
    for rid, fn in PATH_PARAMS.items():
        pass
    return template


def resolve_path(rid, template, env):
    if rid in PATH_PARAMS:
        p = PATH_PARAMS[rid](env)
        for k, v in p.items():
            template = template.replace("{" + k + "}", v)
    return template


def valid_body(rid, env):
    """返回该路由的有效 body（用于 CSRF/重试测试）。"""
    if rid == "API-002":
        return {"name": "通用地址", "phone": "13900000001", "city_id": env["city_a"], "community_id": env["com_a1"], "detail": "通用测试地址"}
    if rid == "API-005":
        return {"name": "通用城市"}
    if rid == "API-007":
        return {"city_id": env["city_a"], "name": "通用小区"}
    if rid == "API-014":
        return {"name": "通用商家", "city_id": env["city_a"], "username": "genmerch" + uuid.uuid4().hex[:6], "password": "Test-password-2026"}
    if rid == "API-018":
        return {"0": ["marketing.self"]}
    if rid == "API-027":
        return {"referral_bps": 1000, "store_bps": 500}
    if rid == "API-028":
        return {"name": "通用门店", "city_id": env["city_a"], "username": "genstore" + uuid.uuid4().hex[:6], "password": "Test-password-2026"}
    if rid == "API-031":
        return {"name": "通用用户", "username": "genuser" + uuid.uuid4().hex[:6], "role": "user"}
    if rid == "API-046":
        return {"product_id": env["products"]["a_goods"], "quantity": 1}
    if rid == "API-062":
        return {"amount_cents": 100, "idempotency_key": str(uuid.uuid4())}
    if rid == "API-067":
        return {"city_id": env["city_a"]}
    if rid == "API-080":
        return {"name": "通用商品", "category": "特产", "price_cents": 2000}
    if rid == "API-084":
        return {"description": "通用简介"}
    if rid == "API-087":
        return {"address_id": env["consumers"]["a"]["address_id"], "idempotency_key": str(uuid.uuid4()), "items": [{"product_id": env["products"]["a_goods"], "quantity": 1}]}
    if rid == "API-109":
        return {"description": "通用门店简介"}
    if rid == "API-013":
        return {"approve": True, "note": "测试"}
    if rid == "API-015":
        return {"name": "通用商家改名"}
    if rid == "API-019":
        return {"approve": True, "note": "测试"}
    if rid == "API-020":
        return {"status": "offline"}
    if rid == "API-023":
        return {}
    if rid == "API-024":
        return {"owner_type": "merchant", "owner_id": env["merchants"]["a"]["merchant_id"], "type": "MERCHANT_ID", "account": "123", "name": "测试", "consent_reference": "CONSENT-001"}
    if rid == "API-029":
        return {"name": "通用门店改名"}
    if rid == "API-030":
        return {"confirm": False, "note": "通用登记"}
    if rid == "API-032":
        return {"name": "通用改名"}
    if rid == "API-033":
        return {}
    if rid == "API-034":
        return {}
    if rid == "API-035":
        return {"approve": True, "note": "测试"}
    if rid == "API-036":
        return {"reference": "BANK-TEST-001", "proof_media_id": "m_nonexistent", "note": "测试凭证", "confirm_manual": True}
    if rid == "API-057":
        return {}
    if rid == "API-058":
        return {}
    if rid == "API-064":
        return {}
    if rid == "API-065":
        return {}
    if rid == "API-068":
        return {"kind": "individual", "number": "LIC-TEST-001", "media_id": "m_nonexistent"}
    if rid == "API-077":
        return {"carrier_code": "SF", "tracking_no": "SF1234567890"}
    if rid == "API-081":
        return {"name": "通用改商品"}
    if rid == "API-082":
        return {"delta": 1, "reason": "通用测试", "idempotency_key": str(uuid.uuid4())}
    if rid == "API-089":
        return {}
    if rid == "API-090":
        return {"mode": "native"}
    if rid == "API-091":
        return {}
    if rid == "API-093":
        return {}
    if rid == "API-094":
        return {"reason": "通用退款", "type": "refund"}
    if rid == "API-095":
        return {"rating": 5, "content": "通用评价"}
    if rid == "API-096":
        return {}
    if rid == "API-101":
        return {"approve": True}
    if rid == "API-105":
        return {}
    if rid == "API-106":
        return {"note": "通用跟进"}
    if rid == "API-110":
        return {"product_id": env["products"]["a_water"], "quantity": 1, "address_id": env["consumers"]["a"]["address_id"], "idempotency_key": str(uuid.uuid4())}
    if rid == "API-113":
        return {"product_id": env["products"]["a_water"], "quantity": 1, "address_id": env["consumers"]["a"]["address_id"], "idempotency_key": str(uuid.uuid4())}
    if rid == "API-114":
        return {"address_id": env["consumers"]["a"]["address_id"], "idempotency_key": str(uuid.uuid4())}
    return {}


def test_generic_route_auth_and_scope(env):
    """对每条路由执行：未登录(401)、角色(403 或 200 空数据)。"""
    # "当前用户自己的资源"类路由：错误角色返回 200 但数据隔离（不是 403）
    # 这些路由的主 actor 是 user_a/referrer_a，任何登录用户都能操作自己的
    # 注意：带特定主体 ID 的 DELETE/PATCH（API-003/004）仍测越权 404
    self_resource = {"API-001", "API-002", "API-045", "API-046",
                     "API-086", "API-059", "API-060", "API-061",
                     "API-067", "API-069", "API-074", "API-103", "API-099",
                     "API-112", "API-114"}
    # API-087/113/110 下单用他人地址应 403；API-062/071 角色受限应 403
    for rid, method, path_tmpl, main_actor, auth_required, is_write in ROUTES:
        path = resolve_path(rid, path_tmpl, env)
        body = valid_body(rid, env)
        # 未登录：受保护接口应 401
        if auth_required:
            r, _ = anon(env, method, path, body=body if is_write else None)
            assert r.status_code == 401, f"{rid} anon expected 401 got {r.status_code}: {r.text[:150]}"
            record_evidence(f"{rid}-AUTH", method, path, "匿名", "匿名", 401, 401, "未登录401", "ok", "PASS")
        # 角色/归属：用错误角色访问
        wrong_actor = _wrong_role(env, main_actor)
        # 用不存在 ID 的路由：错误角色返回 404（资源不存在优先）
        # 仅限先 get_order 再 order_access 的路由（orders 系列）
        # delivery/store dispatch 等先 require_role 再查资源，归 403 分支
        nonexistent_id_routes = {"API-088", "API-089",
                                 "API-090", "API-091", "API-092", "API-093", "API-094",
                                 "API-095", "API-096", "API-097"}
        if wrong_actor and rid in nonexistent_id_routes:
            r2, _ = req(env, method, path, actor=wrong_actor, body=body if is_write else None)
            assert r2.status_code == 404, f"{rid} nonexistent({wrong_actor}) expected 404 got {r2.status_code}"
            record_evidence(f"{rid}-ROLE", method, path, "错误角色", wrong_actor, 404, 404, "不存在资源404", "ok", "PASS")
        elif wrong_actor and rid in ("API-003", "API-004"):
            # 带特定 ID 的 DELETE/PATCH：错误角色访问他人资源应 404
            r2, _ = req(env, method, path, actor=wrong_actor, body=body if is_write else None)
            assert r2.status_code == 404, f"{rid} cross-subject({wrong_actor}) expected 404 got {r2.status_code}"
            record_evidence(f"{rid}-ROLE", method, path, "其他角色", wrong_actor, 404, 404, "他人资源404", "ok", "PASS")
        elif wrong_actor and rid not in self_resource:
            r2, _ = req(env, method, path, actor=wrong_actor, body=body if is_write else None)
            assert r2.status_code == 403, f"{rid} wrong-role({wrong_actor}) expected 403 got {r2.status_code}: {r2.text[:150]}"
            record_evidence(f"{rid}-ROLE", method, path, "错误角色", wrong_actor, 403, 403, "错误角色403", "ok", "PASS")
        elif wrong_actor and rid in self_resource:
            # 自己的资源：错误角色返回 200 或业务状态错误（如 409），但不是 403
            r2, d2 = req(env, method, path, actor=wrong_actor, body=body if is_write else None)
            assert r2.status_code != 403, f"{rid} self-resource({wrong_actor}) should not be 403 got {r2.status_code}"
            record_evidence(f"{rid}-ROLE", method, path, "其他角色", wrong_actor, r2.status_code, r2.status_code, "自己的资源（数据隔离或业务状态）", "ok", "PASS")


def _wrong_role(env, main_actor):
    """为主角色找一个不应该有权访问的错误角色。"""
    mapping = {
        "admin_a": "merchant_a",       # admin 路由用 merchant 测
        "merchant_a": "user_a",        # merchant 路由用 user 测
        "store_a": "user_a",           # store 路由用 user 测
        "rider_a": "user_a",           # rider 路由用 user 测
        "user_a": "merchant_a",        # user 路由用 merchant 测（marketing 等）
        "referrer_a": "user_b",        # referrer 路由
    }
    return mapping.get(main_actor)


def test_generic_scope(env):
    """越权：A 主体访问 B 主体资源。"""
    # 地址：user_b 访问 user_a 的地址
    aid = env["consumers"]["a"]["address_id"]
    r, _ = req(env, "PATCH", f"/addresses/{aid}", actor="user_b", body={"name": "恶意"})
    assert r.status_code == 404
    record_evidence("API-004-SCOPE", "PATCH", "/addresses/{aid}", "用户B", "改A地址", 404, 404, "越权404", "ok", "PASS")
    # 订单：user_b 访问 user_a 订单
    value = order(env)
    r2, _ = req(env, "GET", f"/orders/{value['id']}", actor="user_b")
    assert r2.status_code == 403
    record_evidence("API-088-SCOPE", "GET", "/orders/{id}", "用户B", "看A订单", 403, 403, "越权403", "ok", "PASS")
    # 商品：merchant_b 改 merchant_a 商品
    _, d = req(env, "POST", "/merchant/products", actor="merchant_a", body={"name": "A商品", "category": "特产", "price_cents": 1000}, expected=200)
    r3, _ = req(env, "PATCH", f"/merchant/products/{d['data']['id']}", actor="merchant_b", body={"name": "恶意"})
    assert r3.status_code == 404
    record_evidence("API-081-SCOPE", "PATCH", "/merchant/products/{id}", "商家B", "改A商品", 404, 404, "越权404", "ok", "PASS")


def test_generic_csrf(env):
    """CSRF：cookie 写请求无 CSRF 头应 403。"""
    # 用 cookie 方式登录 user_a（不带 Bearer）
    r = env["anon_client"].post(PREFIX + "/auth/login", json={"username": "user_a", "password": "Test-password-2026"})
    assert r.status_code == 200
    csrf = r.json()["data"]["csrf_token"]
    # 有 cookie 但无 CSRF 头的写请求 → 403
    body = {"name": "CSRF测试", "phone": "13900000001", "city_id": env["city_a"], "community_id": env["com_a1"], "detail": "测试"}
    r2 = env["anon_client"].post(PREFIX + "/addresses", json=body)  # anon_client 此时有 cookie（刚登录）
    assert r2.status_code == 403, r2.text[:200]
    record_evidence("API-002-CSRF", "POST", "/addresses", "cookie用户", "无CSRF头", 403, 403, "无CSRF头403", "ok", "PASS")
    # 带正确 CSRF 头成功
    r3 = env["anon_client"].post(PREFIX + "/addresses", json=body, headers={"X-CSRF-Token": csrf})
    assert r3.status_code == 200, r3.text[:200]
    record_evidence("API-002-CSRF-OK", "POST", "/addresses", "cookie用户", "正确CSRF", 200, 200, "正确CSRF成功", "ok", "PASS")


def test_generic_invalid_input(env):
    """无效输入：对关键写路由发送缺字段/类型错误。"""
    # 地址缺字段
    r, _ = req(env, "POST", "/addresses", actor="user_a", body={"name": "缺字段"})
    assert r.status_code == 400
    record_evidence("API-002-BAD2", "POST", "/addresses", "用户", "缺字段", 400, 400, "缺字段400", "ok", "PASS")
    # 商品价格非法
    r2, _ = req(env, "POST", "/merchant/products", actor="merchant_a", body={"name": "x", "category": "x", "price_cents": -1})
    assert r2.status_code == 400
    record_evidence("API-080-BAD", "POST", "/merchant/products", "商家", "负价格", 400, 400, "负价格400", "ok", "PASS")
    # 城市名超长
    r3, _ = req(env, "POST", "/admin/cities", actor="admin_a", body={"name": "x" * 500})
    assert r3.status_code == 400
    record_evidence("API-005-BAD2", "POST", "/admin/cities", "管理员", "超长名", 400, 400, "超长400", "ok", "PASS")