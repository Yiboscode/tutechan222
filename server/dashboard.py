"""Platform operating dashboard: chart-ready aggregates and the ECharts console page.

GET /mall-api/admin/dashboard?from=YYYY-MM-DD&to=YYYY-MM-DD&city_id=   (administrator session)
GET /mall-api/console/dashboard                                     (static page, data loaded with the session)

All money values are integer cents; days are China Standard Time (UTC+8), the same convention as
/admin/reports.
"""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response

from . import auth, catalog, db, management
from .errors import require

router = APIRouter()
result = catalog.result
CHINA = timezone(timedelta(hours=8))
STATIC = Path(__file__).resolve().parent / "static" / "dashboard"
ACTIVE_SQL = "('paid','shipped','delivering','delivered','completed')"
MAX_DAYS = 366

STATUS_LABELS = {"pending_payment": "待付款", "paid": "已付款", "shipped": "已发货", "delivering": "配送中", "delivered": "已送达",
                 "completed": "已完成", "refund_pending": "售后中", "refunded": "已退款", "cancelled": "已取消"}
KIND_LABELS = {"goods": "商城商品", "water": "社区订水", "ticket": "水票", "gift": "满赠赠水"}
ALLOCATION_LABELS = {"merchant": "商家货款", "platform": "平台收入", "referral": "推广提成", "unallocated_referral": "推广待分配",
                     "store": "门店分成", "unallocated_store": "门店待分配"}
TIER_NAMES = ["业务员", "业务经理", "个体合伙人", "有限公司合伙人", "公司副总", "城市总"]

ASSETS = {
    "app.js": ("app.js", "text/javascript; charset=utf-8"),
    "charts.js": ("charts.js", "text/javascript; charset=utf-8"),
    "dashboard.css": ("dashboard.css", "text/css; charset=utf-8"),
    "echarts.min.js": ("vendor/echarts.min.js", "text/javascript; charset=utf-8"),
}
PAGE_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
            "connect-src 'self'; font-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")


def resolve_range(from_date="", to_date=""):
    """Default to the last 30 days; returns (from, to, lower, upper, day list)."""
    try:
        end = date.fromisoformat(to_date) if to_date else datetime.now(CHINA).date()
        start = date.fromisoformat(from_date) if from_date else end - timedelta(days=29)
    except ValueError:
        require(False, "DATE", "日期须为YYYY-MM-DD")
    require(start <= end, "DATE", "开始日期不得晚于结束日期")
    span = (end - start).days + 1
    require(span <= MAX_DAYS, "DATE", "图表统计区间最长366天")
    lower = int(datetime(start.year, start.month, start.day, tzinfo=CHINA).timestamp())
    upper = lower + span * 86400
    days = [(start + timedelta(days=i)).isoformat() for i in range(span)]
    return start.isoformat(), end.isoformat(), lower, upper, days


def summary(conn, lower, upper, city_id):
    city = " AND city_id=?" if city_id else ""
    args = (lower, upper) + ((city_id,) if city_id else ())
    row = conn.execute("SELECT count(*),"
                       "COALESCE(SUM(CASE WHEN paid_at IS NOT NULL THEN 1 ELSE 0 END),0),"
                       "COALESCE(SUM(CASE WHEN paid_at IS NOT NULL THEN paid_cents ELSE 0 END),0),"
                       "COALESCE(SUM(CASE WHEN status='completed' THEN paid_cents ELSE 0 END),0),"
                       "COALESCE(SUM(CASE WHEN status='refunded' THEN paid_cents ELSE 0 END),0),"
                       "count(DISTINCT CASE WHEN paid_at IS NOT NULL THEN user_id END) "
                       "FROM orders WHERE created_at>=? AND created_at<?" + city, args).fetchone()
    new_users = conn.execute("SELECT count(*) FROM users WHERE created_at>=? AND created_at<?" + city, args).fetchone()[0]
    tickets = conn.execute("SELECT COALESCE(SUM(t.quantity),0) FROM ticket_redemptions t JOIN orders o ON o.id=t.order_id WHERE t.created_at>=? AND t.created_at<?" + city.replace("city_id", "o.city_id"), args).fetchone()[0]
    order_count, paid_orders, paid_cents = row[0], row[1], row[2]
    return {"order_count": order_count, "paid_orders": paid_orders, "paid_cents": paid_cents, "completed_cents": row[3],
            "refunded_cents": row[4], "buyer_count": row[5], "new_users": new_users, "ticket_redeemed": tickets,
            "avg_order_cents": paid_cents // paid_orders if paid_orders else 0,
            "pay_rate": round(paid_orders / order_count, 4) if order_count else 0}


