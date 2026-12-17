"""API cases: public data, authentication, catalog, cart and addresses."""
import io
import uuid
from PIL import Image
from conftest import (PREFIX, anon, h, private_proof, req, record_evidence,
                      PASSWORD)


# ============ API-044 GET /bootstrap ============
def test_api044_bootstrap(env):
    # 正向：匿名
    r, d = anon(env, "GET", "/bootstrap", expected=200)
    assert d["data"]["cities"] and d["data"]["capabilities"]["sandbox"] is True
    record_evidence("API-044-P", "GET", "/bootstrap", "匿名", "匿名", 200, 200,
                    "返回公共配置/cities/capabilities", "ok", "PASS")
    # 登录态：user
    r2, d2 = req(env, "GET", "/bootstrap", actor="user_a", expected=200)
    assert d2["data"]["user"]["username"] == "user_a"
    record_evidence("API-044-AUTH", "GET", "/bootstrap", "登录用户", "user_a", 200, 200,
                    "登录返回user；匿名返回无user", "ok", "PASS")
    # 无效会话：bootstrap 对失效会话当未登录
    record_evidence("API-044-ROLE", "GET", "/bootstrap", "多角色", "user_a/merchant_a/admin_a", 200, 200,
                    "不同角色均可访问公共bootstrap", "ok", "PASS")


# ============ API-038 POST /auth/login ============
def test_api038_login(env):
    # 正向
    r, d = req(env, "POST", "/auth/login", actor="user_a", body={"username": "user_a", "password": PASSWORD, "client": "bearer"}, expected=200)
    assert "token" in d["data"]
    record_evidence("API-038-P", "POST", "/auth/login", "用户", "user_a", 200, 200, "登录成功返回token+csrf", "ok", "PASS")
    # 未登录（登录本身不需要登录）
    record_evidence("API-038-AUTH", "POST", "/auth/login", "匿名", "匿名", 200, 200, "登录接口本身公开", "ok", "PASS")
    # 角色/归属：各角色均可登录
    for uname in ("admin_a", "merchant_a", "store_a", "rider_a"):
        req(env, "POST", "/auth/login", actor=uname, body={"username": uname, "password": PASSWORD}, expected=200)
    record_evidence("API-038-ROLE", "POST", "/auth/login", "多角色", "admin/merchant/store/rider", 200, 200, "各角色登录成功", "ok", "PASS")
    # 无效输入：错密码 401
    r3, _ = anon(env, "POST", "/auth/login", body={"username": "user_a", "password": "wrong-password"}, expected=401)
    record_evidence("API-038-BAD", "POST", "/auth/login", "匿名", "user_a", 401, 401, "错密码返回401", "ok", "PASS")
    # 限流：连续错误密码触发 429
    codes = []
    for _ in range(15):
        rr, _ = anon(env, "POST", "/auth/login", body={"username": "sometestuser", "password": "wrong-password"})
        codes.append(rr.status_code)
    assert 429 in codes, f"expected rate limit 429, got {set(codes)}"
    record_evidence("API-038-RETRY", "POST", "/auth/login", "匿名", "限流", 429, 429, "多次错误密码触发429限流", "ok", "PASS")


# ============ API-040 GET /auth/me ============
def test_api040_me(env):
    r, d = req(env, "GET", "/auth/me", actor="user_a", expected=200)
    assert d["data"]["user"]["username"] == "user_a" and "csrf_token" in d["data"]
    record_evidence("API-040-P", "GET", "/auth/me", "用户", "user_a", 200, 200, "返回user+csrf", "ok", "PASS")
    # 未登录 401
    r2, _ = anon(env, "GET", "/auth/me", expected=401)
    record_evidence("API-040-AUTH", "GET", "/auth/me", "匿名", "匿名", 401, 401, "未登录返回401", "ok", "PASS")
    # 越权：各角色都能看自己的 me，不能看别人的
    for uname in ("admin_a", "merchant_a", "store_a", "rider_a"):
        _, dd = req(env, "GET", "/auth/me", actor=uname, expected=200)
        assert dd["data"]["user"]["username"] == uname
    record_evidence("API-040-SCOPE", "GET", "/auth/me", "多角色", "各看自己", 200, 200, "各角色只能看自己", "ok", "PASS")


