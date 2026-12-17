"""R2 回归：提现合并余额出款（R2-001）、门店订单隐私（R2-002）。

覆盖两项已修复的缺陷：
- R2-001：门店/商家账号同时是推荐人时，提现申请和审批按“主体余额+推荐佣金”校验，
  而登记出款只看主体余额，审批通过后永远无法出款（409 INSUFFICIENT_FUNDS）。
- R2-002：门店订单列表只脱敏电话，与门店无关的快递商品订单仍暴露收件人姓名、
  门牌地址和 user_id。
"""
import pytest
from fastapi import HTTPException

from server import auth, commerce, db, management

PASSWORD = "Test-password-2026"


@pytest.fixture
def mall(tmp_path, monkeypatch):
    monkeypatch.setenv("MALL_ENV", "development")
    monkeypatch.setenv("MALL_DB", str(tmp_path / "r2.sqlite3"))
    monkeypatch.setenv("MALL_MEDIA_ROOT", str(tmp_path / "media"))
    db.close_local()
    db.init_db()
    hashed = auth.password_hash(PASSWORD)
    with db.transaction() as conn:
        conn.execute("INSERT INTO cities VALUES('c1','A市',1)")
        conn.execute("INSERT INTO communities VALUES('cm1','c1','一号小区',29.1,110.4,1)")
        conn.execute("INSERT INTO merchants(id,name,city_id,status) VALUES('m1','商家','c1','approved')")
        conn.execute("INSERT INTO stores(id,name,city_id,community_id) VALUES('s1','门店','c1','cm1')")
        admin = auth.create_user(conn, username="r2_admin", password=None, name="管理员", role="admin", city_id="c1", password_hash_value=hashed)
        merchant = auth.create_user(conn, username="r2_merchant", password=None, name="商家", role="merchant", city_id="c1", merchant_id="m1", password_hash_value=hashed)
        store = auth.create_user(conn, username="r2_store", password=None, name="店长", role="store", city_id="c1", store_id="s1", password_hash_value=hashed)
        conn.execute("UPDATE users SET tier=0 WHERE id=?", (store["id"],))  # 门店账号同时是推荐人
        buyer = auth.create_user(conn, username="r2_buyer", password=None, name="消费者", role="user", city_id="c1", referrer_id=store["id"], password_hash_value=hashed)
        conn.execute("INSERT INTO addresses(id,user_id,name,phone,city_id,community_id,detail,latitude,longitude,is_default) "
                     "VALUES('ad1',?,'张三','13912345678','c1','cm1','幸福路8号3栋1单元502',29.11,110.41,1)", (buyer["id"],))
        for pid, kind, cents in (("p1", "goods", 10000), ("w1", "water", 1600)):
            conn.execute("INSERT INTO products(id,name,category,city_id,merchant_id,kind,price_cents,stock,status,images,created_at,updated_at) "
                         "VALUES(?,?,?,'c1','m1',?,?,100,'approved','[]',0,0)", (pid, pid, "特产", kind, cents))

    def load(user_id):
        with db.reading() as conn:
            return auth.public_user(conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone(), conn)

    yield {name: load(value["id"]) for name, value in (("admin", admin), ("merchant", merchant), ("store", store), ("buyer", buyer))}
    db.close_local()


def _completed_goods_order(users):
    with db.transaction() as conn:
        order = commerce.create_orders(conn, users["buyer"], {"items": [{"product_id": "p1", "quantity": 1}], "address_id": "ad1", "idempotency_key": "r2-goods-0001"})["orders"][0]
    with db.transaction() as conn:
        commerce.mark_paid(conn, order["id"], "sandbox:" + order["id"], provider="sandbox", amount_cents=order["total_cents"])
    management.ship(order["id"], {"carrier_code": "sf", "tracking_no": "SF1234567"}, user=users["merchant"])
    with db.transaction() as conn:
        commerce.receive(conn, users["buyer"], order["id"])
    return order


