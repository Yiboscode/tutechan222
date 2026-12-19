import csv
from datetime import datetime, timedelta, timezone
import io
import json
import secrets
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from . import auth, catalog, commerce, db, management, validation as v
from .errors import require

router = APIRouter()
result, paged = catalog.result, catalog.paged


def account_fields(body):
    username = v.text(body, "username", minimum=3, maximum=64)
    temporary = not bool(body.get("password"))
    password = body.get("password") or secrets.token_urlsafe(18)
    # D01: pre-compute the password hash outside the write transaction.
    return username, password, temporary, auth.password_hash(password)


@router.post("/admin/merchants")
def create_merchant(body: dict, user=Depends(auth.current_user)):
    management.admin(user)
    name, city_id = v.text(body, "name"), v.text(body, "city_id")
    username, password, temporary, password_hash_value = account_fields(body)
    status = body.get("status", "approved")
    require(status in ("pending", "approved", "rejected", "inactive"), "STATUS", "供应商状态无效")
    with db.transaction() as conn:
        catalog.location_check(conn, city_id)
        merchant_id = db.uid("mer_")
        conn.execute("INSERT INTO merchants(id,name,city_id,source,status) VALUES(?,?,?,?,?)", (merchant_id, name, city_id, v.text(body, "source", default="", minimum=0, maximum=500), status))
        account = auth.create_user(conn, username=username, password=password, name=name, phone=v.phone(body) if "phone" in body else "", role="merchant", city_id=city_id, merchant_id=merchant_id, password_hash_value=password_hash_value)
        db.audit(conn, user, "merchant.create", "merchant", merchant_id, {"user_id": account["id"]})
        output = management.entity(conn.execute("SELECT * FROM merchants WHERE id=?", (merchant_id,)).fetchone())
        output.update(user=account, temporary_password=password if temporary else None)
        return result(output)


@router.patch("/admin/merchants/{merchant_id}")
def patch_merchant(merchant_id: str, body: dict, user=Depends(auth.current_user)):
    management.admin(user)
    v.allowed(body, {"name", "source", "status", "city_id", "phone"})
    with db.transaction() as conn:
        old = conn.execute("SELECT * FROM merchants WHERE id=?", (merchant_id,)).fetchone()
        require(old, "NOT_FOUND", "供应商不存在", 404)
        for field in ("name", "source", "city_id"):
            if field in body:
                value = v.text(body, field, minimum=0 if field == "source" else 1, maximum=500 if field == "source" else 200)
                if field == "city_id":
                    catalog.location_check(conn, value)
                    require(not conn.execute("SELECT 1 FROM products WHERE merchant_id=? AND city_id!=?", (merchant_id, value)).fetchone(), "CITY_MIGRATION", "已有商品不能直接迁移城市，请先处理原城市商品", 409)
                    conn.execute("UPDATE users SET city_id=? WHERE merchant_id=?", (value, merchant_id))
                conn.execute("UPDATE merchants SET " + field + "=? WHERE id=?", (value, merchant_id))
        if "phone" in body:
            conn.execute("UPDATE users SET phone=? WHERE merchant_id=?", (v.phone(body), merchant_id))
        if "status" in body:
            require(body["status"] in ("pending", "approved", "rejected", "inactive"), "STATUS", "供应商状态无效")
            conn.execute("UPDATE merchants SET status=? WHERE id=?", (body["status"], merchant_id))
            if body["status"] != "approved":
                conn.execute("UPDATE products SET status='offline',updated_at=? WHERE merchant_id=?", (db.now(), merchant_id))
                conn.execute("DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE merchant_id=?)", (merchant_id,))
        db.audit(conn, user, "merchant.update", "merchant", merchant_id, {"fields": sorted(body)})
        return result(management.entity(conn.execute("SELECT * FROM merchants WHERE id=?", (merchant_id,)).fetchone()))