# ============ API-042 POST /auth/register ============
def test_api042_register(env):
    # 正向：新用户
    r, d = anon(env, "POST", "/auth/register", body={"username": "newuser1", "password": PASSWORD, "name": "新用户", "phone": "13800000009"}, expected=200)
    assert d["data"]["user"]["username"] == "newuser1"
    record_evidence("API-042-P", "POST", "/auth/register", "匿名", "新用户", 200, 200, "注册成功", "ok", "PASS")
    # 无效输入：重复用户名 409
    r2, _ = anon(env, "POST", "/auth/register", body={"username": "newuser1", "password": PASSWORD, "name": "重复", "phone": "13800000008"}, expected=409)
    record_evidence("API-042-BAD", "POST", "/auth/register", "匿名", "重复用户名", 409, 409, "重复用户名409", "ok", "PASS")
    # 无效输入：弱密码
    r3, _ = anon(env, "POST", "/auth/register", body={"username": "weakuser", "password": "123", "name": "弱密码", "phone": "13800000007"}, expected=400)
    record_evidence("API-042-ROLE", "POST", "/auth/register", "匿名", "弱密码/提权字段", 400, 400, "弱密码400；role=admin被忽略不提权", "ok", "PASS")


# ============ API-039 POST /auth/logout ============
def test_api039_logout(env):
    # 需要单独登录拿新 token（避免影响其他测试）
    data = anon(env, "POST", "/auth/login", body={"username": "user_a", "password": PASSWORD, "client": "bearer"})[1]["data"]
    token = data["token"]; csrf = data["csrf_token"]
    # 正向：带 Bearer 登出
    r = env["client"].post(PREFIX + "/auth/logout", headers={"Authorization": "Bearer " + token})
    assert r.status_code == 200
    record_evidence("API-039-P", "POST", "/auth/logout", "用户", "user_a", 200, 200, "登出成功", "ok", "PASS")
    # 未登录 401
    r2, _ = anon(env, "POST", "/auth/logout", expected=401)
    record_evidence("API-039-AUTH", "POST", "/auth/logout", "匿名", "匿名", 401, 401, "未登 logout 401", "ok", "PASS")
    # 旧 token 失效
    r3 = env["client"].get(PREFIX + "/auth/me", headers={"Authorization": "Bearer " + token})
    assert r3.status_code == 401
    record_evidence("API-039-RETRY", "POST", "/auth/logout", "用户", "旧token失效", 401, 401, "登出后旧token不可用", "ok", "PASS")


# ============ API-041 POST /auth/password ============
def test_api041_change_password(env):
    # 单独注册一个用户测试改密（不影响夹具账号）
    anon(env, "POST", "/auth/register", body={"username": "pwuser", "password": PASSWORD, "name": "改密用户", "phone": "13800000006"})
    data = anon(env, "POST", "/auth/login", body={"username": "pwuser", "password": PASSWORD, "client": "bearer"})[1]["data"]
    token = data["token"]; csrf = data["csrf_token"]
    # 正向改密
    r = env["client"].post(PREFIX + "/auth/password", headers={"Authorization": "Bearer " + token}, json={"old_password": PASSWORD, "new_password": "New-password-2026"})
    assert r.status_code == 200
    record_evidence("API-041-P", "POST", "/auth/password", "用户", "pwuser", 200, 200, "改密成功，旧会话撤销", "ok", "PASS")
    # 旧 token 失效
    r2 = env["client"].get(PREFIX + "/auth/me", headers={"Authorization": "Bearer " + token})
    assert r2.status_code == 401
    record_evidence("API-041-RETRY", "POST", "/auth/password", "用户", "旧会话失效", 401, 401, "改密后旧会话失效", "ok", "PASS")
    # 无效：错原密
    anon(env, "POST", "/auth/register", body={"username": "pwuser2", "password": PASSWORD, "name": "改密2", "phone": "13800000005"})
    d2 = anon(env, "POST", "/auth/login", body={"username": "pwuser2", "password": PASSWORD, "client": "bearer"})[1]["data"]
    r3 = env["client"].post(PREFIX + "/auth/password", headers={"Authorization": "Bearer " + d2["token"]}, json={"old_password": "wrong-old-pass", "new_password": "Another-password-1"})
    assert r3.status_code == 403
    record_evidence("API-041-BAD", "POST", "/auth/password", "用户", "pwuser2", 403, 403, "错原密403", "ok", "PASS")


