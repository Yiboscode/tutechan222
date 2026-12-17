"""Printed paper water tickets: batch generation, printing, one-time scan redemption, scope and voiding.

Calls the service functions directly against an isolated SQLite database.
"""
import pytest
from fastapi import HTTPException

PASSWORD = "Seed-password-2026"


def text(response):
    body = response.body
    return body.decode() if isinstance(body, bytes) else body


def expect_error(want, fn, *args, **kwargs):
    with pytest.raises(HTTPException) as caught:
        fn(*args, **kwargs)
    assert caught.value.detail["code"] == want, caught.value.detail
    return caught.value.detail


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MALL_ENV", "development")
    monkeypatch.setenv("MALL_DB", str(tmp_path / "mall.sqlite3"))
    monkeypatch.setenv("MALL_MEDIA_ROOT", str(tmp_path / "media"))
    monkeypatch.setenv("MALL_SEED_PASSWORD", PASSWORD)
    monkeypatch.setenv("MALL_PUBLIC_BASE_URL", "https://mall.example.com")
    monkeypatch.delenv("WECHATPAY_APP_ID", raising=False)
    monkeypatch.delenv("WECHAT_MINIAPP_SECRET", raising=False)
    from server import auth, db, seed
    db.close_local()
    info = seed.seed()

    def user(username):
        with db.reading() as conn:
            return auth.public_user(conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone(), conn)
    yield info, user
    db.close_local()