@router.post("/admin/stores")
def create_store(body: dict, user=Depends(auth.current_user)):
    management.admin(user)
    username, password, temporary, password_hash_value = account_fields(body)
    name, city_id = v.text(body, "name"), v.text(body, "city_id")
    community_id = body.get("community_id") or None
    point = v.coordinates(body)
    raw_owner = body.get("owner_name")
    owner_name = v.text(body, "owner_name") if isinstance(raw_owner, str) and raw_owner.strip() else name
    phone = v.phone(body) if "phone" in body else ""
    with db.transaction() as conn:
        catalog.location_check(conn, city_id, community_id)
        store_id = db.uid("st_")
        conn.execute("INSERT INTO stores(id,name,city_id,community_id,latitude,longitude) VALUES(?,?,?,?,?,?)", (store_id, name, city_id, community_id, point["latitude"], point["longitude"]))
        account = auth.create_user(conn, username=username, password=password, name=owner_name, phone=phone, role="store", city_id=city_id, store_id=store_id, password_hash_value=password_hash_value)
        db.audit(conn, user, "store.create", "store", store_id, {"user_id": account["id"], "community_id": community_id})
        return result({**management.entity(conn.execute("SELECT * FROM stores WHERE id=?", (store_id,)).fetchone()), "user": account, "temporary_password": password if temporary else None})


@router.patch("/admin/stores/{store_id}")
def patch_store(store_id: str, body: dict, user=Depends(auth.current_user)):
    management.admin(user)
    v.allowed(body, {"name", "city_id", "community_id", "active", "latitude", "longitude"})
    with db.transaction() as conn:
        old = conn.execute("SELECT * FROM stores WHERE id=?", (store_id,)).fetchone()
        require(old, "NOT_FOUND", "门店不存在", 404)
        fields = {**dict(old), **body}
        catalog.location_check(conn, fields["city_id"], fields.get("community_id"))
        point = v.coordinates(fields)
        active = v.boolean(body, "active", bool(old["active"]))
        conn.execute("UPDATE stores SET name=?,city_id=?,community_id=?,active=?,latitude=?,longitude=? WHERE id=?", (v.text(fields, "name"), fields["city_id"], fields.get("community_id") or None, int(active), point["latitude"], point["longitude"], store_id))
        conn.execute("UPDATE users SET city_id=? WHERE store_id=?", (fields["city_id"], store_id))
        if not active:
            conn.execute("DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE store_id=?)", (store_id,))
        db.audit(conn, user, "store.update", "store", store_id, {"fields": sorted(body)})
        return result(management.entity(conn.execute("SELECT * FROM stores WHERE id=?", (store_id,)).fetchone()))


@router.post("/admin/stores/{store_id}/buyout")
def buyout(store_id: str, body: dict, user=Depends(auth.current_user)):
    management.admin(user)
    confirm = v.boolean(body, "confirm")
    note = v.text(body, "note", default="", minimum=0, maximum=2000)
    with db.transaction() as conn:
        require(conn.execute("SELECT 1 FROM stores WHERE id=?", (store_id,)).fetchone(), "NOT_FOUND", "门店不存在", 404)
        old = conn.execute("SELECT * FROM buyouts WHERE store_id=?", (store_id,)).fetchone()
        amount = db.settings(conn)["buyout_price_cents"]
        proof = body.get("proof_media_id")
        if old and old["status"] == "confirmed_manual":
            require(confirm and proof == old["proof_media_id"], "BUYOUT_IMMUTABLE", "已核验付款记录不可降级或改写；请保留原凭证和成交金额", 409)
            return result(dict(old))
        if proof:
            require(conn.execute("SELECT 1 FROM media WHERE id=? AND user_id=? AND kind='license'", (proof, user["id"])).fetchone(), "BUYOUT_PROOF", "须提供管理员本人上传的私有付款核验凭证(kind=license)", 409)
        if confirm:
            require(amount is not None and type(amount) is int and amount > 0, "BUYOUT_UNCONFIGURED", "经营权金额尚未配置，不能确认付款", 409)
            require(proof, "BUYOUT_PROOF", "须提供已上传的管理员私有付款核验凭证", 409)
            require(not conn.execute("SELECT 1 FROM buyouts WHERE proof_media_id=? AND store_id!=? AND status='confirmed_manual'", (proof, store_id)).fetchone(), "BUYOUT_PROOF_REUSED", "该核验凭证已用于另一门店的经营权付款", 409)
            require(note, "BUYOUT_NOTE", "须填写线下款项核对说明")
        buyout_id = old["id"] if old else db.uid("buy_")
        db.upsert(conn, "buyouts", ("id", "store_id", "amount_cents", "status", "proof_media_id", "note", "created_at"),
                  (buyout_id, store_id, amount, "confirmed_manual" if confirm else "registered", proof, note, db.now()),
                  ("store_id",), ("amount_cents", "status", "proof_media_id", "note"))
        conn.execute("UPDATE stores SET buyout_status=? WHERE id=?", ("confirmed_manual" if confirm else "registered", store_id))
        db.audit(conn, user, "store.buyout", "store", store_id, {"confirm_manual": confirm, "amount_cents": amount, "proof_media_id": proof})
        return result(dict(conn.execute("SELECT * FROM buyouts WHERE store_id=?", (store_id,)).fetchone()))