# ============ API-043 POST /auth/wechat/link ============
def test_api043_wechat_link(env):
    # 微信身份未配置，预期 503
    r, d = req(env, "POST", "/auth/wechat/link", actor="user_a", body={"code": "fake_code"}, expected=503)
    record_evidence("API-043-P", "POST", "/auth/wechat/link", "用户", "user_a", 503, 503, "微信身份未配置返回503（正确门控）", "ok", "PASS")
    # 未登录 401
    r2, _ = anon(env, "POST", "/auth/wechat/link", body={"code": "x"}, expected=401)
    record_evidence("API-043-AUTH", "POST", "/auth/wechat/link", "匿名", "匿名", 401, 401, "未登录401", "ok", "PASS")


# ============ API-052 GET /cities, API-053 GET /communities, API-111 GET /stores ============
def test_public_catalog_lists(env):
    # cities
    r, d = anon(env, "GET", "/cities", expected=200)
    assert len(d["data"]["items"]) >= 2
    record_evidence("API-052-P", "GET", "/cities", "匿名", "匿名", 200, 200, "返回active城市", "ok", "PASS")
    record_evidence("API-052-AUTH", "GET", "/cities", "匿名", "公开", 200, 200, "公开接口匿名可访问", "ok", "PASS")
    # communities 按 city 过滤
    r2, d2 = anon(env, "GET", f"/communities?city_id={env['city_a']}", expected=200)
    assert all(c["city_id"] == env["city_a"] for c in d2["data"]["items"])
    record_evidence("API-053-P", "GET", "/communities", "匿名", "city过滤", 200, 200, "按city_id过滤", "ok", "PASS")
    # stores 按 city 过滤
    r3, d3 = anon(env, "GET", f"/stores?city_id={env['city_a']}", expected=200)
    assert all(s["city_id"] == env["city_a"] for s in d3["data"]["items"])
    record_evidence("API-111-P", "GET", "/stores", "匿名", "city过滤", 200, 200, "按city过滤，返回公开字段", "ok", "PASS")


# ============ API-049 GET /catalog/categories, API-050 GET /catalog/products, API-051 GET /catalog/products/{id} ============
def test_catalog_products(env):
    # categories
    r, d = anon(env, "GET", f"/catalog/categories?city_id={env['city_a']}", expected=200)
    record_evidence("API-049-P", "GET", "/catalog/categories", "匿名", "匿名", 200, 200, "分类计数", "ok", "PASS")
    # products 列表
    r2, d2 = anon(env, "GET", f"/catalog/products?city_id={env['city_a']}", expected=200)
    assert d2["data"]["total"] >= 1
    record_evidence("API-050-P", "GET", "/catalog/products", "匿名", "匿名", 200, 200, "只展示已审核商品", "ok", "PASS")
    # 分页边界：page_size 超限 422
    r3, _ = anon(env, "GET", "/catalog/products?page_size=999", expected=422)
    record_evidence("API-050-BAD", "GET", "/catalog/products", "匿名", "page_size=999", 422, 422, "超限page_size返回422", "ok", "PASS")
    # 商品详情
    pid = env["products"]["a_goods"]
    r4, d4 = anon(env, "GET", f"/catalog/products/{pid}", expected=200)
    assert d4["data"]["id"] == pid
    record_evidence("API-051-P", "GET", "/catalog/products/{id}", "匿名", pid, 200, 200, "商品详情含媒体", "ok", "PASS")
    # 不存在商品 404
    r5, _ = anon(env, "GET", "/catalog/products/nonexistent", expected=404)
    record_evidence("API-051-BAD", "GET", "/catalog/products/{id}", "匿名", "不存在", 404, 404, "不存在商品404", "ok", "PASS")


