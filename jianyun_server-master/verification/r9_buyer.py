"""H5 buyer acceptance using only the local test JAR, temporary MySQL and simulated payment."""

import hashlib
import json
import os
from io import BytesIO
from urllib.parse import parse_qs, unquote, urlsplit

import mobile
import zxingcpp
from PIL import Image
from application import ROOT, application
from business import goods, make_water
from mobile import (
    ASSETS,
    HUB,
    PROFILE,
    button,
    capture,
    confirm,
    handset,
    hit,
    member_shop,
    order_card,
    signed_in,
    visible,
)
from playwright.sync_api import expect, sync_playwright

BUYER = "demo_user"
NEIGHBOR = "r9_neighbor"
TEA = "张家界莓茶 · 春芽"
HONEY = "武陵山百花蜜 · 500g"
DETAIL = "模拟街道 99 号 · 二栋 303"
ADDRESS = {"name": "模拟收件人", "phone": "13800000009", "detail": DETAIL}
STOCK = "SELECT stock FROM products WHERE id=%s"
HOME = "/pages/liyun-shop/home"
CATALOG = "/pages/liyun-shop/catalog"
SEARCH = "/pages/liyun-shop/flow/search"
CUSTOMER = "/pages/liyun-work/customer"
MEMBERSHIP = "/pages/liyun-account/membership"
TICKETS = "/pages/liyun-water/tickets"
SUPPORT = "/pages/liyun-services/support"
PROMOTION = "/pages/liyun-account/extra/promotion?type=company"


def mutation(page, api, path, method="POST"):
    return page.expect_response(
        lambda r: (
            r.url == api.origin + "/mall-api" + path
            and r.request.method == method
            and r.status == 200
        )
    )


def cart_tab(page):
    return page.locator(".market .tabs .tab:visible").filter(has_text="购物车")


def offer(page, name):
    return page.locator(".market .offer:visible").filter(has_text=name)


def add_address(page, api):
    [original] = api.call("/addresses", BUYER)["items"]
    page.goto(api.origin + PROFILE, wait_until="networkidle")
    hit(page, "收货地址")
    sheet = page.locator(".drawer:visible")
    expect(sheet).to_contain_text(original["detail"])
    button(page, "新增地址")
    button(page, "保存并选用")
    visible(page, "请完整填写收货信息")
    assert api.call("/addresses", BUYER)["items"] == [original]
    fields = sheet.locator("input:visible")
    expect(fields).to_have_count(3)
    for index, value in enumerate(ADDRESS.values()):
        fields.nth(index).fill(value)
    with mutation(page, api, "/addresses") as response:
        button(page, "保存并选用")
    saved = response.value.json()["data"]
    expect(page.locator(".market .destination")).to_contain_text(DETAIL)
    assert saved["id"] != original["id"] and not saved["is_default"]
    rows = api.call("/addresses", BUYER)["items"]
    assert len(rows) == 2 and original in rows and saved in rows
    assert all(saved[key] == value for key, value in ADDRESS.items())
    assert (
        saved["city_id"] == api.city
        and saved["community_id"] == original["community_id"]
    )
    api.passed(
        "Profile -> address form rejects incomplete input, saves and selects a second address without changing the default"
    )
    return saved


def prepare_cart(page, api):
    with page.expect_response(
        lambda r: r.url.startswith(api.origin + "/mall-api/catalog/products?")
    ) as results:
        hit(page, "特产")
    products = {row["id"]: row for row in results.value.json()["data"]["items"]}
    for sku, title in ((api.goods, TEA), (api.other, HONEY)):
        product = products[sku]
        assert (
            product["name"] == title
            and product["stock"] > 2
            and product["price_cents"] > 0
        )
        row = offer(page, title)
        expect(row).to_contain_text("余 " + str(product["stock"]) + " 件")
        image = row.locator(".picture img")
        assert (
            image.evaluate(
                "async img => {await img.decode(); return img.naturalWidth > 0 && img.src}",
                timeout=10000,
            )
            == api.origin + product["images"][0]["url"]
        )
        if sku == api.goods:
            row.get_by_text("＋", exact=True).click()
            expect(row.locator(".num")).to_have_text("2")
        with mutation(page, api, "/cart/items"):
            row.get_by_text("加购", exact=True).click()
        expect(cart_tab(page)).to_contain_text("1" if sku == api.goods else "2")
    cart_tab(page).click()
    visible(page, "共 2 种商品")
    offer(page, HONEY).get_by_text("移除").click()
    expect(page.locator("uni-modal")).to_contain_text(HONEY)
    with mutation(page, api, "/cart/items/" + api.other, "DELETE"):
        confirm(page)
    expect(offer(page, HONEY)).to_have_count(0)
    [remaining] = api.call("/cart", BUYER)["items"]
    assert remaining["id"] == api.goods and remaining["quantity"] == 2
    hit(page, "特产")
    with mutation(page, api, "/cart/items"):
        offer(page, HONEY).get_by_text("加购").click()
    expect(cart_tab(page)).to_contain_text("2")
    api.passed(
        "Two backend products and decoded media, quantity selection, removal confirmation and re-add"
    )
    return products