def test_paper_tickets_print_scan_once_and_void(env):
    pytest.importorskip("qrcode")
    from server import admin, auth, db, main, paper_tickets as pt, promotion
    info, user = env
    admin_u, rider, store_u, customer = (user(x) for x in ("demo_admin", "demo_rider", "demo_store", "demo_user"))
    water_pid, goods_pid = info["product_ids"][2], info["product_ids"][0]
    store_id = store_u["store_id"]

    # A second store in another community of the same city, and a rider in another city.
    with db.transaction() as conn:
        other_city, other_com = db.uid("city_"), db.uid("com_")
        conn.execute("INSERT INTO cities VALUES(?,?,1)", (other_city, "外地"))
        conn.execute("INSERT INTO communities VALUES(?,?,?,?,?,1)", (other_com, info["city_id"], "第二社区", 29.1, 110.4))
        auth.create_user(conn, username="far_rider", password="Rider-password-2026", name="外地送水员", role="rider", city_id=other_city)
    admin.create_store({"name": "第二门店", "city_id": info["city_id"], "community_id": other_com, "username": "store_two",
                        "password": "Store-password-2026"}, user=admin_u)
    store_two, far_rider = user("store_two"), user("far_rider")
    # A store name containing markup must be escaped on the print page.
    with db.transaction() as conn:
        conn.execute("UPDATE stores SET name=? WHERE id=?", ("<b>示例门店</b>", store_id))

    options = pt.options(user=admin_u)["data"]
    assert water_pid in {x["id"] for x in options["products"]} and goods_pid not in {x["id"] for x in options["products"]}
    assert options["qrcode"]["source"] == "link" and options["qrcode"]["printable"]

    expect_error("PAPER_TICKET_PRODUCT", pt.create_batch, {"store_id": store_id, "product_id": goods_pid, "quantity": 2}, user=admin_u)
    expect_error("VALIDATION", pt.create_batch, {"store_id": store_id, "product_id": water_pid, "quantity": 501}, user=admin_u)
    expect_error("FORBIDDEN", pt.create_batch, {"store_id": store_id, "product_id": water_pid, "quantity": 2}, user=store_u)

    batch = pt.create_batch({"store_id": store_id, "product_id": water_pid, "quantity": 3, "hotline": "0744-0000000"}, user=admin_u)["data"]
    assert (batch["first_serial"], batch["last_serial"], batch["issued_count"]) == ("TY00000001", "TY00000003", 3)
    second = pt.create_batch({"store_id": store_id, "product_id": water_pid, "quantity": 2}, user=admin_u)["data"]
    assert second["first_serial"] == "TY00000004", "serials continue across batches"

    with db.reading() as conn:
        tickets = [dict(x) for x in conn.execute("SELECT * FROM paper_tickets WHERE batch_id=? ORDER BY seq", (batch["id"],))]
    codes = [t["code"] for t in tickets]
    assert len(set(codes)) == 3 and all(promotion.CODE_PATTERN.fullmatch(c) and c[0].isalnum() for c in codes)

    # Print page: escaped text, nonce-only script, one QR image per unused ticket.
    page = pt.print_batch(batch["id"], layout="ticket", user=admin_u)
    content = text(page)
    assert "TY00000001" in content and "TY00000003" in content and "&lt;b&gt;示例门店&lt;/b&gt;" in content and "<b>示例门店" not in content
    assert content.count('/qr" alt=') == 3 and "script-src 'nonce-" in page.headers["Content-Security-Policy"]
    labels = pt.print_batch(batch["id"], layout="label", user=admin_u)
    assert text(labels).count('class="label"') == 3
    image = pt.ticket_qr(tickets[0]["id"], user=admin_u)
    assert image.media_type == "image/png"
    assert "纸质水票" in text(promotion.qr_landing("t", codes[0]))

    # Scanning: rider of the same city redeems once; repeats are reported, never double counted.
    preview = pt.lookup(code=codes[0], user=rider)["data"]
    assert preview["can_redeem"] and preview["ticket"]["serial"] == "TY00000001"
    done = pt.redeem({"code": codes[0]}, user=rider)["data"]
    assert done["already"] is False and done["ticket"]["status"] == "redeemed" and done["ticket"]["redeemed_by_role"] == "rider"
    assert pt.redeem({"code": codes[0]}, user=rider)["data"]["already"] is True
    detail = expect_error("PAPER_TICKET_USED", pt.redeem, {"code": codes[0]}, user=store_u)
    assert "送水员" in detail["message"]
    # 2026-11-27: administrators no longer redeem tickets, by code or by serial.
    expect_error("FORBIDDEN", pt.redeem, {"code": codes[1]}, user=admin_u)
    expect_error("FORBIDDEN", pt.lookup, code=codes[1], user=admin_u)
    assert pt.lookup(code=codes[0], user=store_u)["data"]["can_redeem"] is False

    expect_error("FORBIDDEN", pt.redeem, {"code": codes[1]}, user=customer)
    expect_error("PAPER_TICKET_STORE", pt.redeem, {"code": codes[1]}, user=store_two)
    expect_error("PAPER_TICKET_CITY", pt.redeem, {"code": codes[1]}, user=far_rider)
    expect_error("PAPER_TICKET_STORE", pt.lookup, code=codes[0], user=store_two)
    expect_error("PAPER_TICKET_CITY", pt.lookup, code=codes[0], user=far_rider)
    expect_error("PAPER_TICKET_NOT_FOUND", pt.redeem, {"code": "NotARealCode123"}, user=rider)
    expect_error("PAPER_TICKET_CODE", pt.redeem, {"code": None}, user=rider)
    # Serials are printed in plain text and guessable: nobody redeems by serial any more.
    expect_error("UNKNOWN_FIELDS", pt.redeem, {"code": codes[1], "serial": "TY00000002"}, user=rider)
    expect_error("UNKNOWN_FIELDS", pt.redeem, {"serial": "TY00000002"}, user=store_u)
    assert pt.redeem({"code": codes[1], "note": "送达"}, user=rider)["data"]["ticket"]["status"] == "redeemed"
    assert pt.redeem({"code": codes[2]}, user=store_u)["data"]["ticket"]["redeemed_by_role"] == "store"

    # Voiding.
    fourth = pt.list_tickets(batch_id=second["id"], status="", q="", page=1, page_size=50, user=admin_u)["data"]["items"][0]
    expect_error("PAPER_TICKET_USED", pt.void_ticket, tickets[0]["id"], {"reason": "测试作废"}, user=admin_u)
    assert pt.void_ticket(fourth["id"], {"reason": "客户遗失"}, user=admin_u)["data"]["status"] == "void"
    with db.reading() as conn:
        fourth_code = conn.execute("SELECT code FROM paper_tickets WHERE id=?", (fourth["id"],)).fetchone()[0]
    assert "客户遗失" in expect_error("PAPER_TICKET_VOID", pt.redeem, {"code": fourth_code}, user=rider)["message"]
    assert pt.void_batch(second["id"], {"reason": "整批回收"}, user=admin_u)["data"]["voided"] == 1

    # Listing, counts, CSV export and print page after use.
    batches = pt.list_batches(store_id="", page=1, page_size=20, user=admin_u)["data"]["items"]
    first = next(b for b in batches if b["id"] == batch["id"])
    assert (first["redeemed_count"], first["void_count"], first["issued_count"]) == (3, 0, 0)
    found = pt.list_tickets(batch_id="", status="", q="TY00000002", page=1, page_size=50, user=admin_u)["data"]
    assert found["total"] == 1 and found["items"][0]["redeem_note"] == "送达"
    expect_error("PAPER_TICKET_SERIAL", pt.list_tickets, batch_id="", status="", q="12", page=1, page_size=50, user=admin_u)
    csv_text = text(pt.export_batch(batch["id"], user=admin_u))
    assert csv_text.count("\n") == 4 and "https://mall.example.com/mall-api/qr/t/" + codes[0] in csv_text
    reprint = pt.print_batch(batch["id"], layout="ticket", user=admin_u)
    reprint_text = text(reprint)
    assert "没有未使用的水票" in reprint_text and "此前已打开打印页 2 次" in reprint_text

    with db.reading() as conn:
        actions = {x[0] for x in conn.execute("SELECT action FROM audit WHERE action LIKE 'paper_ticket.%'")}
    assert actions == {"paper_ticket.batch_create", "paper_ticket.print", "paper_ticket.redeem", "paper_ticket.void", "paper_ticket.batch_void"}
    # Paper tickets never touch the ledger or online water progress.
    with db.reading() as conn:
        assert conn.execute("SELECT count(*) FROM ledgers").fetchone()[0] == 0


def test_trial_mini_program_codes_are_flagged_not_printable(env, monkeypatch):
    from server import paper_tickets as pt
    monkeypatch.setenv("WECHATPAY_APP_ID", "wx-test")
    monkeypatch.setenv("WECHAT_MINIAPP_SECRET", "secret-test")
    monkeypatch.setenv("WECHAT_WXACODE_ENV", "trial")
    status = pt.qr_status()
    assert status["source"] == "wxacode" and not status["printable"] and "体验" in status["warning"]
    monkeypatch.setenv("WECHAT_WXACODE_ENV", "release")
    assert pt.qr_status()["printable"]
