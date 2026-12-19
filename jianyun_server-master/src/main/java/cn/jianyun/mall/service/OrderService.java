package cn.jianyun.mall.service;

import cn.jianyun.mall.trade.TradeProductSkuOrderHandler;
import cn.jianyun.mall.trade.MallPricing;
import cn.iocoder.yudao.module.trade.enums.order.TradeOrderStatusEnum;

import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.OrderVo;
import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.platform.OrderEvents;
import cn.jianyun.mall.dao.OrderDao;
import cn.jianyun.mall.mapper.OrderWorkflowMapper;
import cn.jianyun.mall.model.Order;
import cn.jianyun.mall.model.Refund;
import cn.jianyun.mall.model.Outbox;
import cn.jianyun.mall.mapper.RefundMapper;
import cn.jianyun.mall.mapper.OutboxMapper;
import cn.jianyun.mall.utils.PythonJsonPrinter;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.PageVo;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.SerializationFeature;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.annotation.Isolation;

import java.util.*;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.*;

@Service
public class OrderService {
    private final TradeProductSkuOrderHandler skuHandler;
    private static final List<String> RULES = List.of("merchant_bps", "platform_bps", "referral_bps",
            "store_bps", "counterfeit_multiplier");
    private static final Map<String, String> PAYMENT_NAMES = Map.of("wechat", "微信支付", "sandbox", "模拟付款（测试）",
            "gift", "赠水兑换", "alipay", "支付宝", "alipay_sim", "支付宝（模拟）", "bankcard_sim", "银行卡（模拟）");
    private final OrderWorkflowMapper mapper;
    private final DataStore db;
    private final SessionService sessions;
    private final ResponseMapper responseMapper;
    private final OrderDao orderDao;
    private final ObjectMapper json;
    private final RefundMapper refunds;
    private final OutboxMapper outbox;
    private final OrderEvents events;

    public OrderService(OrderWorkflowMapper mapper, DataStore db, ObjectMapper json, OrderDao orderDao, ResponseMapper responseMapper, SessionService sessions, RefundMapper refunds, OutboxMapper outbox, TradeProductSkuOrderHandler skuHandler, OrderEvents events) {
        this.events=events;
        this.skuHandler = skuHandler;
        this.refunds = refunds;
        this.outbox = outbox;
        this.db = db;
        this.sessions = sessions;
        this.responseMapper = responseMapper;
        this.orderDao = orderDao;
        this.mapper = mapper;
        this.json = json.copy().enable(SerializationFeature.ORDER_MAP_ENTRIES_BY_KEYS);
    }

    public Order requireOrder(Object id, boolean lock) {
        Order order = mapper.findOrder(id, lock);
        require(order != null, "NOT_FOUND", "订单不存在", 404);
        return order;
    }

    public Map<String, Object> details(Object id) {
        return details(requireOrder(id, false));
    }

    private Map<String, Object> details(Order entity) {
        return detailsForPage(List.of(responseMapper.toDatabaseFields(entity)), false).get(0);
    }

    // The input is already restricted to the current user and ordered by its page query.
    // Fetch one-to-many collections separately so they never multiply or truncate orders.
    List<Map<String,Object>> detailsForPage(List<Map<String,Object>> rows, boolean followups) {
        if (rows.isEmpty()) return rows;
        var ids = rows.stream().map(row -> (String) row.get("id")).toList();
        Map<Object,Map<String,Object>> extras = new HashMap<>();
        for (var row : mapper.orderExtras(ids)) extras.put(row.get("id"), row);
        Map<Object,Map<String,Object>> refundsByOrder = new HashMap<>();
        for (var row : mapper.findRefunds(ids)) refundsByOrder.put(row.get("order_id"), row);
        var events = byOrder(mapper.logisticsEvents(ids));
        var notes = followups ? byOrder(mapper.followups(ids)) : null;
        Map<String,Object> currentRules = null;
        for (var order : rows) {
            String id = (String) order.get("id");
            for (String key : List.of("address", "items", "review")) {
                if (order.get(key) instanceof String value) order.put(key, value.isEmpty() ? null : db.decode(value));
            }
            var extra = extras.get(id);
            require(extra != null, "NOT_FOUND", "订单不存在", 404);
            var snapshot = extra.get("rules") == null ? null : db.object((String)extra.get("rules"));
            order.put("rule_snapshot", snapshot);
            long redeemed = number(extra.get("redeemed"));
            boolean ticket = "ticket".equals(order.get("kind"));
            if (ticket) {
                var balance = balance(order.get("items"), order.get("status"), redeemed, extra.get("voided_quantity"));
                if (!flag(extra.get("store_active"))) {
                    balance.put("frozen", balance.get("remaining"));
                    balance.put("remaining", 0L);
                }
                order.put("ticket", balance);
            }
            var refund = refundsByOrder.get(id);
            if (refund != null) {
                long original = number(refund.get("original_total_cents"));
                if (refund.get("amount_cents") == null) {
                    boolean pending = ticket && "requested".equals(refund.get("status"));
                    refund.put("amount_cents", pending ? ticketRefund(items(order.get("items")), original, redeemed) : original);
                }
                long compensation = 0;
                if ("counterfeit".equals(refund.get("type"))) {
                    if (snapshot == null && currentRules == null) currentRules = db.settings();
                    compensation = original * number((snapshot == null ? currentRules : snapshot).get("counterfeit_multiplier"));
                }
                refund.put("expected_compensation_cents", compensation);
            }
            order.put("refund", refund);
            order.put("payment_method_name", PAYMENT_NAMES.getOrDefault(Objects.toString(order.get("payment_provider"), ""), ""));
            order.put("logistics_events", events.getOrDefault(id, List.of()));
            if (notes != null) order.put("followups", notes.getOrDefault(id, List.of()));
        }
        return rows;
    }

