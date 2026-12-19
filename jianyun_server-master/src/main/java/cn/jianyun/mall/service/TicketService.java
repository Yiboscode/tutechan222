package cn.jianyun.mall.service;

import cn.jianyun.mall.request.TicketRedemptionRequest;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.TicketResponses.StaffRecordVo;
import cn.jianyun.mall.vo.TicketResponses.RedemptionVo;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.TicketResponses.LookupVo;
import cn.jianyun.mall.vo.TicketResponses.HolderCodeVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.TicketMapper;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.*;

@Service
public class TicketService {
    private static final String IDEMPOTENCY_SCOPE = "staff_ticket_redeem";
    private final TicketMapper mapper;
    private final DataStore db;
    private final ResponseMapper responseMapper;
    private final SessionService auth;
    private final OrderService orders;

    private final PromotionCodes codes;

    public TicketService(TicketMapper mapper, DataStore db, SessionService auth, OrderService orders, ResponseMapper responseMapper, PromotionCodes codes) {
        this.codes = codes;
        this.db = db;
        this.responseMapper = responseMapper;
        this.mapper = mapper;
        this.auth = auth;
        this.orders = orders;
    }

    public ApiResponse<HolderCodeVo> issue(String refresh, HttpServletRequest request, HttpServletResponse response) {
        String flag = refresh.toLowerCase(java.util.Locale.ROOT);
        query(List.of("0", "off", "f", "false", "n", "no", "1", "on", "t", "true", "y", "yes").contains(flag));
        boolean regenerate = List.of("1", "on", "t", "true", "y", "yes").contains(flag);
        Object id = auth.current(request, response).get("id");
        HolderIssue issue = db.transaction(() -> {
            mapper.deleteExpiredCodes(now());
            Map<String, Object> summary = orders.ticketSummary(id);
            require(number(summary.get("total")) > 0, "NO_TICKETS",
                    number(summary.get("frozen_total")) > 0 ? "发放门店已停用，水票暂无法核销，可申请退款或联系平台" : "暂无可用水票，请先购买水票", 409);
            Map<String, Object> existing = regenerate ? null : mapper.findReusableCode(id, now() + 120);
            String code;
            long expires;
            if (existing == null) {
                mapper.deleteUserCodes(id);
                code = SessionService.random(12);
                expires = now() + 600;
                mapper.insertHolderCode(code, id, expires, now());
            } else {
                code = (String) existing.get("code");
                expires = number(existing.get("expires_at"));
            }
            return new HolderIssue(code, expires, summary);
        });
        PromotionCodes.CodeImage image = codes.source() == null ? null : codes.image(PromotionCodes.Kind.HOLDER, issue.code(), false);
        return data(responseMapper.toView(map("code", issue.code(), "scene", "h=" + issue.code(), "expires_at", issue.expires(),
                "ttl_seconds", Math.max(0, issue.expires() - now()), "image", image == null ? null : image.dataUrl(),
                "source", image == null ? null : image.source(), "tickets", issue.summary(),
                "note", "请向门店或送水员出示此码，由对方扫码核销。截图转发给他人可能被冒用，请勿外传。"), HolderCodeVo.class));
    }

    private record HolderIssue(String code, long expires, Map<String, Object> summary) {}

    public ApiResponse<LookupVo> lookup(String code, HttpServletRequest request, HttpServletResponse response) {
        query(SessionService.length(code) <= 64);
        Map<String, Object> staff = auth.current(request, response);
        StaffScope scope = scope(staff);
        Map<String, Object> holder = holder(code);
        Object customer = holder.get("user_id");
        List<Ticket> usable = redeemable(customer, scope, false);
        Map<Object, Map<String, Object>> stores = new LinkedHashMap<Object, Map<String, Object>>();
        long remaining = 0;
        for (Ticket ticket : usable) {
            Object id = ticket.order().get("store_id");
            Map<String, Object> value = stores.computeIfAbsent(id, key -> map("store_id", key,
                    "store_name", mapper.storeName(key), "remaining", 0));
            value.put("remaining", number(value.get("remaining")) + ticket.remaining());
            remaining += ticket.remaining();
        }
        long total = number(orders.ticketSummary(customer).get("total"));
        return data(responseMapper.toView(map("customer", maskedCustomer(holder), "remaining", remaining, "stores", stores.values(),
                "outside_scope", Math.max(0, total - remaining), "expires_at", holder.get("expires_at")), LookupVo.class));
    }