def test_store_withdrawal_drawing_on_referral_commission_can_be_paid_out(mall):
    _completed_goods_order(mall)
    with db.reading() as conn:
        summary = commerce.finance_summary(conn, mall["store"])
    # 10000 分订单：门店 6% = 600，推荐（门店账号本人）9% = 900
    assert summary["available_cents"] == 1500
    with db.transaction() as conn:
        withdrawal = commerce.withdraw(conn, mall["store"], {"amount_cents": 1500, "idempotency_key": "r2-withdraw-0001"})
    decided = management.withdrawal_decision(withdrawal["id"], {"approve": True, "note": "核对通过"}, user=mall["admin"])["data"]
    assert decided["status"] == "approved"
    with db.transaction() as conn:
        conn.execute("INSERT INTO media VALUES('proof1',?,'license','image/png','/nonexistent',1,NULL,0)", (mall["admin"]["id"],))
    paid = management.withdrawal_manual_payment(withdrawal["id"], {"confirm_manual": True, "reference": "BANK-R2-0001", "proof_media_id": "proof1", "note": "线下转账已核对"}, user=mall["admin"])["data"]
    assert paid["status"] == "paid"
    with db.reading() as conn:
        assert conn.execute("SELECT COALESCE(SUM(amount_cents),0) FROM ledgers").fetchone()[0] == 0
        store_left = conn.execute("SELECT COALESCE(SUM(amount_cents),0) FROM ledgers WHERE owner_type='store' AND owner_id='s1'").fetchone()[0]
        referral_left = conn.execute("SELECT COALESCE(SUM(amount_cents),0) FROM ledgers WHERE owner_type='referral' AND owner_id=?", (mall["store"]["id"],)).fetchone()[0]
        assert (store_left, referral_left) == (0, 0)
        assert commerce.finance_summary(conn, mall["store"])["paid_out_cents"] == 1500


def test_store_orders_hide_courier_order_details_but_keep_community_handover(mall):
    with db.transaction() as conn:
        goods = commerce.create_orders(conn, mall["buyer"], {"items": [{"product_id": "p1", "quantity": 1}], "address_id": "ad1", "idempotency_key": "r2-goods-0002"})["orders"][0]
        water = commerce.create_orders(conn, mall["buyer"], {"items": [{"product_id": "w1", "quantity": 2}], "address_id": "ad1", "idempotency_key": "r2-water-0002"}, kind="water")["orders"][0]
    with db.transaction() as conn:
        conn.execute("UPDATE orders SET status='shipped',carrier_code='sf',tracking_no='SF1234567',paid_at=1,paid_cents=total_cents WHERE id=?", (goods["id"],))
    items = {o["id"]: o for o in management.store_orders(status="", page=1, page_size=50, user=mall["store"])["data"]["items"]}
    courier = items[goods["id"]]
    assert courier["user_id"] is None
    assert set(courier["address"]) == {"name", "city_id", "community_id", "phone_masked"}
    assert courier["address"]["name"] == "张*" and courier["address"]["phone_masked"] == "139****5678"
    community = items[water["id"]]
    assert community["address"]["detail"] == "幸福路8号3栋1单元502"
    assert community["address"]["latitude"] == 29.11 and "phone" not in community["address"]
    assert community["user_id"] == mall["buyer"]["id"]


def test_referral_withdrawal_debits_balance_and_balances_ledger(mall):
    owner = mall["buyer"]
    owner["tier"] = 0
    with db.transaction() as conn:
        commerce.entries(conn, "test-credit", None, [
            ("referral", owner["id"], 1500), ("external", "test-bank", -1500)
        ], "test-credit")
        withdrawal = commerce.withdraw(conn, owner, {"amount_cents": 1200, "idempotency_key": "r2-referral-withdraw"})
    with pytest.raises(HTTPException) as error:
        management.withdrawal_decision(withdrawal["id"], {}, user=mall["admin"])
    assert error.value.status_code == 400
    management.withdrawal_decision(withdrawal["id"], {"approve": True}, user=mall["admin"])
    with db.transaction() as conn:
        paid = commerce.mark_withdrawal_paid(conn, withdrawal["id"], "test-bank-payout")
        assert paid["status"] == "paid"
        assert commerce.finance_summary(conn, owner)["available_cents"] == 300
        assert conn.execute("SELECT COALESCE(SUM(amount_cents),0) FROM ledgers").fetchone()[0] == 0