    private static Map<Object,List<Map<String,Object>>> byOrder(List<Map<String,Object>> rows) {
        Map<Object,List<Map<String,Object>>> groups = new HashMap<>();
        for (var row : rows) groups.computeIfAbsent(row.get("order_id"), ignored -> new ArrayList<>()).add(row);
        return groups;
    }

    static long ticketRefund(List<Map<String,Object>> lines, long paid, long redeemed) {
        long total = lines.stream().mapToLong(item -> number(item.get("quantity"))).sum();
        require(total > 0 && redeemed >= 0 && redeemed <= total, "TICKET_QUANTITY", "请核对水票张数", 409);
        if (redeemed == 0) return paid;
        long remaining = total - redeemed;
        if (lines.size() == 1) return Math.min(paid, number(lines.get(0).get("price_cents")) * remaining);
        return java.math.BigInteger.valueOf(paid).multiply(java.math.BigInteger.valueOf(remaining))
                .divide(java.math.BigInteger.valueOf(total)).longValueExact();
    }

    long ticketRefund(Order order, long redeemed) {
        return ticketRefund(items(order.getItems()), order.getPaidCents(), redeemed);
    }

    private Map<String, Object> ruleSnapshot(String id) {
        String serialized = mapper.findRuleSnapshot(id);
        return serialized == null ? null : db.object(serialized);
    }

    Map<String, Object> rulesFor(String id) {
        Map<String, Object> saved = ruleSnapshot(id);
        return saved == null ? db.settings() : saved;
    }

    public OrderVo view(Order order) {
        return responseMapper.toView(details(order), OrderVo.class);
    }

    public OrderVo view(Order order, Map<String, Object> user) {
        return responseMapper.toView(present(details(order), user), OrderVo.class);
    }

    @SuppressWarnings("unchecked")
    private List<Map<String, Object>> items(Object value) {
        return (List<Map<String, Object>>) (value instanceof String s ? db.decode(s) : value);
    }

    public Map<String, Object> ticketBalance(Order order) {
        return ticketBalance(order.getId(), order.getItems(), order.getStatus());
    }

    public Map<String, Object> ticketBalance(Map<String, Object> order) {
        return ticketBalance(order.get("id"), order.get("items"), order.get("status"));
    }

    private Map<String, Object> ticketBalance(Object id, Object items, Object status) {
        return balance(items, status, mapper.redeemedTicketCount(id), mapper.voidedTicketCount(id));
    }

    private Map<String,Object> balance(Object items, Object status, long redeemed, Object voided) {
        long quantity = items(items).stream().mapToLong(item -> number(item.get("quantity"))).sum();
        return map("quantity", quantity, "redeemed", redeemed, "voided", voided == null ? 0 : voided,
                "remaining", "paid".equals(status) && voided == null ? Math.max(0, quantity - redeemed) : 0);
    }

    public Map<String, Object> waterProgress(Object user) {
        long quantity = mapper.completedWaterOrders(user)
                .stream().flatMap(row -> items(row.get("items")).stream()).mapToLong(item -> number(item.get("quantity"))).sum();
        quantity += mapper.redeemedWaterQuantity(user);
        long earned = quantity / number(db.settings().get("water_gift_every"));
        long claimed = mapper.claimedGiftCount(user);
        return map("paid_completed_quantity", quantity, "earned_gifts", earned, "claimed_gifts", claimed,
                "available_gifts", Math.max(0, earned - claimed), "gift_debt", Math.max(0, claimed - earned));
    }

    public Map<String, Object> ticketSummary(Object user) {
        Map<Object, Map<String, Object>> stores = new LinkedHashMap<Object, Map<String, Object>>();
        List<Object> orders = new ArrayList<>();
        long total = 0;
        long frozen = 0;
        for (Map<String, Object> order : mapper.paidTickets(user)) {
            var balance = balance(order.get("items"), order.get("status"), number(order.get("redeemed")), order.get("voided"));
            long quantity = number(balance.get("remaining"));
            if (quantity <= 0) continue;
            long remaining = flag(order.get("store_active")) ? quantity : 0;
            long unavailable = quantity - remaining;
            balance.put("remaining", remaining);
            balance.put("frozen", unavailable);
            frozen += unavailable;
            Object store = order.get("store_id");
            Map<String, Object> entry = stores.computeIfAbsent(store,
                    key -> map("store_id", key, "store_name", order.get("store_name"), "remaining", 0, "frozen", 0));
            entry.put("remaining", number(entry.get("remaining")) + remaining);
            entry.put("frozen", number(entry.get("frozen")) + unavailable);
            Map<String, Object> view = map("order_id", order.get("id"), "number", order.get("number"), "store_id", store, "paid_at", order.get("paid_at"));
            view.putAll(balance);
            orders.add(view);
            total += remaining;
        }
        return map("total", total, "frozen_total", frozen, "stores", stores.values(), "orders", orders);
    }