@router.post("/admin/users")
def create_user(body: dict, user=Depends(auth.current_user)):
    management.admin(user)
    role = body.get("role", "user")
    require(role in ("user", "rider", "admin"), "ROLE", "商家/门店账号请通过主体开户入口创建")
    username, password, temporary, password_hash_value = account_fields(body)
    name = v.text(body, "name")
    phone = v.phone(body) if "phone" in body else ""
    city_id = v.text(body, "city_id") if body.get("city_id") else None
    with db.transaction() as conn:
        if city_id:
            catalog.location_check(conn, city_id)
        require(role != "rider" or city_id, "CITY", "配送员须绑定城市")
        output = auth.create_user(conn, username=username, password=password, name=name, phone=phone, role=role, city_id=city_id, password_hash_value=password_hash_value)
        db.audit(conn, user, "user.create", "user", output["id"], {"role": role})
        return result({**output, "temporary_password": password if temporary else None})


@router.patch("/admin/users/{user_id}")
def patch_user(user_id: str, body: dict, user=Depends(auth.current_user)):
    management.admin(user)
    v.allowed(body, {"name", "phone", "active", "city_id", "role", "sales_user_id"})
    with db.transaction() as conn:
        old = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        require(old, "NOT_FOUND", "用户不存在", 404)
        updates = {}
        if "sales_user_id" in body:
            # Manual re-assignment of the salesperson credited with this customer's orders.
            seller = body["sales_user_id"]
            if seller is not None:
                require(isinstance(seller, str) and seller != user_id, "SALES_USER", "专属业务员无效")
                require(old["role"] == "user", "SALES_BIND_ROLE", "仅消费者账号可以绑定专属业务员")
                require(conn.execute("SELECT 1 FROM users WHERE id=? AND active=1 AND tier IS NOT NULL", (seller,)).fetchone(), "SALES_USER", "专属业务员须为已加入营销体系的有效账号")
            updates["sales_user_id"] = seller
            updates["sales_bound_at"] = db.now() if seller else None
        for field in ("name", "phone"):
            if field in body:
                updates[field] = v.text(body, field, minimum=0 if field == "phone" else 1, maximum=100)
        if "city_id" in body:
            # D17: self-registered consumers have no city; allow clearing/null.
            if body["city_id"] is not None:
                catalog.location_check(conn, body["city_id"])
            require(old["role"] not in ("merchant", "store"), "SUBJECT_CITY", "主体城市须通过对应主体管理修改")
            updates["city_id"] = body["city_id"]
        if "role" in body:
            require(old["role"] not in ("merchant", "store") and body["role"] in ("user", "rider", "admin"), "ROLE", "不能脱离主体映射任意改变商家/门店角色")
            updates["role"] = body["role"]
        require(updates.get("role", old["role"]) != "rider" or updates.get("city_id", old["city_id"]),
                "CITY", "配送员须绑定城市")
        if "active" in body:
            updates["active"] = int(v.boolean(body, "active"))
        if old["role"] == "admin" and (updates.get("role", "admin") != "admin" or updates.get("active", old["active"]) == 0):
            require(conn.execute("SELECT count(*) FROM users WHERE role='admin' AND active=1").fetchone()[0] > 1, "LAST_ADMIN", "不能停用或降级唯一有效管理员", 409)
        require(updates, "EMPTY", "没有可修改字段")
        conn.execute("UPDATE users SET " + ",".join(k + "=?" for k in updates) + " WHERE id=?", (*updates.values(), user_id))
        conn.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
        db.audit(conn, user, "user.update", "user", user_id, {"fields": sorted(updates)})
        return result(auth.public_user(conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone(), conn))