def recover_cart(page, api, hold, full_stock):
    member_shop(page)
    cart_tab(page).click()
    visible(page, "共 2 种商品")
    tea = offer(page, TEA)
    expect(tea.locator(".num")).to_have_text("2")
    expect(tea).to_contain_text("库存不足")
    button(page, "去结算")
    visible(page, "购买数量超过库存")
    assert api.call("/orders", BUYER)["total"] == 0
    with mutation(page, api, "/cart/items/" + api.goods, "PATCH"):
        tea.get_by_text("−", exact=True).click()
    expect(tea.locator(".num")).to_have_text("1")
    expect(tea).not_to_contain_text("库存不足")
    api.call("/orders/" + hold + "/cancel", NEIGHBOR, {})
    hit(page, "刷新")
    expect(tea).to_contain_text(f"余 {full_stock} 件")
    with mutation(page, api, "/cart/items/" + api.goods, "PATCH"):
        tea.get_by_text("＋", exact=True).click()
    expect(tea.locator(".num")).to_have_text("2")
    destination = page.locator(".market .destination")
    expect(destination).not_to_contain_text(DETAIL)
    destination.click()
    page.locator(".drawer .pair").filter(has_text=DETAIL).click()
    expect(destination).to_contain_text(DETAIL)
    cart = api.call("/cart", BUYER)
    assert {i["id"]: i["quantity"] for i in cart["items"]} == {
        api.goods: 2,
        api.other: 1,
    }
    assert not api.call("/cart", NEIGHBOR)["items"]
    api.passed(
        "New browser session restores cart, blocks checkout during a competing reservation and recovers after release"
    )


def checkout(page, api, address, products):
    with mutation(page, api, "/orders/settlement?kind=goods") as quote:
        button(page, "去结算")
    sheet = page.locator(".drawer:visible")
    for text in (
        DETAIL,
        "合计 3 件 · 2 笔订单",
        "将按商家拆单，提交后请分别付款。",
        "¥264.00",
    ):
        expect(sheet).to_contain_text(text)
    expect(sheet.locator(".badge")).to_have_count(2)
    assert api.call("/orders", BUYER)["total"] == 0
    capture(page, "split-preview")
    with mutation(page, api, "/orders") as response:
        button(page, "提交订单")
    sent = response.value.request.post_data_json
    assert sent["address_id"] == address["id"] and sent["from_cart"] is True
    assert sent["quote_hash"] == quote.value.json()["data"]["quote_hash"]
    created = response.value.json()["data"]
    assert len(created["orders"]) == 2 and created["total_cents"] == 26400
    assert not api.call("/cart", BUYER)["items"]
    orders = {}
    for row in created["orders"]:
        order = api.call("/orders/" + row["id"], BUYER)
        [line] = order["items"]
        sku = line["product_id"]
        product = products[sku]
        quantity = 2 if sku == api.goods else 1
        assert (
            order["checkout_id"] == created["checkout_id"]
            and order["status"] == "pending_payment"
        )
        assert (
            order["merchant_id"] == product["merchant_id"]
            and line["quantity"] == quantity
        )
        assert order["total_cents"] == quantity * product["price_cents"]
        assert (
            order["address"]["id"] == address["id"]
            and order["address"]["detail"] == DETAIL
        )
        assert api.scalar(STOCK, (sku,)) == product["stock"] - quantity
        expect(order_card(page, api, order["id"])).to_contain_text("待付款")
        orders[sku] = order["id"]
    assert products[api.goods]["merchant_id"] != products[api.other]["merchant_id"]
    api.passed(
        "One quoted cart produces two merchant orders with the selected address, correct item totals and reserved stock"
    )
    return orders[api.goods], orders[api.other]