    public Map<String, Object> redeemWater(Map<String, Object> user, Map<String, Object> payload) {
        Object id = user.get("id");
        Object key = payload.get("idempotency_key");
        String hash = payloadHash(payload);
        Map<String, Object> duplicate = replay("redeem", id, key, hash);
        if (duplicate != null) return duplicate;
        require(number(waterProgress(id).get("available_gifts")) > 0, "NO_GIFT", "未满十个已付款且已完成桶，暂无可兑换权益", 409);
        Object address = mapper.activeAddressCity(payload.get("address_id"), id);
        require(address != null, "ADDRESS", "请使用本人有效地址", 403);
        Object product = mapper.availableGiftProduct(address);
        require(product != null, "OUT_OF_STOCK", "当前城市无可兑换赠水库存", 409);
        Map<String, Object> checkoutPayload = new LinkedHashMap<>(payload);
        checkoutPayload.put("items", List.of(map("product_id", product, "quantity", 1)));
        Map<String, Object> order = items(checkout(user, checkoutPayload, "gift").get("orders")).get(0);
        saveReplay("redeem", id, key, hash, order);
        return order;
    }

    public void access(Map<String, Object> user, Order order, boolean ownerOnly) {
        boolean owner = Objects.equals(order.getUserId(), user.get("id"));
        if (ownerOnly) {
            require(owner, "FORBIDDEN", "只能操作本人订单", 403);
            return;
        }
        boolean roleAccess = switch ((String) user.get("role")) {
            case "admin" -> true;
            case "merchant" -> user.get("merchant_id") != null && user.get("merchant_id").equals(order.getMerchantId());
            case "store" -> user.get("store_id") != null && user.get("store_id").equals(order.getStoreId());
            case "rider" -> user.get("id").equals(order.getRiderId());
            default -> false;
        };
        require(owner || roleAccess, "FORBIDDEN", "无权访问此订单", 403);
    }

    public Map<String, Object> present(Map<String, Object> order, Map<String, Object> user) {
        if (!"store".equals(user.get("role"))) return order;
        Map<?, ?> address = order.get("address") instanceof Map<?, ?> a ? a : Map.of();
        String phone = Objects.toString(address.get("phone"), "");
        Map<String, Object> visible = map("name", address.get("name"), "city_id", address.get("city_id"), "community_id", address.get("community_id"));
        if (Set.of("water", "gift").contains(order.get("kind")) || "community".equals(order.get("carrier_code"))) {
            for (String key : List.of("detail", "latitude", "longitude", "coord_system")) visible.put(key, address.get(key));
        } else {
            String name = Objects.toString(visible.get("name"), "");
            int length = SessionService.length(name);
            visible.put("name", name.isEmpty() ? "" : name.substring(0, name.offsetByCodePoints(0, 1)) + "*".repeat(Math.max(1, length - 1)));
            order.put("user_id", null);
        }
        visible.put("phone_masked", phone.length() >= 7 ? phone.substring(0, 3) + "****" + phone.substring(phone.length() - 4) : "***");
        order.put("address", visible);
        return order;
    }

    @Transactional(readOnly = true)
    public ApiResponse<PageVo<OrderVo>> list(Map<String, Object> user, String status, String kind, int pageNumber, int size) {
        return list(user, status, kind, pageNumber, size, false);
    }

    @Transactional(readOnly = true)
    public ApiResponse<PageVo<OrderVo>> list(Map<String, Object> user, String status, String kind, int pageNumber, int size, boolean followups) {
        Scope scope = scope(user);
        long total = mapper.countOrders(scope.role(), scope.owner(), status, kind);
        var rows = mapper.orderRows(scope.role(), scope.owner(), status, kind, size, (long) (pageNumber - 1) * size);
        var views = detailsForPage(rows, followups).stream().map(order -> present(order, user)).toList();
        return page(responseMapper.toViews(views, OrderVo.class), total, pageNumber, size);
    }

    public record Scope(String role, Object owner) {}

    public Scope scope(Map<String, Object> user) {
        String role = (String) user.get("role");
        Object owner = switch (role) {
            case "merchant" -> user.get("merchant_id");
            case "store" -> user.get("store_id");
            case "admin" -> null;
            default -> user.get("id");
        };
        return new Scope(role, owner);
    }

    public void expirePending() {
        if (mapper.hasExpiredOrder(now()) == null) return;
        db.transaction(() -> {
            List<Map<String, Object>> rows = mapper.expiredOrders(now());
            // A batch can touch several merchants. Match checkout's lock order across the
            // entire batch, even when the expiry order of two baskets is reversed.
            if (rows.size() > 1) {
                // Take every inventory actor lock before the first product in the batch.
                rows.stream().map(row -> (String) row.get("user_id")).distinct().sorted()
                        .forEach(mapper::lockInventoryActor);
                rows.stream().flatMap(row -> items(row.get("items")).stream())
                        .map(item -> (String) item.get("product_id")).distinct().sorted()
                        .forEach(mapper::lockProductStock);
            }
            rows.forEach(row -> cancel(map("id", row.get("user_id")), row.get("id"), true));
            return null;
        });
    }