@router.post("/admin/users/{user_id}/reset-password")
def reset_password(user_id: str, body: dict, user=Depends(auth.current_user)):
    management.admin(user)
    password = body.get("password") or secrets.token_urlsafe(18)
    # D01: pre-compute the password hash outside the write transaction.
    password_hash_value = auth.password_hash(password)
    with db.transaction() as conn:
        # D36: admin-reset passwords expire at first login.
        require(conn.execute("UPDATE users SET password_hash=?,must_change_password=1 WHERE id=?", (password_hash_value, user_id)).rowcount, "NOT_FOUND", "用户不存在", 404)
        conn.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
        db.audit(conn, user, "user.password_reset", "user", user_id)
        return result({"user_id": user_id, "temporary_password": password, "sessions_revoked": True, "must_change_password": True})


@router.post("/admin/cities")
def city_create(body: dict, user=Depends(auth.current_user)):
    management.admin(user)
    name = v.text(body, "name")
    with db.transaction() as conn:
        city_id = db.uid("city_")
        conn.execute("INSERT INTO cities VALUES(?,?,?)", (city_id, name, int(v.boolean(body, "active", True))))
        db.audit(conn, user, "city.create", "city", city_id)
        return result(dict(conn.execute("SELECT * FROM cities WHERE id=?", (city_id,)).fetchone()))


@router.patch("/admin/cities/{city_id}")
def city_update(city_id: str, body: dict, user=Depends(auth.current_user)):
    management.admin(user)
    with db.transaction() as conn:
        row = conn.execute("SELECT * FROM cities WHERE id=?", (city_id,)).fetchone()
        require(row, "NOT_FOUND", "城市不存在", 404)
        conn.execute("UPDATE cities SET name=?,active=? WHERE id=?", (v.text(body, "name", default=row["name"]), int(v.boolean(body, "active", bool(row["active"]))), city_id))
        db.audit(conn, user, "city.update", "city", city_id)
        return result(dict(conn.execute("SELECT * FROM cities WHERE id=?", (city_id,)).fetchone()))


@router.post("/admin/communities")
def community_create(body: dict, user=Depends(auth.current_user)):
    management.admin(user)
    city_id = v.text(body, "city_id")
    point = v.coordinates(body)
    with db.transaction() as conn:
        catalog.location_check(conn, city_id)
        community_id = db.uid("com_")
        conn.execute("INSERT INTO communities VALUES(?,?,?,?,?,?)", (community_id, city_id, v.text(body, "name"), point["latitude"], point["longitude"], int(v.boolean(body, "active", True))))
        db.audit(conn, user, "community.create", "community", community_id)
        return result(dict(conn.execute("SELECT * FROM communities WHERE id=?", (community_id,)).fetchone()))


@router.patch("/admin/communities/{community_id}")
def community_update(community_id: str, body: dict, user=Depends(auth.current_user)):
    management.admin(user)
    with db.transaction() as conn:
        old = conn.execute("SELECT * FROM communities WHERE id=?", (community_id,)).fetchone()
        require(old, "NOT_FOUND", "小区不存在", 404)
        merged = {**dict(old), **body}
        require(merged["city_id"] == old["city_id"], "CITY_MIGRATION", "已建小区不能直接改变所属城市")
        point = v.coordinates(merged)
        conn.execute("UPDATE communities SET name=?,latitude=?,longitude=?,active=? WHERE id=?", (v.text(merged, "name"), point["latitude"], point["longitude"], int(v.boolean(body, "active", bool(old["active"]))), community_id))
        db.audit(conn, user, "community.update", "community", community_id)
        return result(dict(conn.execute("SELECT * FROM communities WHERE id=?", (community_id,)).fetchone()))