def finish_orders(page, api, tea, honey, products):
    cancelled = order_card(page, api, honey)
    pending = order_card(page, api, tea)
    cancelled.get_by_text("取消订单", exact=True).click()
    with mutation(page, api, "/orders/" + honey + "/cancel"):
        confirm(page)
    expect(cancelled).to_contain_text("已取消")
    expect(cancelled.get_by_text("去付款")).to_have_count(0)
    expect(pending).to_contain_text("待付款")
    assert api.scalar(STOCK, (api.other,)) == products[api.other]["stock"]
    assert api.scalar(STOCK, (api.goods,)) == products[api.goods]["stock"] - 2
    pending.get_by_text("去付款", exact=True).click()
    expect(page.locator(".drawer:visible")).to_contain_text("¥136.00")
    visible(page, "模拟付款不会扣款")
    expect(page.get_by_text("微信支付")).to_have_count(0)
    button(page, "支付宝（模拟）")
    with mutation(page, api, "/orders/" + tea + "/payment/alipay/confirm"):
        confirm(page)
    expect(pending).to_contain_text("待发货")
    assert api.call("/orders/" + tea, BUYER)["paid_cents"] == 13600
    assert api.call("/orders/" + honey, BUYER)["paid_cents"] == 0
    api.passed(
        "Cancel one order and restore only its stock, then separately pay the other through the local simulator"
    )

    api.call(
        "/merchant/orders/" + tea + "/ship",
        "demo_merchant",
        {"carrier_code": "ems", "tracking_no": "R9TEST123456"},
    )
    hit(page, "刷新订单")
    expect(pending).to_contain_text("R9TEST123456")
    pending.get_by_text("确认收货", exact=True).click()
    confirm(page)
    pending.get_by_text("评价订单", exact=True).click()
    sheet = page.locator(".drawer:visible")
    stars = sheet.locator(".line.gap > uni-view")
    expect(stars).to_have_count(5)
    stars.nth(3).click()
    comment = "模拟验收，包装完整，按时收货"
    sheet.locator("textarea:visible").fill(comment)
    with mutation(page, api, "/orders/" + tea + "/review"):
        button(page, "提交评价")
    expect(pending).to_contain_text("已评价 · 4 星")
    page.reload(wait_until="networkidle")
    hit(page, "订单")
    expect(pending).to_contain_text("已评价 · 4 星")
    expect(pending.get_by_text("评价订单", exact=True)).to_have_count(0)
    expect(cancelled).to_contain_text("已取消")
    assert api.call("/orders/" + tea, BUYER)["status"] == "completed"
    assert api.call("/orders/" + honey, BUYER)["status"] == "cancelled"
    capture(page, "completed-and-cancelled")
    api.passed(
        "Merchant shipment, buyer confirmation, four-star review and persisted status after reload"
    )

    [review] = api.call("/merchant/reviews", "demo_merchant")["items"]
    assert (
        review["order_id"] == tea
        and review["rating"] == 4
        and review["content"] == comment
    )
    assert review["product_names"] == [TEA]
    api.login("demo_merchant_2")
    assert not api.call("/merchant/reviews", "demo_merchant_2")["items"]
    api.passed(
        "Only the reviewed merchant sees the matching order, rating, review text and product"
    )
    [public] = api.call("/catalog/products/" + api.goods)["reviews"]
    assert public["rating"] == 4 and public["content"] == comment
    assert not api.call("/catalog/products/" + api.other)["reviews"]
    api.passed("Catalog detail publishes the review only on the purchased product")
    return comment


def catalog_response(page, api, keyword):
    def matches(response):
        url = urlsplit(response.url)
        query = parse_qs(url.query, keep_blank_values=True)
        return (
            response.url.startswith(api.origin + "/mall-api/catalog/products?")
            and query.get("q") == [keyword]
            and response.request.method == "GET"
            and response.status == 200
        )

    return page.expect_response(matches)


def decoded_image(locator, expected):
    expect(locator).to_be_visible()
    assert locator.evaluate(
        "async img => {await img.decode(); return img.naturalWidth > 0 && img.src}"
    ) == expected