    @Transactional(rollbackFor = Exception.class)
    public Map<String, Object> cancel(Map<String, Object> user, Object id, boolean expired) {
        Order order = requireOrder(id, true);
        if (!expired) access(user, order, true);
        String status = order.getStatus();
        if ("cancelled".equals(status)) return details(order);
        require("pending_payment".equals(status) || "gift".equals(order.getKind()) && "paid".equals(status),
                "ORDER_STATE", "仅未支付订单或未配送赠品可取消", 409);
        skuHandler.afterCancelOrder(order, items(order.getItems()));
        mapper.cancelOrder(id);
        events.emit("order.cancelled",id);
        mapper.releaseGiftClaim(id);
        db.audit(user.get("id"), expired ? "order.expire" : "order.cancel", "order", id, Map.of());
        return details(id);
    }

    public Map<String, Object> sandbox(Map<String, Object> user, String id) {
        Order order = requireOrder(id, true);
        access(user, order, true);
        Long expiry = order.getExpiresAt();
        require("pending_payment".equals(order.getStatus()) && expiry != null && expiry > now(),
                "ORDER_STATE", "订单不在待支付状态，无法模拟支付", 409);
        String mode = profitsharingMode();
        require(!mode.equals("wechat"), "PROFITSHARING_PAYMENT", "真实分账通道不能使用模拟付款", 409);
        prepareSandbox(order, mode);
        String reference = "sandbox:" + id;
        require(mapper.sandboxReferenceExists(reference) == null,
                "PAYMENT_REPLAY", "支付流水不可重复用于其他订单", 409);
        long amount = order.getTotalCents();
        mapper.confirmSandboxPayment(now(), reference, id);
        events.emit("payment.confirmed",id);
        entries("payment:" + id, id, List.of(List.of("external", "sandbox", -amount), List.of("escrow", id, amount)),
                "payment", "");
        items(order.getItems()).stream().sorted(Comparator.comparing(item -> (String) item.get("product_id")))
                .forEach(item -> mapper.increaseSalesCount(item.get("quantity"), item.get("product_id")));
        db.audit(null, "payment.confirmed", "order", id, map("provider", "sandbox", "reference", reference));
        return details(id);
    }

    public OrderVo paymentView(String id, String providerState) {
        Map<String, Object> payload = details(id);
        payload.put("provider_state", providerState);
        return responseMapper.toView(payload, OrderVo.class);
    }

    public Order markPaid(String id, String reference, String provider, long amount, boolean simulated) {
        Order order = requireOrder(id, true);
        if (order.getPaidAt() != null) {
            require(reference.equals(order.getPaidReference()) && provider.equals(order.getPaymentProvider()),
                    "PAYMENT_CONFLICT", "订单已由其他支付记录支付", 409);
            return order;
        }
        boolean pending = "pending_payment".equals(order.getStatus());
        boolean expired = pending && (order.getExpiresAt() == null || order.getExpiresAt() <= now());
        require(!simulated || pending && !expired, "ORDER_STATE", "订单不在待支付状态，无法模拟支付", 409);
        if (expired) {
            cancel(map("id", order.getUserId()), id, true);
            order = requireOrder(id, false);
        }
        boolean cancelled = "cancelled".equals(order.getStatus());
        require(pending || cancelled, "ORDER_STATE", "订单不在可接收付款状态", 409);
        require(amount == order.getTotalCents(), "PAYMENT_AMOUNT", "支付金额不一致", 409);
        require(mapper.paymentReferenceExists(provider, reference) == null,
                "PAYMENT_REPLAY", "支付流水不可重复用于其他订单", 409);
        mapper.confirmPayment(now(), reference, provider, id);
        events.emit(cancelled ? "payment.late" : "payment.confirmed",id);
        entries("payment:" + id, id, List.of(List.of("external", provider, -amount), List.of("escrow", id, amount)), "payment", "");
        if (cancelled) {
            queueLatePaymentRefund(id, reference, amount);
        } else {
            items(order.getItems()).stream().sorted(Comparator.comparing(item -> (String) item.get("product_id")))
                    .forEach(item -> mapper.increaseSalesCount(item.get("quantity"), item.get("product_id")));
        }
        db.audit(null, "payment.confirmed", "order", id, map("provider", provider, "reference", reference));
        return requireOrder(id, false);
    }

    private void queueLatePaymentRefund(String id, String reference, long amount) {
        Refund refund = new Refund();
        refund.setId(uid("rf_"));
        refund.setOrderId(id);
        refund.setReason("取消/超时后收到迟到支付，自动原路退款");
        refund.setType("refund");
        refund.setStatus("approved");
        refund.setOriginalStatus("cancelled");
        refund.setOriginalTotalCents(amount);
        refund.setCreatedAt(now());
        refund.setDecidedAt(now());
        refunds.insert(refund);
        mapper.linkLatePaymentRefund(id, refund.getId());
        Outbox job = new Outbox();
        job.setId(uid("out_"));
        job.setOperation("refund");
        job.setEntityId(refund.getId());
        job.setPayload(db.encode(map("refund_id", refund.getId(), "order_id", id, "amount_cents", amount,
                "paid_reference", reference, "reason", "late_payment")));
        job.setStatus("pending");
        job.setCreatedAt(now());
        outbox.insert(job);
        db.audit(null, "payment.late_refund_required", "order", id, Map.of());
    }