def dashboard_data(conn, from_date="", to_date="", city_id=""):
    start, end, lower, upper, days = resolve_range(from_date, to_date)
    if city_id:
        require(conn.execute("SELECT 1 FROM cities WHERE id=?", (city_id,)).fetchone(), "CITY", "城市不存在", 404)
    city = " AND o.city_id=?" if city_id else ""
    city_args = (city_id,) if city_id else ()
    args = (lower, upper) + city_args
    in_range = "o.created_at>=? AND o.created_at<?" + city

    if db.is_mysql(conn):
        orders_day = "CAST(DATE(TIMESTAMPADD(SECOND,o.created_at+28800,'1970-01-01')) AS CHAR)"
        users_day = "CAST(DATE(TIMESTAMPADD(SECOND,created_at+28800,'1970-01-01')) AS CHAR)"
        tickets_day = "CAST(DATE(TIMESTAMPADD(SECOND,t.created_at+28800,'1970-01-01')) AS CHAR)"
        orders_hour = "HOUR(TIMESTAMPADD(SECOND,o.created_at+28800,'1970-01-01'))"
        items = "JSON_TABLE(o.items, '$[*]' COLUMNS(product_id VARCHAR(128) PATH '$.product_id', name VARCHAR(255) PATH '$.name', quantity BIGINT PATH '$.quantity', price BIGINT PATH '$.price_cents')) j"
        item_id, item_name, item_quantity, item_price = "j.product_id", "j.name", "j.quantity", "j.price"
        allocations = "JSON_TABLE(s.allocations, '$[*]' COLUMNS(owner_type VARCHAR(64) PATH '$[0]', amount BIGINT PATH '$[2]')) j"
        owner_type, amount = "j.owner_type", "j.amount"
    else:
        orders_day = "date(o.created_at,'unixepoch','+8 hours')"
        users_day = "date(created_at,'unixepoch','+8 hours')"
        tickets_day = "date(t.created_at,'unixepoch','+8 hours')"
        orders_hour = "CAST(strftime('%H',o.created_at,'unixepoch','+8 hours') AS INTEGER)"
        items = "json_each(o.items) j"
        item_id, item_name = "json_extract(j.value,'$.product_id')", "json_extract(j.value,'$.name')"
        item_quantity, item_price = "json_extract(j.value,'$.quantity')", "json_extract(j.value,'$.price_cents')"
        allocations = "json_each(s.allocations) j"
        owner_type, amount = "json_extract(j.value,'$[0]')", "json_extract(j.value,'$[2]')"

    daily = {d: {"day": d, "order_count": 0, "paid_orders": 0, "paid_cents": 0, "completed_cents": 0, "refunded_cents": 0,
                 "new_users": 0, "water_buckets": 0, "ticket_redeemed": 0} for d in days}
    for row in conn.execute(f"SELECT {orders_day} AS day,count(*) AS order_count,"
                            "SUM(CASE WHEN o.paid_at IS NOT NULL THEN 1 ELSE 0 END) AS paid_orders,"
                            "COALESCE(SUM(CASE WHEN o.paid_at IS NOT NULL THEN o.paid_cents ELSE 0 END),0) AS paid_cents,"
                            "COALESCE(SUM(CASE WHEN o.status='completed' THEN o.paid_cents ELSE 0 END),0) AS completed_cents,"
                            "COALESCE(SUM(CASE WHEN o.status='refunded' THEN o.paid_cents ELSE 0 END),0) AS refunded_cents "
                            "FROM orders o WHERE " + in_range + " GROUP BY day", args):
        if row["day"] in daily:
            daily[row["day"]].update({k: row[k] for k in ("order_count", "paid_orders", "paid_cents", "completed_cents", "refunded_cents")})
    for row in conn.execute(f"SELECT {users_day} AS day,count(*) AS n FROM users WHERE created_at>=? AND created_at<?" + (" AND city_id=?" if city_id else "") + " GROUP BY day", args):
        if row["day"] in daily:
            daily[row["day"]]["new_users"] = row["n"]
    for row in conn.execute(f"SELECT {orders_day} AS day,COALESCE(SUM({item_quantity}),0) AS n "
                            f"FROM orders o, {items} WHERE o.kind IN ('water','gift') AND o.paid_at IS NOT NULL AND o.status IN " + ACTIVE_SQL + " AND " + in_range + " GROUP BY day", args):
        if row["day"] in daily:
            daily[row["day"]]["water_buckets"] = row["n"]
    for row in conn.execute(f"SELECT {tickets_day} AS day,COALESCE(SUM(t.quantity),0) AS n FROM ticket_redemptions t JOIN orders o ON o.id=t.order_id "
                            "WHERE t.created_at>=? AND t.created_at<?" + city + " GROUP BY day", args):
        if row["day"] in daily:
            daily[row["day"]]["ticket_redeemed"] = row["n"]

    statuses = [{"status": r["status"], "label": STATUS_LABELS.get(r["status"], r["status"]), "count": r["n"]}
                for r in conn.execute("SELECT o.status,count(*) AS n FROM orders o WHERE " + in_range + " GROUP BY o.status ORDER BY n DESC", args)]
    kinds = [{"kind": r["kind"], "label": KIND_LABELS.get(r["kind"], r["kind"]), "count": r["n"], "paid_cents": r["cents"]}
             for r in conn.execute("SELECT o.kind,count(*) AS n,COALESCE(SUM(CASE WHEN o.paid_at IS NOT NULL THEN o.paid_cents ELSE 0 END),0) AS cents FROM orders o WHERE " + in_range + " GROUP BY o.kind ORDER BY n DESC", args)]
    products = db.rows(conn, f"SELECT {item_id} AS product_id,MAX({item_name}) AS name,"
                             f"SUM({item_quantity}) AS quantity,SUM({item_quantity}*{item_price}) AS revenue_cents "
                             f"FROM orders o, {items} WHERE o.kind IN ('goods','water','ticket') AND o.paid_at IS NOT NULL AND o.status IN " + ACTIVE_SQL + " AND " + in_range +
                       " GROUP BY product_id ORDER BY quantity DESC,revenue_cents DESC LIMIT 10", args)
    cities = db.rows(conn, "SELECT o.city_id,COALESCE(c.name,o.city_id) AS name,count(*) AS order_count,COALESCE(SUM(o.paid_cents),0) AS paid_cents "
                           "FROM orders o LEFT JOIN cities c ON c.id=o.city_id WHERE o.paid_at IS NOT NULL AND o.status IN " + ACTIVE_SQL + " AND " + in_range +
                           " GROUP BY o.city_id,c.name ORDER BY paid_cents DESC LIMIT 20", args)
    allocation = [{"type": r["owner_type"], "label": ALLOCATION_LABELS.get(r["owner_type"], r["owner_type"]), "cents": r["cents"]}
                  for r in conn.execute(f"SELECT {owner_type} AS owner_type,COALESCE(SUM({amount}),0) AS cents "
                                        f"FROM settlements s JOIN orders o ON o.id=s.order_id, {allocations} "
                                        "WHERE s.reversed=0 AND s.created_at>=? AND s.created_at<?" + city + " GROUP BY owner_type ORDER BY cents DESC", args)]
    sellers = [{**r, "tier_name": TIER_NAMES[r["tier"]] if r["tier"] is not None and 0 <= r["tier"] < len(TIER_NAMES) else ""}
               for r in db.rows(conn, "SELECT o.referral_user_id AS user_id,u.name,u.tier,count(*) AS order_count,COALESCE(SUM(o.paid_cents),0) AS sales_cents,"
                                      "count(DISTINCT o.user_id) AS buyer_count FROM orders o JOIN users u ON u.id=o.referral_user_id "
                                      "WHERE o.paid_at IS NOT NULL AND o.status IN " + ACTIVE_SQL + " AND " + in_range +
                                " GROUP BY o.referral_user_id,u.name,u.tier ORDER BY sales_cents DESC LIMIT 10", args)]
    hours = [{"hour": h, "order_count": 0, "paid_orders": 0} for h in range(24)]
    for row in conn.execute(f"SELECT {orders_hour} AS hour,count(*) AS n,"
                            "SUM(CASE WHEN o.paid_at IS NOT NULL THEN 1 ELSE 0 END) AS paid FROM orders o WHERE " + in_range + " GROUP BY hour", args):
        hours[row["hour"]].update(order_count=row["n"], paid_orders=row["paid"])

    span = upper - lower
    current = summary(conn, lower, upper, city_id)
    previous = summary(conn, lower - span, lower, city_id)
    todo = {
        "pending_products": conn.execute("SELECT count(*) FROM products WHERE status='pending'").fetchone()[0],
        "pending_refunds": conn.execute("SELECT count(*) FROM refunds WHERE status='requested'").fetchone()[0],
        "pending_withdrawals": conn.execute("SELECT count(*) FROM withdrawals WHERE status='requested'").fetchone()[0],
        "pending_licenses": conn.execute("SELECT count(*) FROM licenses WHERE status='pending'").fetchone()[0],
    }
    return {"from": start, "to": end, "city_id": city_id, "generated_at": db.now(), "summary": current, "previous": previous, "todo": todo,
            "trend": list(daily.values()), "status_distribution": statuses, "kind_distribution": kinds, "top_products": products,
            "city_sales": cities, "allocation": allocation, "top_sellers": sellers, "hourly": hours}


@router.get("/admin/dashboard")
def admin_dashboard(request: Request, user=Depends(auth.current_user)):
    management.admin(user)
    query = request.query_params
    with db.reading() as conn:
        return result(dashboard_data(conn, query.get("from", ""), query.get("to", ""), query.get("city_id", "")))


def static_response(relative, mime):
    path = (STATIC / relative).resolve()
    require(path.is_file() and STATIC.resolve() in path.parents, "NOT_FOUND", "文件不存在", 404)
    return Response(path.read_bytes(), media_type=mime, headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"})


@router.get("/console/dashboard")
def console_page():
    response = static_response("index.html", "text/html; charset=utf-8")
    response.headers["Content-Security-Policy"] = PAGE_CSP
    response.headers["X-Frame-Options"] = "DENY"
    return response


@router.get("/console/dashboard/{asset}")
def console_asset(asset: str):
    require(asset in ASSETS, "NOT_FOUND", "文件不存在", 404)
    return static_response(*ASSETS[asset])