def guest_search(page, api):
    page.goto(api.origin + HUB, wait_until="networkidle")
    if page.get_by_text("登录同站业务后台", exact=True).count():
        hit(page, "登录同站业务后台")
    visible(page, "岗位账号登录")
    with catalog_response(page, api, "") as featured:
        page.goto(api.origin + HOME, wait_until="networkidle")
    cards = page.locator(".online-picks .featured-card:visible")
    expect(cards).to_have_count(2)
    assert {p["id"] for p in featured.value.json()["data"]["items"]} == {api.goods, api.other}
    expect(cards.filter(has_text=TEA)).to_have_count(1)
    expect(cards.filter(has_text=HONEY)).to_have_count(1)
    page.locator(".online-picks .more-picks").click()
    panel = page.locator(".ly-catalog .catalog-panel:visible")
    expect(panel.locator(".ly-product-card")).to_have_count(2)
    assert urlsplit(page.url).path == CATALOG
    expect(panel.locator(".catalog-login")).to_be_visible()
    panel.locator(".search-pill").click()
    search = page.locator(".search-field input:visible")
    expect(search).to_be_visible()
    assert urlsplit(page.url).path == SEARCH
    keyword = "莓茶"
    search.fill(keyword)
    with catalog_response(page, api, keyword) as results:
        page.locator(".search-action:visible").click()
    assert [item["id"] for item in results.value.json()["data"]["items"]] == [api.goods]
    tea = page.locator(".catalog-results .ly-product-card:visible")
    expect(tea).to_have_count(1)
    expect(tea).to_contain_text(TEA)
    expect(tea).not_to_contain_text(HONEY)
    capture(page, "guest-search")
    api.passed("Guest storefront, catalog and search read the same two products and filter them by name")
    tea.click()
    visible(page, "岗位账号登录")
    assert urlsplit(page.url).path == HUB
    params = parse_qs(urlsplit(page.url).query)
    assert params["go"] == ["customer"] and params["tab"] == ["goods"]
    assert params["productId"] == [api.goods]
    # The H5 router encodes the navigation URL and runs decodedQuery on the
    # parsed route before onLoad. The actual API request below must match exactly.
    assert [unquote(value, errors="strict") for value in params["query"]] == [keyword]
    return keyword


def login_to_product(page, api, keyword, comment):
    fields = page.locator(".work input:visible")
    fields.nth(0).fill(BUYER)
    fields.nth(1).fill(api.password)
    with catalog_response(page, api, keyword) as search, mutation(
        page, api, "/catalog/products/" + api.goods, "GET"
    ) as detail:
        hit(page, "登录工作台")
    assert [row["id"] for row in search.value.json()["data"]["items"]] == [api.goods]
    row = detail.value.json()["data"]
    assert row["id"] == api.goods and row["name"] == TEA
    sheet = page.locator(".drawer:visible")
    expect(sheet).to_contain_text(TEA)
    assert urlsplit(page.url).path == CUSTOMER
    expect(page.locator(".market .search input")).to_have_value(keyword)
    expect(offer(page, HONEY)).to_have_count(0)
    decoded_image(sheet.locator(".detail-photo img").first, api.origin + row["images"][0]["url"])
    expect(sheet.locator(".product-review")).to_have_count(1)
    expect(sheet.locator(".review-score")).to_have_text("4 分")
    expect(sheet.locator(".product-review")).to_contain_text(comment)
    capture(page, "member-product-review")
    api.passed("Login preserves the search and product ID, opens the decoded product image and displays the buyer's review")

    assert not api.call("/cart", BUYER)["items"]
    sheet.get_by_text("＋", exact=True).click()
    expect(sheet.locator(".num")).to_have_text("2")
    with mutation(page, api, "/cart/items") as added:
        button(page, "加入购物车")
    assert added.value.request.post_data_json == {"product_id": api.goods, "quantity": 2}
    button(page, "查看购物车")
    expect(offer(page, TEA).locator(".num")).to_have_text("2")
    [line] = api.call("/cart", BUYER)["items"]
    assert line["product_id"] == api.goods and line["quantity"] == 2
    offer(page, TEA).get_by_text("移除").click()
    with mutation(page, api, "/cart/items/" + api.goods, "DELETE"):
        confirm(page)
    visible(page, "购物车还是空的")
    assert not api.call("/cart", BUYER)["items"]
    assert api.call("/orders", BUYER)["total"] == 2
    api.passed("Adding two units from product details updates the server cart, removing them leaves both past orders untouched")