    public static String profitsharingMode() {
        String mode = System.getenv().getOrDefault("MALL_PROFITSHARING_PROVIDER", "disabled");
        return Set.of("mock", "wechat").contains(mode) ? mode : "disabled";
    }

    private void prepareSandbox(Order order, String mode) {
        String id = order.getId();
        Map<String, Object> existing = mapper.profitSharingRoute(id);
        if (existing != null) {
            if (!"disabled".equals(existing.get("mode"))) {
                require(!mode.equals("disabled"), "PROFITSHARING_DISABLED", "自动分账默认禁用；须先确认获准产品路线", 503);
                require(mode.equals(existing.get("mode")) && "SANDBOX_MERCHANT".equals(existing.get("mchid")),
                        "PROFITSHARING_MODE_CHANGED", "该订单分账通道、商户与AppID不可切换", 409);
            }
            return;
        }
        boolean mock = mode.equals("mock");
        String merchant = mock ? "SANDBOX_MERCHANT" : "";
        List<Object> snapshot = new ArrayList<>();
        if (mock) {
            Map<String, Object> savedRules = ruleSnapshot(id);
            Map<String, Object> config = savedRules == null ? db.settings() : savedRules;
            for (List<Object> allocation : allocations(order, order.getTotalCents(), config)) {
                String type = (String) allocation.get(0);
                Object owner = allocation.get(1);
                Object amount = allocation.get(2);
                if (number(amount) == 0) continue;
                Map<String, Object> receiver = mapper.profitSharingReceiver(type, owner);
                if (receiver == null) {
                    receiver = map("receiver_type", "MERCHANT_ID",
                            "account", type.equals("merchant") || type.startsWith("unallocated_") ? merchant : "SANDBOX_" + type + "_" + owner,
                            "name", "仅模拟接收方");
                }
                snapshot.add(map("owner_type", type, "owner_id", owner, "amount_cents", amount,
                        "receiver_type", receiver.get("receiver_type"), "account", receiver.get("account"), "name", receiver.get("name"),
                        "retained", "MERCHANT_ID".equals(receiver.get("receiver_type")) && merchant.equals(receiver.get("account")), "app_id", ""));
            }
        }
        mapper.insertProfitSharingOrder(id, mode, merchant, mock ? 10000 : 0, mock ? "DEVELOPMENT_SIMULATION_ONLY" : "", db.encode(snapshot), "S" + digest(id).substring(0, 31), snapshot.isEmpty() ? "disabled" : "prepared", now());
    }

    static boolean shippedByCourier(Order order) {
        return "shipped".equals(order.getStatus()) && Set.of("goods", "water", "gift").contains(order.getKind())
                && order.getCarrierCode() != null && !order.getCarrierCode().isBlank()
                && !"community".equals(order.getCarrierCode())
                && order.getTrackingNo() != null && !order.getTrackingNo().isBlank();
    }

    public Map<String, Object> receive(Map<String, Object> user, String id) {
        Order order = requireOrder(id, true);
        access(user, order, true);
        Integer tradeStatus = MallPricing.tradeStatus(order.getStatus());
        if (TradeOrderStatusEnum.isCompleted(tradeStatus)) return details(order);
        require(TradeOrderStatusEnum.isDelivered(tradeStatus) &&
                ("delivered".equals(order.getStatus()) || shippedByCourier(order)),
                "ORDER_STATE", "请在实际收到货物后确认收货；社区配送须先由配送员送达", 409);
        settle(order, "用户确认收货；缺失受益人金额列待分配");
        db.audit(user.get("id"), "order.receive", "order", id, Map.of());
        return details(id);
    }

    public void settle(Order order, String note) {
        String id = order.getId();
        Map<String, Object> current = db.settings();
        require(sessions.development() || flag(current.get("rules_confirmed")),
                "RULES_UNCONFIRMED", "经营分账规则尚未确认，暂不可结算", 409);
        Map<String, Object> savedRules = ruleSnapshot(id);
        Map<String, Object> config = savedRules == null ? current : savedRules;
        require(mapper.settlementExists(id) == null,
                "ALREADY_SETTLED", "订单已经结算，不能重新分账", 409);
        long amount = order.getPaidCents();
        require(RULES.subList(0, 4).stream().mapToLong(key -> number(config.get(key))).sum() == 10000,
                "RULES", "分账比例必须合计100%", 409);
        List<List<Object>> allocations = allocations(order, amount, config);
        List<List<Object>> lines = new ArrayList<>(allocations);
        lines.add(0, List.of("escrow", id, -amount));
        entries("settlement:" + id, id, lines, "settlement", note);
        mapper.insertSettlement(id, db.encode(allocations), amount, now());
        mapper.completeOrder(now(), now(), now(), id);
        enqueueProfitsharing(order);
        mapper.completeGiftClaim(id);
    }