@router.post("/admin/products/{product_id}/review")
def product_review(product_id: str, body: dict, user=Depends(auth.current_user)):
    management.admin(user)
    with db.transaction() as conn:
        product = conn.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
        require(product, "NOT_FOUND", "商品不存在", 404)
        approve = v.boolean(body, "approve", default=None)
        require(not approve or conn.execute("SELECT status FROM merchants WHERE id=?", (product["merchant_id"],)).fetchone()[0] == "approved", "MERCHANT_INACTIVE", "供应商未获批准，不能上架", 409)
        require(not approve or len(json.loads(product["images"])) > 0, "PRODUCT_IMAGES", "商品须上传至少一张真实图片才能上架", 409)
        conn.execute("UPDATE products SET status=?,review_note=?,updated_at=? WHERE id=?", ("approved" if approve else "rejected", v.text(body, "note", default="", minimum=0, maximum=2000), db.now(), product_id))
        db.audit(conn, user, "product.approve" if approve else "product.reject", "product", product_id, {"note": body.get("note", "")})
        return result(catalog.product_view(conn, conn.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()))


@router.post("/admin/products/{product_id}/status")
def product_status(product_id: str, body: dict, user=Depends(auth.current_user)):
    management.admin(user)
    require(body.get("status") in ("offline", "approved"), "STATUS", "只支持上下架状态")
    if body["status"] == "approved":
        return product_review(product_id, {"approve": True, "note": body.get("note", "重新上架审核")}, user)
    with db.transaction() as conn:
        require(conn.execute("UPDATE products SET status='offline',updated_at=? WHERE id=?", (db.now(), product_id)).rowcount, "NOT_FOUND", "商品不存在", 404)
        db.audit(conn, user, "product.offline", "product", product_id)
        return result(catalog.product_view(conn, conn.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()))


@router.get("/admin/settings")
def settings_get(user=Depends(auth.current_user)):
    management.admin(user)
    with db.reading() as conn:
        return result(db.settings(conn))


@router.patch("/admin/settings")
def settings_patch(body: dict, user=Depends(auth.current_user)):
    management.admin(user)
    v.allowed(body, set(db.DEFAULTS) - {"permissions"})
    with db.transaction() as conn:
        config = {**db.settings(conn), **body}
        for key in ("merchant_bps", "platform_bps", "referral_bps", "store_bps"):
            v.integer(config, key, maximum=10000)
        require(sum(config[k] for k in ("merchant_bps", "platform_bps", "referral_bps", "store_bps")) == 10000, "RULES", "分账比例须合计10000基点")
        require(config["merchant_bps"] == 8000 and config["platform_bps"] == 500 and config["referral_bps"] + config["store_bps"] == 1500, "PHASE_ONE_RULES", "一期固定商家80%、公司5%、渠道15%；只能调整渠道内部比例")
        for key, low, high in (("water_gift_every", 1, 1000), ("counterfeit_multiplier", 1, 10000), ("session_seconds", 300, 86400), ("payment_expiry_seconds", 60, 86400), ("video_min_seconds", 1, 120), ("video_max_seconds", 1, 120)):
            v.integer(config, key, minimum=low, maximum=high)
        require(config["video_min_seconds"] <= config["video_max_seconds"], "RULES", "视频时长区间无效")
        require(config["water_gift_every"] == 10, "PHASE_ONE_RULES", "一期赠水规则固定为已付完成10桶赠1桶")
        v.boolean(config, "rules_confirmed")
        if config["buyout_price_cents"] is not None:
            v.integer(config, "buyout_price_cents", minimum=1)
        for key in body:
            conn.execute("UPDATE settings SET value=? WHERE `key`=?", (commerce.serial(config[key]), key))
        db.audit(conn, user, "settings.update", "settings", details={"changed": body})
        return result(config)


@router.get("/admin/permissions")
def permissions_get(user=Depends(auth.current_user)):
    management.admin(user)
    with db.reading() as conn:
        return result(db.settings(conn)["permissions"])


@router.patch("/admin/permissions")
def permissions_patch(body: dict, user=Depends(auth.current_user)):
    management.admin(user)
    require(set(body) <= set("012345"), "PERMISSION", "等级键须为0至5")
    names = {"marketing.self", "marketing.team", "marketing.report", "marketing.city"}
    require(all(isinstance(x, list) and all(isinstance(y, str) and y in names for y in x) for x in body.values()), "PERMISSION", "权限不在已支持能力白名单")
    with db.transaction() as conn:
        matrix = {**db.settings(conn)["permissions"], **body}
        conn.execute("UPDATE settings SET value=? WHERE `key`='permissions'", (commerce.serial(matrix),))
        db.audit(conn, user, "permissions.update", "settings", details=body)
        return result(matrix)