def member_categories(page, api):
    page.goto(api.origin + CATALOG, wait_until="networkidle")
    panel = page.locator(".ly-catalog .catalog-panel:visible")
    cards = panel.locator(".ly-product-card")
    expect(cards).to_have_count(3)
    water = api.call("/catalog/products/" + api.water)["name"]
    expect(cards.filter(has_text=water)).to_have_count(1)
    panel.locator(".catalog-trigger").click()
    with catalog_response(page, api, ""):
        page.locator(".live-categories .category-child:visible").filter(has_text="土特产").click()
    expect(cards).to_have_count(2)
    expect(cards.filter(has_text=water)).to_have_count(0)
    with mutation(page, api, "/catalog/products/" + api.other, "GET") as detail:
        cards.filter(has_text=HONEY).click()
    row = detail.value.json()["data"]
    assert row["id"] == api.other and not row["reviews"]
    sheet = page.locator(".drawer:visible")
    expect(sheet).to_contain_text(HONEY)
    expect(sheet).to_contain_text("暂无评价")
    expect(sheet.locator(".product-review")).to_have_count(0)
    decoded_image(sheet.locator(".detail-photo img").first, api.origin + row["images"][0]["url"])
    api.passed("Signed-in categories separate water from specialties and the unreviewed product shows its own image and empty reviews")

    page.goto(api.origin + CATALOG, wait_until="networkidle")
    expect(cards).to_have_count(3)
    panel.locator(".catalog-trigger").click()
    page.locator(".live-categories .category-child:visible").filter(has_text="社区订水").click()
    expect(cards).to_have_count(1)
    expect(cards).to_contain_text(water)
    cards.click()
    expect(page.locator(".market .offer").first).to_contain_text(water)
    target = parse_qs(urlsplit(page.url).query)
    assert target["tab"] == ["water"] and target["productId"] == [api.water]
    api.passed("Water category carries the selected server product into the buyer's available delivery list")


def member_totals(page, api):
    person = api.call("/work/me", BUYER)
    every = api.call("/bootstrap", BUYER)["config"]["water_gift_every"]
    water = api.call("/water", BUYER)
    progress = water["progress"]
    live = page.locator(".member-live:visible")
    expect(live.locator(".tier-name")).to_have_text(person["name"])
    current = progress["paid_completed_quantity"] % every
    expect(live.locator(".tier-bottom")).to_contain_text(f"本轮 {current} / {every} 桶")
    for label, count in (
        ("可用水票", water["tickets"]["total"]),
        ("可兑赠水", progress["available_gifts"]),
        ("已兑赠水", progress["claimed_gifts"]),
    ):
        stat = live.locator(".member-stat").filter(has_text=label)
        expect(stat.locator(".item-title")).to_have_text(f"{count} 桶")
    return every, water


def member_water(page, api):
    page.goto(api.origin + MEMBERSHIP, wait_until="networkidle")
    every, before = member_totals(page, api)
    assert before["tickets"]["total"] == before["progress"]["paid_completed_quantity"] == 0
    visible(page, "暂无可用水票或赠水")
    order = make_water(api, "r9-ticket-benefits", every + 3, "tickets")
    api.call("/orders/" + order + "/sandbox-pay", BUYER, {})
    holder = api.call("/water/tickets/holder-code", BUYER)["code"]
    api.call("/staff/water-tickets/redeem", "demo_store", {
        "code": holder, "quantity": every + 1, "idempotency_key": "r9-ticket-used",
    })
    with mutation(page, api, "/water", "GET"):
        hit(page, "刷新权益")
    _, active = member_totals(page, api)
    assert active["tickets"]["total"] == 2
    assert active["progress"]["paid_completed_quantity"] == every + 1
    assert active["progress"]["available_gifts"] == 1
    capture(page, "member-water")
    button(page, "查看水票")
    expect(page.locator(".market .hero .headline")).to_have_text("2 桶")
    visible(page, "出示核销码")
    api.passed("Membership shows actual remaining tickets, progress and a gift after a paid ticket purchase and store redemption")

    page.goto(api.origin + MEMBERSHIP, wait_until="networkidle")
    button(page, "去兑换")
    visible(page, "可兑换赠水 1 桶")
    button(page, "兑换一桶")
    expect(page.locator("uni-modal")).to_contain_text("兑换赠水")
    with mutation(page, api, "/water/redeem") as redeemed:
        confirm(page)
    gift = redeemed.value.json()["data"]
    assert gift["kind"] == "gift" and gift["total_cents"] == 0
    order_card(page, api, gift["id"])
    page.goto(api.origin + MEMBERSHIP, wait_until="networkidle")
    _, after = member_totals(page, api)
    assert after["tickets"]["total"] == 2
    assert after["progress"]["available_gifts"] == 0 and after["progress"]["claimed_gifts"] == 1
    expect(page.get_by_text("去兑换", exact=True)).to_have_count(0)
    api.passed("Redeeming one gift creates a zero-cost order and updates the member balance without consuming tickets")