    List<List<Object>> allocations(Order order, long amount, Map<?, ?> config) {
        long merchant = MallPricing.share(amount, number(config.get("merchant_bps")));
        long referral = MallPricing.share(amount, number(config.get("referral_bps")));
        long store = MallPricing.share(amount, number(config.get("store_bps")));
        String id = order.getId();
        Object referralId = order.getReferralUserId();
        Object storeId = order.getStoreId();
        return List.of(List.of("merchant", order.getMerchantId(), merchant),
                List.of("platform", "platform", amount - merchant - referral - store),
                List.of(referralId == null ? "unallocated_referral" : "referral", referralId == null ? id : referralId, referral),
                List.of(storeId == null ? "unallocated_store" : "store", storeId == null ? id : storeId, store));
    }

    void entries(String key, Object id, List<List<Object>> lines, String kind, String note) {
        require(lines.stream().mapToLong(line -> number(line.get(2))).sum() == 0, "LEDGER_BALANCE", "账本不平衡", 500);
        for (List<Object> line : lines) {
            mapper.insertLedgerEntry(uid("le_"), key, id, line.get(0), line.get(1), line.get(2), kind, note, now());
        }
    }

    private void enqueueProfitsharing(Order order) {
        String id = order.getId();
        Map<String, Object> row = mapper.findProfitSharingOrder(id);
        if (row == null || "disabled".equals(row.get("mode")) || !"prepared".equals(row.get("status"))) return;
        boolean mock = "mock".equals(row.get("mode"));
        require(mock || "wechat".equals(order.getPaymentProvider()),
                "PROFITSHARING_PAYMENT", "真实分账须有真实微信付款记录", 409);
        for (Map<String, Object> line : items(row.get("snapshot"))) {
            mapper.insertProfitSharingLine(id, line.get("owner_type"), line.get("owner_id"), line.get("receiver_type"), line.get("account"), line.get("amount_cents"), flag(line.get("retained")) ? "retained" : "pending");
        }
        mapper.queueProfitSharingOrder(now(), id);
        mapper.queueProfitSharing(uid("out_"), id, now());
        events.emit("share.queued",id);
        db.audit(null, "profitsharing.queued", "order", id, map("simulated", mock));
    }

    public void communityStore(Order order) {
        String address = order.getAddress();
        Object original = address == null || address.isEmpty() ? null : db.decode(address);
        Object community = original instanceof Map<?, ?> snapshot ? snapshot.get("community_id") : null;
        require(order.getStoreId() != null && mapper.hasCommunityStore(order.getStoreId(), order.getCityId(), community) != null,
                "COMMUNITY_STORE", "社区配送须关联当前地址所属的有效社区门店", 409);
    }

    public void inventory(Object product, long delta, String reason, Object actor, Object order) {
        skuHandler.updateSkuStock((String) product, delta, reason, actor, order);
    }

    public String payloadHash(Map<String, Object> payload) {
        try {
            return digest(json.writer(new PythonJsonPrinter()).writeValueAsString(payload));
        } catch (com.fasterxml.jackson.core.JsonProcessingException e) {
            throw new IllegalArgumentException("Cannot encode idempotency payload", e);
        }
    }

    private record SellerCart(String merchant, List<Map<String,Object>> items, MallPricing.Price price) {}
    private record Terms(String name, String kind, String merchant, String city, long price) {
        static Terms of(Map<String,Object> row) {
            return new Terms((String)row.get("name"), (String)row.get("kind"), (String)row.get("merchant_id"),
                    (String)row.get("city_id"), number(row.get("price_cents")));
        }
    }
    private record Settlement(Map<String,Object> address, String store, String referrer, List<SellerCart> carts,
                              Map<String,Terms> products) {}
    private record Allocation(Order order, List<Map<String,Object>> items) {}

    private String quoteHash(Settlement plan, String kind) {
        return payloadHash(map("kind", kind, "address", plan.address(), "store", plan.store(),
                "referrer", plan.referrer(), "sellers", plan.carts()));
    }

    @Transactional(readOnly = true)
    public Map<String,Object> settlement(Map<String,Object> user, Map<String,Object> payload, String kind) {
        var plan = calculate(user.get("id"),payload,kind);
        var groups = plan.carts().stream().map(cart -> map("merchant_id",cart.merchant(),
                "items",cart.items(),"quantity",cart.price().quantity(), "subtotal_cents",cart.price().subtotal(),
                "total_cents",cart.price().payable())).toList();
        return map("kind",kind,"groups",groups,"store_id",plan.store(),"quote_hash",quoteHash(plan,kind),
                "quantity",plan.carts().stream().mapToLong(c -> c.price().quantity()).sum(),
                "total_cents",plan.carts().stream().mapToLong(c -> c.price().payable()).sum());
    }