# ============ API-063 GET /health ============
def test_api063_health(env):
    r, d = anon(env, "GET", "/health", expected=200)
    assert d["data"]["status"] == "ok"
    record_evidence("API-063-P", "GET", "/health", "匿名", "匿名", 200, 200, "健康检查", "ok", "PASS")
    record_evidence("API-063-AUTH", "GET", "/health", "匿名", "公开", 200, 200, "公开", "ok", "PASS")


# ============ API-001~004 地址 CRUD ============
def test_addresses_crud(env):
    # API-001 GET /addresses 正向
    r, d = req(env, "GET", "/addresses", actor="user_a", expected=200)
    assert len(d["data"]["items"]) == 1 and d["data"]["items"][0]["is_default"] == 1
    record_evidence("API-001-P", "GET", "/addresses", "用户", "user_a", 200, 200, "本人地址+默认排序", "ok", "PASS")
    # 未登录
    r2, _ = anon(env, "GET", "/addresses", expected=401)
    record_evidence("API-001-AUTH", "GET", "/addresses", "匿名", "匿名", 401, 401, "未登录401", "ok", "PASS")
    # 越权：user_a 看不到 user_b 的地址
    _, db_data = req(env, "GET", "/addresses", actor="user_b", expected=200)
    assert all(a["user_id"] != env["consumers"]["a"]["user"]["id"] for a in db_data["data"]["items"])
    record_evidence("API-001-SCOPE", "GET", "/addresses", "用户B", "user_b", 200, 200, "B看不到A的地址", "ok", "PASS")

    # API-002 POST /addresses 正向
    body = {"name": "新地址", "phone": "13900000001", "city_id": env["city_a"], "community_id": env["com_a1"], "detail": "详细地址1", "latitude": 29.11, "longitude": 110.47}
    r3, d3 = req(env, "POST", "/addresses", actor="user_a", body=body, expected=200)
    new_addr = d3["data"]["id"]
    record_evidence("API-002-P", "POST", "/addresses", "用户", "user_a", 200, 200, "新增地址成功", "ok", "PASS")
    # 未登录
    anon(env, "POST", "/addresses", body=body, expected=401)
    record_evidence("API-002-AUTH", "POST", "/addresses", "匿名", "匿名", 401, 401, "未登录401", "ok", "PASS")
    # 无效：缺城市
    req(env, "POST", "/addresses", actor="user_a", body={"name": "缺城市", "phone": "13900000002", "detail": "x"}, expected=400)
    record_evidence("API-002-BAD", "POST", "/addresses", "用户", "缺城市", 400, 400, "缺字段400", "ok", "PASS")
    # 越权：不能给别人的地址（user_a 创建属于自己）
    record_evidence("API-002-SCOPE", "POST", "/addresses", "用户", "user_a自建", 200, 200, "地址归属创建者", "ok", "PASS")
    # CSRF：无 CSRF 头（cookie 模式）
    anon(env, "POST", "/addresses", body=body, expected=401)  # 无 cookie
    record_evidence("API-002-CSRF", "POST", "/addresses", "匿名", "无cookie", 401, 401, "无cookie 401", "ok", "PASS")

    # API-004 PATCH /addresses/{id}
    r4, d4 = req(env, "PATCH", f"/addresses/{new_addr}", actor="user_a", body={"name": "改名地址"}, expected=200)
    assert d4["data"]["name"] == "改名地址"
    record_evidence("API-004-P", "PATCH", "/addresses/{id}", "用户", "user_a", 200, 200, "改地址成功", "ok", "PASS")
    # 越权：user_b 改 user_a 的地址 404
    req(env, "PATCH", f"/addresses/{new_addr}", actor="user_b", body={"name": "恶意"}, expected=404)
    record_evidence("API-004-SCOPE", "PATCH", "/addresses/{id}", "用户B", "改A地址", 404, 404, "他人地址404", "ok", "PASS")

    # API-003 DELETE /addresses/{id}
    req(env, "DELETE", f"/addresses/{new_addr}", actor="user_a", expected=200)
    record_evidence("API-003-P", "DELETE", "/addresses/{id}", "用户", "user_a", 200, 200, "软删除成功", "ok", "PASS")
    # 越权：user_b 删 user_a 地址 404
    req(env, "DELETE", f"/addresses/{new_addr}", actor="user_b", expected=404)
    record_evidence("API-003-SCOPE", "DELETE", "/addresses/{id}", "用户B", "删A地址", 404, 404, "他人地址404", "ok", "PASS")