def water_plans(page, api):
    count = api.call("/orders", BUYER)["total"]
    [product] = api.call("/water", BUYER)["products"]
    writes = []
    def watch(request):
        if request.url.startswith(api.origin + "/mall-api/") and request.method != "GET":
            writes.append(urlsplit(request.url).path)

    page.on("request", watch)
    try:
        for index in range(3):
            if index == 0:
                page.locator(".member-live .perk").filter(has_text="水票水卡").click()
            else:
                page.goto(api.origin + TICKETS, wait_until="networkidle")
            plans = page.locator(".annual-plan:visible")
            expect(plans).to_have_count(3)
            assert urlsplit(page.url).path == TICKETS
            plan = plans.nth(index)
            expect(plan.locator(".plan-action")).to_contain_text("去门店选购水票")
            expect(plan.locator(".plan-price")).to_contain_text("元")
            with mutation(page, api, "/water", "GET"):
                plan.click()
            expect(page.locator(".market .hero .headline")).to_have_text("2 桶")
            target = urlsplit(page.url)
            assert target.path == CUSTOMER and parse_qs(target.query, keep_blank_values=True) == {"tab": ["ticket"]}
            row = offer(page, product["name"])
            expect(row.locator(".num")).to_have_text("1")
    finally:
        page.remove_listener("request", watch)
    assert writes == []
    with mutation(page, api, "/orders/settlement?kind=ticket") as quote:
        row.get_by_text("购买水票", exact=True).click()
    body = quote.value.request.post_data_json
    assert set(body) == {"product_id", "quantity", "address_id", "idempotency_key"}
    assert body["product_id"] == api.water and body["quantity"] == 1
    totals = quote.value.json()["data"]
    assert totals["kind"] == "ticket" and totals["quantity"] == 1
    assert totals["total_cents"] == product["price_cents"]
    expect(page.locator(".drawer:visible")).to_contain_text(f"¥{totals['total_cents'] / 100:.2f}")
    assert api.call("/orders", BUYER)["total"] == count
    api.passed("All three annual plan previews open the live ticket service read-only, and the quote uses one real SKU with no display price")


def support_links(page, api, completed):
    for label, tab in (("查询配送与申请售后", "orders"), ("查看水票与核销码", "ticket"), ("选择配送地址", "addresses")):
        page.goto(api.origin + SUPPORT, wait_until="networkidle")
        expect(page.locator(".support-mode")).to_contain_text("自助服务")
        expect(page.locator(".support .composer, .support .transcript")).to_have_count(0)
        page.locator(".online-support .service-link").filter(has_text=label).click()
        if tab == "orders":
            expect(order_card(page, api, completed)).to_contain_text("已评价 · 4 星")
        elif tab == "ticket":
            expect(page.locator(".market .hero .headline")).to_have_text("2 桶")
        else:
            expect(page.locator(".drawer:visible")).to_contain_text(DETAIL)
        target = urlsplit(page.url)
        assert target.path == CUSTOMER and parse_qs(target.query) == {"tab": [tab]}
    api.passed("Online support links open the buyer's reviewed order, ticket balance and saved address without a simulated chat")


def company_code(page, api):
    with page.expect_response(
        lambda r: r.url == api.origin + "/mall-api/marketing/qrcode?type=company" and r.request.method == "GET"
    ) as response:
        page.goto(api.origin + PROMOTION, wait_until="networkidle")
    desk = page.locator(".promo-desk:visible")
    expect(desk.locator(".kind.selected")).to_contain_text("公司码")
    # This disposable Java application uses link mode and the local public origin.
    # A placeholder, a personal recommendation and a failed QR request all fail this check.
    assert response.value.status == 200
    code = response.value.json()["data"]
    expected = api.origin + "/mall-api/qr/c/home"
    assert code["type"] == "company" and code["scene"] == "c=home" and code["link"] == expected
    expect(desk.locator(".code-area .section-title")).to_have_text(code["title"])
    expect(desk.locator(".code-area .usage")).to_have_text(code["note"])
    frame = desk.locator(".code-frame")
    decoded_image(frame.locator(".qr img"), code["image"])
    with Image.open(BytesIO(frame.screenshot())) as screenshot:
        actual = zxingcpp.read_barcode(screenshot)
    assert actual and actual.text == expected
    return desk


