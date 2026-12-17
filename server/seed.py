"""Explicit DEVELOPMENT-only data for end-to-end work, never loaded in production.

Set MALL_ENV=development and MALL_SEED_PASSWORD (10+ characters), then run
python -m server.seed. IDs are random; role ownership uses real database links.
"""
import json
import os
from PIL import Image, ImageDraw
from . import auth, commerce, db, media
from .errors import require


def seed():
    require(auth.development(), "SEED_DISABLED", "演示种子仅允许development环境", 403)
    password = os.environ.get("MALL_SEED_PASSWORD")
    require(password and len(password) >= 10, "SEED_PASSWORD", "请显式设置至少10字符的MALL_SEED_PASSWORD")
    db.init_db()
    with db.transaction() as conn:
        require(conn.execute("SELECT count(*) FROM users").fetchone()[0] == 0, "SEED_EXISTS", "数据库已有用户；不覆盖现有数据", 409)
        city_id, community_id = db.uid("city_"), db.uid("com_")
        conn.execute("INSERT INTO cities VALUES(?,?,1)", (city_id, "张家界"))
        conn.execute("INSERT INTO communities VALUES(?,?,?,?,?,1)", (community_id, city_id, "开发示例社区", 29.117, 110.479))
        admin = auth.create_user(conn, username="demo_admin", password=password, name="开发管理员", role="admin", city_id=city_id)
        merchants = []
        for i in (1, 2):
            merchant_id = db.uid("mer_")
            conn.execute("INSERT INTO merchants(id,name,city_id,source,status) VALUES(?,?,?,?,?)", (merchant_id, f"开发示例供应商{i}", city_id, "开发本地数据，不代表真实资质", "approved"))
            account = auth.create_user(conn, username="demo_merchant" + ("_2" if i == 2 else ""), password=password, name=f"开发商家{i}", role="merchant", city_id=city_id, merchant_id=merchant_id)
            merchants.append(account)
        store_id = db.uid("st_")
        conn.execute("INSERT INTO stores(id,name,city_id,community_id,latitude,longitude) VALUES(?,?,?,?,?,?)", (store_id, "开发示例门店", city_id, community_id, 29.117, 110.479))
        store = auth.create_user(conn, username="demo_store", password=password, name="开发店长", role="store", city_id=city_id, store_id=store_id)
        rider = auth.create_user(conn, username="demo_rider", password=password, name="开发配送员", role="rider", city_id=city_id)
        referral = auth.create_user(conn, username="demo_referrer", password=password, name="开发推广员", city_id=city_id)
        conn.execute("UPDATE users SET tier=0 WHERE id=?", (referral["id"],))
        customer = auth.create_user(conn, username="demo_user", password=password, name="开发消费者", phone="13800000001", city_id=city_id, referrer_id=referral["id"])
        address_id = db.uid("ad_")
        conn.execute("INSERT INTO addresses(id,user_id,name,phone,city_id,community_id,detail,latitude,longitude,is_default) VALUES(?,?,?,?,?,?,?,?,?,1)", (address_id, customer["id"], "开发消费者", "13800000001", city_id, community_id, "开发示例地址（非真实订单）", 29.117, 110.479))
        created = []
        for i, name, cents, kind in ((0, "开发示例莓茶", 6800, "goods"), (1, "开发示例蜂蜜", 12800, "goods"), (0, "开发示例饮用水", 1600, "water")):
            owner = merchants[i]
            media_id = db.uid("m_")
            path = media.media_root() / media_id
            image = Image.new("RGB", (640, 480), (31, 77, 60) if kind == "goods" else (58, 126, 155))
            ImageDraw.Draw(image).text((30, 30), "DEVELOPMENT SAMPLE - NOT FOR SALE", fill="white")
            image.save(path, "PNG")
            conn.execute("INSERT INTO media VALUES(?,?,?,?,?,?,?,?)", (media_id, owner["id"], "image", "image/png", str(path), path.stat().st_size, None, db.now()))
            product_id = db.uid("p_")
            conn.execute("INSERT INTO products(id,name,category,city_id,merchant_id,kind,price_cents,stock,status,description,images,created_at,updated_at) VALUES(?,?,?,?,?,?,?,0,'approved',?,?,?,?)", (product_id, name, "饮水" if kind == "water" else "特产", city_id, owner["merchant_id"], kind, cents, "仅限development验收，使用真实服务端会话与数据库；不是生产商品。", commerce.serial([media_id]), db.now(), db.now()))
            commerce.inventory_delta(conn, product_id, 100, "显式开发种子入库", owner)
            created.append(product_id)
        accounts = [admin, *merchants, customer, store, rider, referral]
        db.audit(conn, admin, "system.development_seed", "database", details={"account_count": len(accounts), "production": False})
        return {"development_only": True, "accounts": [{"username": x["username"], "role": x["role"], "id": x["id"]} for x in accounts], "city_id": city_id, "community_id": community_id, "product_ids": created, "customer_address_id": address_id, "password_source": "MALL_SEED_PASSWORD environment variable (not printed)"}


if __name__ == "__main__":
    print(json.dumps(seed(), ensure_ascii=False, indent=2))