def date_range(from_date, to_date):
    try:
        lower = int(datetime.fromisoformat(from_date).replace(tzinfo=timezone(timedelta(hours=8))).timestamp()) if from_date else 0
        upper = int((datetime.fromisoformat(to_date).replace(tzinfo=timezone(timedelta(hours=8))) + timedelta(days=1)).timestamp()) if to_date else db.now() + 1
    except ValueError:
        require(False, "DATE", "日期须为YYYY-MM-DD")
    require(lower < upper, "DATE", "开始日期不得晚于结束日期")
    return lower, upper


def report_data(conn, from_date="", to_date="", city_id=""):
    lower, upper = date_range(from_date, to_date)
    city_sql = " AND city_id=?" if city_id else ""
    city_args = (city_id,) if city_id else ()
    where = "created_at>=? AND created_at<?" + city_sql
    args = (lower, upper) + city_args
    # Derive period totals from the same daily rows instead of scanning the range five times.
    mysql = db.is_mysql(conn)
    day = ("LEFT(TIMESTAMPADD(SECOND,created_at+28800,'1970-01-01'),10)"
           if mysql else "date(created_at,'unixepoch','+8 hours')")
    daily = db.rows(conn, f"""
        SELECT {day} AS day, COUNT(*) AS order_count,
               COALESCE(SUM(CASE WHEN paid_at IS NOT NULL THEN paid_cents ELSE 0 END),0) AS collected,
               COALESCE(SUM(CASE WHEN status='completed' THEN paid_cents ELSE 0 END),0) AS revenue_cents,
               COALESCE(SUM(CASE WHEN status='refunded' THEN paid_cents ELSE 0 END),0) AS returned_cents
        FROM orders WHERE {where} GROUP BY day ORDER BY day
    """, args)
    order_count = sum(row["order_count"] for row in daily)
    paid_cents = sum(row.pop("collected") for row in daily)
    revenue_cents = sum(row["revenue_cents"] for row in daily)
    refunded_cents = sum(row.pop("returned_cents") for row in daily)
    buyer_sql = ("SELECT count(DISTINCT user_id) FROM orders WHERE " + where
                 if db.is_mysql(conn) else
                 "SELECT count(*) FROM (SELECT user_id FROM orders INDEXED BY orders_user_created WHERE " + where + " GROUP BY user_id)")
    purchasing_users = conn.execute(buyer_sql, args).fetchone()[0]
    summary = {"order_count": order_count, "paid_cents": paid_cents, "revenue_cents": revenue_cents,
               "refunded_cents": refunded_cents, "purchasing_users": purchasing_users}
    summary["user_count"] = conn.execute("SELECT count(*) FROM users WHERE created_at>=? AND created_at<? AND (?='' OR city_id=?)", (lower, upper, city_id, city_id)).fetchone()[0]
    summary["active_users"] = conn.execute("SELECT count(DISTINCT s.user_id) FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.created_at>=? AND s.created_at<? AND (?='' OR u.city_id=?)", (lower, upper, city_id, city_id)).fetchone()[0]
    product_city = " AND city_id=?" if city_id else ""
    sales_filter = "status='completed' AND created_at>=? AND created_at<?" + product_city
    if mysql:
        source = "orders o"
        restriction = "WHERE " + sales_filter
        items = """JSON_TABLE(o.items,'$[*]' COLUMNS(
             pid VARCHAR(96) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin PATH '$.product_id',
             quantity BIGINT PATH '$.quantity', price_cents BIGINT PATH '$.price_cents')) j"""
        pid, quantity, price = "j.pid", "j.quantity", "j.price_cents"
    else:
        # SQLite stores each basket as JSON text. Expand identical baskets once, preserving
        # their multiplicity. Grouping the full text keeps historical prices and quantities distinct.
        source = f"(SELECT items,COUNT(*) AS copies FROM orders WHERE {sales_filter} GROUP BY items) o"
        restriction = ""
        items = "json_each(o.items) j"
        pid = "json_extract(j.value,'$.product_id')"
        quantity = "(o.copies * json_extract(j.value,'$.quantity'))"
        price = "json_extract(j.value,'$.price_cents')"
    product_sql = f"""
        SELECT p.id, p.name, p.category, COALESCE(a.quantity, 0) AS quantity,
               COALESCE(a.revenue_cents, 0) AS revenue_cents
        FROM products p
        LEFT JOIN (
            SELECT {pid} AS pid, SUM({quantity}) AS quantity, SUM({quantity} * {price}) AS revenue_cents
            FROM {source}, {items}
            {restriction}
            GROUP BY pid
        ) a ON a.pid = p.id
        WHERE (?='' OR p.city_id=?)
        ORDER BY quantity DESC, p.id
    """
    product_args = (lower, upper) + city_args + (city_id, city_id)
    products = db.rows(conn, product_sql, product_args)
    summary["sales_count"] = sum(x["quantity"] for x in products)
    return {**summary, "summary": summary, "daily": daily, "products": products, "from": from_date, "to": to_date, "city_id": city_id}