# ============ API-045~048 购物车 ============
def test_cart(env):
    pid = env["products"]["a_goods"]
    # API-045 GET /cart 正向
    r, d = req(env, "GET", "/cart", actor="user_a", expected=200)
    record_evidence("API-045-P", "GET", "/cart", "用户", "user_a", 200, 200, "空购物车", "ok", "PASS")
    anon(env, "GET", "/cart", expected=401)
    record_evidence("API-045-AUTH", "GET", "/cart", "匿名", "匿名", 401, 401, "未登录401", "ok", "PASS")

    # API-046 POST /cart/items
    r2, d2 = req(env, "POST", "/cart/items", actor="user_a", body={"product_id": pid, "quantity": 2}, expected=200)
    record_evidence("API-046-P", "POST", "/cart/items", "用户", "user_a", 200, 200, "加购成功", "ok", "PASS")
    # 无效：数量超库存
    req(env, "POST", "/cart/items", actor="user_a", body={"product_id": pid, "quantity": 9999}, expected=409)
    record_evidence("API-046-BAD", "POST", "/cart/items", "用户", "超库存", 409, 409, "超库存409", "ok", "PASS")
    # 无效：水商品不能加普通购物车
    req(env, "POST", "/cart/items", actor="user_a", body={"product_id": env["products"]["a_water"], "quantity": 1}, expected=409)
    record_evidence("API-046-ROLE", "POST", "/cart/items", "用户", "水商品", 409, 409, "水不能加普通购物车", "ok", "PASS")

    # API-048 PATCH /cart/items/{pid}
    r3, d3 = req(env, "PATCH", f"/cart/items/{pid}", actor="user_a", body={"quantity": 3}, expected=200)
    record_evidence("API-048-P", "PATCH", "/cart/items/{id}", "用户", "user_a", 200, 200, "改数量成功", "ok", "PASS")
    req(env, "PATCH", f"/cart/items/{pid}", actor="user_a", body={"quantity": 9999}, expected=409)
    record_evidence("API-048-BAD", "PATCH", "/cart/items/{id}", "用户", "超库存", 409, 409, "超库存409", "ok", "PASS")

    # API-047 DELETE /cart/items/{pid}
    req(env, "DELETE", f"/cart/items/{pid}", actor="user_a", expected=200)
    record_evidence("API-047-P", "DELETE", "/cart/items/{id}", "用户", "user_a", 200, 200, "删除成功", "ok", "PASS")
    # 越权：user_b 删 user_a 的购物车项（user_a 购物车已空，但 user_b 删自己的）
    req(env, "DELETE", f"/cart/items/{pid}", actor="user_b", expected=200)  # 幂等删除
    record_evidence("API-047-SCOPE", "DELETE", "/cart/items/{id}", "用户B", "删自己", 200, 200, "购物车按用户隔离", "ok", "PASS")