def promotions(browser, page, api):
    assert not api.call("/work/me", BUYER)["channel"]
    desk = company_code(page, api)
    expect(desk.locator(".channel")).to_have_count(0)
    desk.locator(".kind").filter(has_text="客户码").click()
    expect(desk.locator(".code-frame")).to_have_count(0)
    visible(page, "查看公司码")
    button(page, "查看公司码")
    expect(desk.locator(".code-area .section-title")).to_have_text("公司推广码")
    api.passed("A regular member sees the server-rendered company QR, its pixels decode to the local company link and personal codes remain restricted")

    api.call("/marketing/join", NEIGHBOR, {"city_id": api.city})
    profile = api.call("/marketing/me", NEIGHBOR)
    assert profile["tier"] is not None and api.call("/work/me", NEIGHBOR)["channel"] is True
    with signed_in(browser, api, NEIGHBOR) as agent:
        authorized = company_code(agent, api)
        authorized.locator(".channel").filter(has_text="渠道经营工作台").click()
        expect(agent.locator(".work .hero .badge")).to_have_text(profile["tier_name"])
        target = urlsplit(agent.url)
        assert target.path == "/pages/liyun-work/orders" and parse_qs(target.query)["kind"] == ["channel"]
        expect(agent.locator(".work .hero")).to_contain_text(f"{profile['valid_recruits']} 人")
        api.passed("A separate member enrolled through the local marketing API sees the authorized channel workspace and their own tier and recruit count")


def run(browser, api):
    assert (
        api.origin == f"http://127.0.0.1:{api.port}"
        and api.scalar("SELECT DATABASE()") == "mall_test"
    )
    assert api.call("/bootstrap", BUYER)["capabilities"]["sandbox"] is True
    with signed_in(browser, api, BUYER) as page:
        address = add_address(page, api)
        products = prepare_cart(page, api)
    api.account(NEIGHBOR)
    body = goods(
        api,
        "r9-reservation",
        products[api.goods]["stock"] - 1,
        address="addr_" + NEIGHBOR,
    )
    hold = api.call("/orders", NEIGHBOR, body)["orders"][0]["id"]
    with signed_in(browser, api, BUYER, 350) as page:
        recover_cart(page, api, hold, products[api.goods]["stock"])
        tea, honey = checkout(page, api, address, products)
        comment = finish_orders(page, api, tea, honey, products)
    with handset(browser, api.origin) as page:
        keyword = guest_search(page, api)
        login_to_product(page, api, keyword, comment)
        member_categories(page, api)
        member_water(page, api)
        water_plans(page, api)
        support_links(page, api, tea)
        promotions(browser, page, api)


def main():
    if not __debug__:
        raise RuntimeError("This check requires Python assertions")
    mobile.SHOTS = ROOT / "target/r9-buyer"
    mobile.SHOTS.mkdir(parents=True, exist_ok=True)
    (mobile.SHOTS / "failure.png").unlink(missing_ok=True)
    mobile.PAGE_TIMEOUT = 15000
    expect.set_options(timeout=mobile.PAGE_TIMEOUT)
    assert (ASSETS / "index.html").is_file(), "Build the H5 client first"
    report = {"passed": False, "checks": []}
    try:
        report["h5_index_sha256"] = hashlib.sha256(
            (ASSETS / "index.html").read_bytes()
        ).hexdigest()
        with application(static_dir=ASSETS) as api, sync_playwright() as driver:
            with (api.base / "mall.jar").open("rb") as jar:
                report["jar_sha256"] = hashlib.file_digest(jar, "sha256").hexdigest()
            report["checks"] = api.assertions
            browser = driver.chromium.launch(
                channel=os.getenv("MALL_BROWSER_CHANNEL", "chrome"),
                headless=True,
                args=[
                    "--disable-background-networking",
                    "--no-proxy-server",
                    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
                ],
            )
            try:
                run(browser, api)
            finally:
                browser.close()
        report["passed"] = True
    finally:
        (mobile.SHOTS / "result.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