@router.get("/admin/reports")
def reports(request: Request, user=Depends(auth.current_user)):
    management.admin(user)
    with db.reading() as conn:
        return result(report_data(conn, request.query_params.get("from", ""), request.query_params.get("to", ""), request.query_params.get("city_id", "")))


@router.get("/admin/overview")
def overview(user=Depends(auth.current_user)):
    management.admin(user)
    with db.reading() as conn:
        output = report_data(conn)
        output.update(product_count=conn.execute("SELECT count(*) FROM products").fetchone()[0], merchant_count=conn.execute("SELECT count(*) FROM merchants").fetchone()[0], pending_products=conn.execute("SELECT count(*) FROM products WHERE status='pending'").fetchone()[0], pending_refunds=conn.execute("SELECT count(*) FROM refunds WHERE status='requested'").fetchone()[0])
        return result(output)


@router.get("/admin/finance")
def finance(user=Depends(auth.current_user)):
    management.admin(user)
    with db.reading() as conn:
        scalar = lambda sql: conn.execute(sql).fetchone()[0]
        return result({"balance_cents": scalar("SELECT COALESCE(SUM(amount_cents),0) FROM ledgers WHERE owner_type='platform'"), "held_cents": scalar("SELECT COALESCE(SUM(amount_cents),0) FROM withdrawals WHERE status IN ('requested','approved','processing')"), "unallocated_cents": scalar("SELECT COALESCE(SUM(amount_cents),0) FROM ledgers WHERE owner_type LIKE 'unallocated_%'"), "total_paid_cents": scalar("SELECT COALESCE(SUM(paid_cents),0) FROM orders WHERE paid_at IS NOT NULL"), "total_refunded_cents": scalar("SELECT COALESCE(SUM(original_total_cents),0) FROM refunds WHERE status='refunded'"), "ledger_balance_cents": scalar("SELECT COALESCE(SUM(amount_cents),0) FROM ledgers")})