    @Transactional(rollbackFor = Exception.class, isolation = Isolation.READ_COMMITTED)
    public Map<String, Object> checkout(Map<String, Object> user, Map<String, Object> payload, String kind) {
        Object userId = user.get("id");
        Object key = payload.get("idempotency_key");
        require(key instanceof String s && SessionService.length(s) >= 8 && SessionService.length(s) <= 128,
                "IDEMPOTENCY_KEY", "请提供8至128位幂等键");
        String hash = payloadHash(payload);
        boolean gift = kind.equals("gift");
        String scope = gift ? "gift" : "orders";
        boolean fromCart = "goods".equals(kind) && Boolean.TRUE.equals(payload.get("from_cart"));
        // Use the same owner-first lock order as CustomerService before touching cart or foreign keys.
        if (fromCart) require(mapper.lockCartOwner(userId) != null, "UNAUTHENTICATED", "请重新登录", 401);
        mapper.claimCheckout(scope, userId, key, hash, now());
        Map<String, Object> record = mapper.findIdempotency(scope, userId, key);
        require(hash.equals(record.get("payload_hash")), "IDEMPOTENCY_CONFLICT", "同一幂等键不能用于不同请求", 409);
        if (!"".equals(record.get("response"))) {
            Map<String, Object> saved = db.object((String) record.get("response"));
            require(items(saved.get("orders")).stream().allMatch(order -> kind.equals(order.get("kind"))),
                    "IDEMPOTENCY_CONFLICT", "同一幂等键不能用于不同订单类型", 409);
            return saved;
        }
        var plan = calculate(userId,payload,kind);
        if (payload.containsKey("quote_hash")) {
            require(quoteHash(plan,kind).equals(payload.get("quote_hash")),
                    "QUOTE_CHANGED", "商品、价格或地址已发生变化，请重新确认订单", 409);
        }
        // Reject invalid carts before the extra settings query. Never call Redis under an SKU lock.
        var config = db.settings();
        if (fromCart) {
            // Lock in SKU order and keep units added by another device after the quote.
            Map<String, Long> basket = new TreeMap<>();
            for (var group : plan.carts()) {
                for (var item : group.items()) {
                    basket.put((String) item.get("product_id"), number(item.get("quantity")));
                }
            }
            basket.forEach((productId, quantity) -> {
                Long current = mapper.lockCartQuantity(userId, productId);
                require(current != null && current >= quantity, "CART_CHANGED", "购物车已修改，请刷新后重新结算", 409);
                int affected = current.equals(quantity) ? mapper.removeCartItem(userId, productId)
                        : mapper.reduceCartItem(userId, productId, quantity);
                require(affected == 1, "CART_CHANGED", "购物车已修改，请刷新后重新结算", 409);
            });
        }
        return saveOrders(userId,kind,scope,key,hash,plan,config);
    }

    private Settlement calculate(Object userId, Map<String,Object> payload, String kind) {
        boolean gift = "gift".equals(kind);
        var destination = mapper.checkoutDestination(payload.get("address_id"), userId);
        require(destination != null, "ADDRESS", "请使用本人有效收货地址", 403);
        // Take address, delivery coverage, store and referral from the same statement snapshot.
        // Never copy the joined columns into the customer's address or quote.
        var address = new LinkedHashMap<>(destination);
        Object city = address.get("city_id");
        require(address.remove("area_open") != null, "ADDRESS", "收货地区暂未开通");
        Object store = address.remove("area_store");
        require(!kind.equals("ticket") || store != null, "TICKET_STORE",
                "收货小区暂无服务门店，暂不能购买水票；可直接订水送货上门", 409);
        Object referrer = orderReferrer(userId, payload.get("referral_user_id"),
                address.remove("buyer_sales"), address.remove("buyer_parent"));

        Map<String, Long> quantities = new LinkedHashMap<>();
        for (Map<String, Object> item : items(payload.get("items"))) {
            long quantity = number(item.get("quantity"));
            quantities.merge((String) item.get("product_id"), quantity, Long::sum);
        }
        require(!quantities.isEmpty() && quantities.size() <= 100 && quantities.values().stream().allMatch(q -> q <= 10000),
                "ITEMS", "订单商品数量超限");
        Map<String,Terms> products = new TreeMap<>();
        Map<Object, List<Map<String, Object>>> grouped = new LinkedHashMap<Object, List<Map<String, Object>>>();
        quantities.forEach((id, quantity) -> {
            Map<String, Object> product = mapper.approvedProduct(id, false);
            require(product != null && product.get("active_merchant") != null,
                    "PRODUCT_UNAVAILABLE", "商品尚未通过审核、已下架或供应商已停用", 409);
            require(Objects.equals(product.get("city_id"), city), "CITY_SCOPE", "商品与收货城市不一致");
            require((kind.equals("goods") ? "goods" : "water").equals(product.get("kind")), "PRODUCT_KIND", "商品类型不符合订单入口");
            long stock = number(product.get("stock"));
            require(stock >= quantity, "OUT_OF_STOCK", "商品库存不足", 409);
            products.put(id, Terms.of(product));
            grouped.computeIfAbsent(product.get("merchant_id"), ignored -> new ArrayList<>()).add(map(
                    "product_id", id, "name", product.get("name"), "price_cents", gift ? 0 : product.get("price_cents"), "quantity", quantity));
        });

        var carts = grouped.entrySet().stream().map(g -> new SellerCart((String)g.getKey(),g.getValue(),
                MallPricing.quote(g.getValue()))).toList();
        return new Settlement(address,(String)store,(String)referrer,carts,Collections.unmodifiableMap(products));
    }