    public ApiResponse<RedemptionVo> redeem(TicketRedemptionRequest body, HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> staff = auth.current(request, response);
        body.validateFields();
        StaffScope scope = scope(staff);
        String code = body.code();
        long quantity = body.quantity();
        String key = body.idempotencyKey();
        Map<String, Object> payload = map("code", code, "quantity", quantity, "idempotency_key", key);
        return data(responseMapper.toView(db.transaction(() -> {
            Object actor = staff.get("id");
            String hash = orders.payloadHash(payload);
            Map<String, Object> duplicate = orders.replay(IDEMPOTENCY_SCOPE, actor, key, hash);
            if (duplicate != null) return duplicate;
            Map<String, Object> holder = holder(code);
            Object customer = holder.get("user_id");
            require(!actor.equals(customer), "TICKET_SELF", "不能核销自己的水票", 403);
            List<Ticket> usable = redeemable(customer, scope, true);
            long available = usable.stream().mapToLong(Ticket::remaining).sum();
            require(available >= quantity, "NO_TICKETS", "该客户在您可核销范围内的水票不足（剩余 " + available + " 张）", 409);
            String batch = uid("tb_");
            long left = quantity;
            List<Map<String, Object>> lines = new ArrayList<Map<String, Object>>();
            for (Ticket ticket : usable) {
                if (left == 0) break;
                long take = Math.min(left, ticket.remaining());
                Map<String, Object> order = ticket.order();
                Object id = order.get("id");
                Object store = order.get("store_id");
                mapper.insertRedemption(uid("tr_"), batch, id, customer, store, take, now());
                lines.add(map("order_id", id, "number", order.get("number"), "store_id", store, "quantity", take));
                left -= take;
                if (take == ticket.remaining()) orders.settle(orders.requireOrder(id, false), "水票全部核销；缺失受益人金额列待分配");
            }
            mapper.insertStaffRedemption(batch, actor, staff.get("role"), now());
            db.audit(actor, "ticket.redeem", "user", customer,
                    map("batch_id", batch, "quantity", quantity, "orders", lines.stream().map(line -> line.get("order_id")).toList()));
            long after = redeemable(customer, scope, false).stream().mapToLong(Ticket::remaining).sum();
            Map<String, Object> result = map("batch_id", batch, "quantity", quantity, "lines", lines, "remaining", after,
                    "total_remaining", orders.ticketSummary(customer).get("total"), "redeemed_at", now(),
                    "staff", map("id", actor, "role", staff.get("role"), "name", staff.getOrDefault("name", "")),
                    "customer", maskedCustomer(holder));
            orders.saveReplay(IDEMPOTENCY_SCOPE, actor, key, hash, result);
            return result;
        }), RedemptionVo.class));
    }

    public ApiResponse<PageVo<StaffRecordVo>> records(int page, int size,
                   HttpServletRequest request, HttpServletResponse response) {
        pagination(page, size, Integer.MAX_VALUE);
        Map<String, Object> staff = auth.current(request, response);
        scope(staff);
        Object actor = staff.get("id");
        long total = mapper.staffRecordCount(actor);
        List<Map<String, Object>> rows = mapper.staffRecords(actor, size, (long) (page - 1) * size);
        return page(rows.stream().map(row -> new StaffRecordVo((String) row.get("batch_id"), number(row.get("quantity")),
                number(row.get("created_at")), maskName(row.get("name")), maskPhone(row.get("phone")))).toList(), total, page, size);
    }

    private record StaffScope(boolean store, Object value) {}
    private record Ticket(Map<String, Object> order, long remaining) {}

    private StaffScope scope(Map<String, Object> staff) {
        Object role = staff.get("role");
        require("store".equals(role) || "rider".equals(role), "TICKET_STAFF", "水票只能由门店或送水员扫码核销", 403);
        if ("store".equals(role)) {
            require(staff.get("store_id") != null, "TICKET_STAFF", "门店账号未绑定门店", 403);
            return new StaffScope(true, staff.get("store_id"));
        }
        require(staff.get("city_id") != null, "TICKET_STAFF", "送水员账号未设置城市", 403);
        return new StaffScope(false, staff.get("city_id"));
    }

    private List<Ticket> redeemable(Object customer, StaffScope scope, boolean lock) {
        return mapper.redeemable(customer, scope.store(), scope.value(), lock).stream()
                .map(order -> new Ticket(order, number(orders.ticketBalance(order).get("remaining"))))
                .filter(ticket -> ticket.remaining() > 0).toList();
    }

    private Map<String, Object> holder(String code) {
        String message = "核销码无效，请让客户刷新后重新出示";
        require(code.matches("[A-Za-z0-9_-]{4,40}"), "HOLDER_CODE", message);
        Map<String, Object> row = mapper.findHolder(code);
        require(row != null && flag(row.get("active")), "HOLDER_CODE", message, 404);
        require(number(row.get("expires_at")) > now(), "HOLDER_CODE_EXPIRED", "核销码已过期，请让客户点「刷新核销码」后重新出示", 409);
        return row;
    }

    private Map<String, Object> maskedCustomer(Map<String, Object> holder) {
        return map("name", maskName(holder.get("name")), "phone_masked", maskPhone(holder.get("phone")));
    }

    private static String maskName(Object raw) {
        String name = Objects.toString(raw, "");
        return name.isEmpty() ? "" : name.substring(0, name.offsetByCodePoints(0, 1)) + "*".repeat(Math.max(1, SessionService.length(name) - 1));
    }

    private static String maskPhone(Object raw) {
        String phone = Objects.toString(raw, "");
        return phone.length() >= 7 ? phone.substring(0, 3) + "****" + phone.substring(phone.length() - 4) : "***";
    }
}
