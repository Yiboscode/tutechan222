"""Prepaid water tickets are redeemed by staff, not by customers or administrators.

Flow (2026-11-27)
* The customer opens 社区订水 → 我的水票 → 出示核销码. The server issues a short-lived code
  (scene ``h=<code>``, valid HOLDER_TTL seconds) and its QR image.
* The community store (its own tickets) or a rider (tickets of any store in the rider's city)
  scans the code in the mini program, sees the customer's masked name and redeemable balance,
  and confirms the number of buckets handed over.
* Each ticket order settles once, when its last ticket is redeemed (commerce.staff_redeem_tickets).
* A refund approved for a ticket order voids the unredeemed tickets (commerce.void_tickets).
"""
import base64
import secrets

from fastapi import APIRouter, Depends, Query

from . import auth, catalog, commerce, db, promotion, validation as v
from .errors import require

router = APIRouter()
result, paged = catalog.result, catalog.paged
HOLDER_TTL = 600
HOLDER_REUSE_MIN = 120


def holder_from_code(conn, code):
    require(isinstance(code, str) and promotion.CODE_PATTERN.fullmatch(code or ""), "HOLDER_CODE", "核销码无效，请让客户刷新后重新出示")
    row = conn.execute("SELECT h.user_id,h.expires_at,u.name,u.phone,u.active FROM ticket_holder_codes h JOIN users u ON u.id=h.user_id "
                       "WHERE h.code=?", (code,)).fetchone()
    require(row and row["active"], "HOLDER_CODE", "核销码无效，请让客户刷新后重新出示", 404)
    require(row["expires_at"] > db.now(), "HOLDER_CODE_EXPIRED", "核销码已过期，请让客户点「刷新核销码」后重新出示", 409)
    return dict(row)


def holder_view(holder):
    return {"name": promotion.mask_name(holder["name"]), "phone_masked": promotion.mask_phone(holder["phone"])}


def holder_image(code):
    """QR image for the code, or None when no QR generator is configured (the code is then typed in)."""
    if not promotion.qr_source():
        return None, None
    mime, data, source = promotion.code_image("holder", code, cache=False)
    return "data:%s;base64,%s" % (mime, base64.b64encode(data).decode()), source


@router.get("/water/tickets/holder-code")
def holder_code(refresh: bool = Query(False), user=Depends(auth.current_user)):
    """The customer's code for staff to scan. Reused while it has at least two minutes left."""
    refresh = getattr(refresh, "default", refresh)
    with db.transaction() as conn:
        conn.execute("DELETE FROM ticket_holder_codes WHERE expires_at<=?", (db.now(),))
        summary = commerce.ticket_summary(conn, user["id"])
        require(summary["total"] > 0, "NO_TICKETS", "暂无可用水票，请先购买水票", 409)
        row = None if refresh else conn.execute(
            "SELECT code,expires_at FROM ticket_holder_codes WHERE user_id=? AND expires_at>? ORDER BY expires_at DESC LIMIT 1",
            (user["id"], db.now() + HOLDER_REUSE_MIN)).fetchone()
        if row:
            code, expires_at = row["code"], row["expires_at"]
        else:
            conn.execute("DELETE FROM ticket_holder_codes WHERE user_id=?", (user["id"],))
            code, expires_at = secrets.token_urlsafe(12), db.now() + HOLDER_TTL
            conn.execute("INSERT INTO ticket_holder_codes VALUES(?,?,?,?)", (code, user["id"], expires_at, db.now()))
    image, source = holder_image(code)
    return result({"code": code, "scene": "h=" + code, "expires_at": expires_at, "ttl_seconds": max(0, expires_at - db.now()),
                   "image": image, "source": source, "tickets": summary,
                   "note": "请向门店或送水员出示此码，由对方扫码核销。截图转发给他人可能被冒用，请勿外传。"})


@router.get("/staff/water-tickets/lookup")
def staff_lookup(code: str = Query("", max_length=64), user=Depends(auth.current_user)):
    """Store or rider: whose code this is and how many of their tickets this staff member may redeem."""
    code = getattr(code, "default", code)
    commerce.staff_ticket_scope(user)
    with db.reading() as conn:
        holder = holder_from_code(conn, code)
        usable = commerce.redeemable_tickets(conn, holder["user_id"], user)
        stores = {}
        for order, remaining in usable:
            entry = stores.setdefault(order["store_id"], {"store_id": order["store_id"], "remaining": 0})
            entry["remaining"] += remaining
        names = {r["id"]: r["name"] for r in conn.execute(
            "SELECT id,name FROM stores WHERE id IN (%s)" % ",".join("?" * len(stores)), list(stores))} if stores else {}
        for entry in stores.values():
            entry["store_name"] = names.get(entry["store_id"], "")
        remaining = sum(x[1] for x in usable)
        total = commerce.ticket_summary(conn, holder["user_id"])["total"]
        return result({"customer": holder_view(holder), "remaining": remaining, "stores": list(stores.values()),
                       "outside_scope": max(0, total - remaining), "expires_at": holder["expires_at"]})


@router.post("/staff/water-tickets/redeem")
def staff_redeem(body: dict, user=Depends(auth.current_user)):
    v.allowed(body, {"code", "quantity", "idempotency_key"})
    commerce.staff_ticket_scope(user)
    payload = {"code": v.text(body, "code", minimum=4, maximum=64), "quantity": v.integer(body, "quantity", minimum=1, maximum=100),
               "idempotency_key": v.text(body, "idempotency_key", minimum=8, maximum=128)}
    with db.transaction() as conn:
        cached, _ = commerce.idem_read(conn, "staff_ticket_redeem", user["id"], payload["idempotency_key"], payload)
        if cached is not None:
            return result(cached)
        holder = holder_from_code(conn, payload["code"])
        return result(commerce.staff_redeem_tickets(conn, user, holder["user_id"], payload, customer=holder_view(holder)))


@router.get("/staff/water-tickets/records")
def staff_records(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), user=Depends(auth.current_user)):
    """Ticket redemptions performed by this store or rider account."""
    page = getattr(page, "default", page)
    page_size = getattr(page_size, "default", page_size)
    commerce.staff_ticket_scope(user)
    with db.reading() as conn:
        total = conn.execute("SELECT count(*) FROM ticket_redemption_staff WHERE actor_id=?", (user["id"],)).fetchone()[0]
        rows = db.rows(conn, "SELECT r.batch_id,r.created_at,SUM(t.quantity) AS quantity,u.name,u.phone FROM ticket_redemption_staff r "
                             "JOIN ticket_redemptions t ON t.batch_id=r.batch_id JOIN users u ON u.id=t.user_id WHERE r.actor_id=? "
                             "GROUP BY r.batch_id,r.created_at,u.name,u.phone ORDER BY r.created_at DESC,r.batch_id LIMIT ? OFFSET ?",
                       (user["id"], page_size, (page - 1) * page_size))
        items = [{"batch_id": r["batch_id"], "quantity": r["quantity"], "created_at": r["created_at"],
                  "customer_name": promotion.mask_name(r["name"]), "phone_masked": promotion.mask_phone(r["phone"])} for r in rows]
        return paged(items, total, page, page_size)