    private Map<String,Object> saveOrders(Object userId,String kind,String scope,Object key,String hash,Settlement plan,Map<String,Object> config) {
        boolean gift = "gift".equals(kind);
        String checkout = uid("co_");
        long combined = 0;
        List<Object> orders = new ArrayList<>();
        List<Allocation> allocations = new ArrayList<>();
        Map<String, Object> ruleSnapshot = map();
        RULES.forEach(rule -> ruleSnapshot.put(rule, config.get(rule)));
        for (SellerCart group : plan.carts()) {
            List<Map<String, Object>> orderItems = group.items();
            long total = group.price().payable();
            String id = uid("o_");
            Order order = new Order();
            order.setId(id);
            order.setNumber("M" + id.substring(2).toUpperCase(Locale.ROOT));
            order.setCheckoutId(checkout);
            order.setKind(kind);
            order.setUserId((String) userId);
            order.setMerchantId(group.merchant());
            order.setStoreId(plan.store());
            order.setCityId((String) plan.address().get("city_id"));
            order.setReferralUserId(plan.referrer());
            order.setAddress(db.encode(plan.address()));
            order.setItems(db.encode(orderItems));
            order.setTotalCents(total);
            order.setStatus(gift ? "paid" : "pending_payment");
            order.setCreatedAt(now());
            order.setExpiresAt(gift ? null : now() + number(config.get("payment_expiry_seconds")));
            order.setPaidAt(gift ? now() : null);
            order.setPaymentProvider(gift ? "gift" : null);
            order.setPaidCents(0L);
            allocations.add(new Allocation(order, orderItems));
            orderDao.insert(order);
            events.emit("order.created",id);
            mapper.insertRuleSnapshot(id, db.encode(ruleSnapshot));
            if (gift) mapper.reserveGiftClaim(id, userId);
            // A new order cannot yet have a review, refund or logistics events. Avoid re-reading these
            // tables plus the order and rule snapshot while other buyers wait for the same inventory.
            var created = responseMapper.toDatabaseFields(order);
            created.put("address",plan.address());
            created.put("items",orderItems);
            created.put("rule_snapshot",ruleSnapshot);
            created.put("refund",null);
            created.put("payment_method_name",PAYMENT_NAMES.getOrDefault(Objects.toString(order.getPaymentProvider(),""),""));
            created.put("logistics_events",List.of());
            if ("ticket".equals(kind)) created.put("ticket",map("quantity",group.price().quantity(),
                    "redeemed",0L,"voided",0L,"remaining",0L));
            orders.add(created);
            db.audit(userId, "order.create", "order", id, map("checkout_id", checkout, "total_cents", total));
            combined += total;
        }
        Map<String, Object> response = map("orders", orders, "checkout_id", checkout, "total_cents", combined);
        require(mapper.saveCheckout(scope, userId, key, hash, db.encode(response)) == 1,
                "CHECKOUT_CONFLICT", "下单记录已变化，请核对订单", 409);

        // Order, audit, outbox, cart and replay writes are still uncommitted. A changed listing or
        // failed decrement rolls everything back. All baskets take their row locks in the same order.
        Map<String,Long> stock = new HashMap<>();
        plan.products().forEach((id, terms) -> {
            var latest = mapper.approvedProduct(id, true);
            require(latest != null && latest.get("active_merchant") != null,
                    "PRODUCT_UNAVAILABLE", "商品已下架或供应商已停用", 409);
            require(terms.equals(Terms.of(latest)), "QUOTE_CHANGED", "商品或价格已变化，请重新确认订单", 409);
            stock.put(id, number(latest.get("stock")));
        });
        for (Allocation allocation : allocations) {
            skuHandler.beforeOrderCreate(allocation.order(), allocation.items(), stock);
        }
        return response;
    }

    public Map<String, Object> replay(String scope, Object user, Object key, String hash) {
        Map<String, Object> record = mapper.findIdempotency(scope, user, key);
        if (record == null) return null;
        require(hash.equals(record.get("payload_hash")), "IDEMPOTENCY_CONFLICT", "同一幂等键不能用于不同请求", 409);
        return db.object((String) record.get("response"));
    }

    public void saveReplay(String scope, Object user, Object key, String hash, Map<String, Object> output) {
        mapper.insertIdempotency(scope, user, key, hash, db.encode(output), now());
    }

    private Object orderReferrer(Object user, Object requested, Object sales, Object parent) {
        boolean empty = requested == null || Boolean.FALSE.equals(requested) || "".equals(requested)
                || requested instanceof Number n && n.doubleValue() == 0
                || requested instanceof Collection<?> c && c.isEmpty() || requested instanceof Map<?, ?> m && m.isEmpty();
        Object referrer = empty ? (sales == null ? parent : sales) : requested;
        if (referrer != null) {
            require(referrer instanceof String && !referrer.equals(user)
                    && mapper.leveledReferrerId(referrer) != null,
                    "REFERRAL", "推荐人无效");
            require(referrer.equals(sales) || referrer.equals(parent), "REFERRAL", "只能采用已绑定推荐关系", 403);
        }
        return referrer;
    }
}