@router.get("/admin/export/{module}.csv")
def export(module: str, request: Request, user=Depends(auth.current_user)):
    management.admin(user)
    city_id, query, status = (request.query_params.get(x, "") for x in ("city_id", "q", "status"))
    with db.reading() as conn:
        if module in ("reports", "sales", "users-report"):
            report = report_data(conn, request.query_params.get("from", ""), request.query_params.get("to", ""), city_id)
            data = report["products"] if module == "sales" else [report["summary"]]
        elif module == "products":
            data = db.rows(conn, "SELECT id,name,category,city_id,merchant_id,price_cents,stock,status,sales_count FROM products WHERE (?='' OR city_id=?) AND name LIKE ? AND (?='' OR status=?) ORDER BY id", (city_id, city_id, "%" + query + "%", status, status))
        elif module == "orders":
            lower, upper = date_range(request.query_params.get("from", ""), request.query_params.get("to", ""))
            data = db.rows(conn, "SELECT number,kind,city_id,merchant_id,store_id,total_cents,paid_cents,status,created_at FROM orders WHERE created_at>=? AND created_at<? AND (?='' OR city_id=?) AND (?='' OR status=?)", (lower, upper, city_id, city_id, status, status))
        elif module == "finance":
            lower, upper = date_range(request.query_params.get("from", ""), request.query_params.get("to", ""))
            data = db.rows(conn, "SELECT l.id,l.event_key,l.order_id,l.owner_type,l.owner_id,l.amount_cents,l.kind,l.note,l.created_at FROM ledgers l LEFT JOIN orders o ON o.id=l.order_id WHERE l.created_at>=? AND l.created_at<? AND (?='' OR o.city_id=?) ORDER BY l.created_at,l.id", (lower, upper, city_id, city_id))
        elif module == "users":
            data = db.rows(conn, "SELECT id,name,role,city_id,tier,active,created_at FROM users WHERE (?='' OR city_id=?) AND name LIKE ?", (city_id, city_id, "%" + query + "%"))
        else:
            require(False, "EXPORT_MODULE", "不支持的导出模块", 404)
        output = io.StringIO(newline="")
        names = list(data[0]) if data else ["no_matching_records"]
        writer = csv.DictWriter(output, fieldnames=names)
        writer.writeheader()
        # Neutralize spreadsheet formulas from user-provided labels, while preserving integer cents.
        for row in data:
            writer.writerow({k: ("'" + val if isinstance(val, str) and (val[:1] in ("\t", "\r", "\n") or val.lstrip()[:1] in ("=", "+", "-", "@", "＝", "＋", "－", "＠")) else val) for k, val in row.items()})
        return Response("\ufeff" + output.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{module}.csv"', "Cache-Control": "no-store"})


@router.get("/admin/{module}")
def list_module(module: str, q: str = Query("", max_length=100), status: str = "", city_id: str = "", page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100), tier: str = Query("", pattern="^(|[0-5]|set)$"), user=Depends(auth.current_user)):
    management.admin(user)
    tables = {"merchants": "merchants", "stores": "stores", "users": "users", "cities": "cities", "communities": "communities", "products": "products", "orders": "orders", "licenses": "licenses", "settlements": "settlements", "withdrawals": "withdrawals", "audit": "audit", "outbox": "outbox", "refunds": "refunds", "ledgers": "ledgers", "ticket_redemptions": "ticket_redemptions"}
    require(module in tables, "NOT_FOUND", "模块不存在", 404)
    table = tables[module]
    with db.reading() as conn:
        cols = db.columns(conn, table)
        clauses, args = ["1=1"], []
        if "city_id" in cols and city_id:
            clauses.append("city_id=?")
            args.append(city_id)
        if "status" in cols and status:
            clauses.append("status=?")
            args.append(status)
        # D24: server-side tier filter for the marketing roster; tier='set'
        # means "any tier" (tier IS NOT NULL).
        if table == "users" and tier:
            if tier == "set":
                clauses.append("tier IS NOT NULL")
            else:
                clauses.append("tier=?")
                args.append(int(tier))
        if "name" in cols and q:
            if table == "users":
                # D24: search matches name, username, or phone as the UI claims.
                clauses.append("(name LIKE ? OR username LIKE ? OR phone LIKE ?)")
                args.extend(["%" + q + "%"] * 3)
            else:
                clauses.append("name LIKE ?")
                args.append("%" + q + "%")
        clause = " AND ".join(clauses)
        total = conn.execute("SELECT count(*) FROM " + table + " WHERE " + clause, args).fetchone()[0]
        key = "id" if "id" in cols else "order_id"
        order = "created_at DESC," + key if "created_at" in cols else key
        selected = conn.execute("SELECT * FROM " + table + " WHERE " + clause + " ORDER BY " + order + " LIMIT ? OFFSET ?", (*args, page_size, (page - 1) * page_size)).fetchall()
        if module == "products":
            output = [catalog.product_view(conn, x) for x in selected]
        elif module == "users":
            output = [auth.public_user(x, conn) for x in selected]
        elif module == "orders":
            output = [commerce.get_order(conn, x["id"]) for x in selected]
        else:
            output = [management.entity(x) for x in selected]
            if module in ("merchants", "stores"):
                fk = "merchant_id" if module == "merchants" else "store_id"
                for value in output:
                    account = conn.execute("SELECT id,username,name,phone,active FROM users WHERE " + fk + "=? ORDER BY created_at,id LIMIT 1", (value["id"],)).fetchone()
                    if account:
                        value.update(username=account["username"], phone=account["phone"], user_id=account["id"], account_active=bool(account["active"]))
        return paged(output, total, page, page_size)
