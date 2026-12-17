package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.*;
import cn.jianyun.mall.model.*;
import cn.jianyun.mall.request.RefundDecisionRequest;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.OrderVo;
import cn.jianyun.mall.vo.RefundDecisionVo;
import cn.jianyun.mall.vo.RefundVo;
import com.baomidou.mybatisplus.core.toolkit.Wrappers;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.math.BigInteger;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Map;
import java.util.Objects;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.*;

@Service
@RequiredArgsConstructor
public class RefundDecisionService {
    private final DataStore db;
    private final OrderService orders;
    private final SessionService sessions;
    private final RefundMapper refunds;
    private final OrderMapper orderMapper;
    private final RefundTransitionMapper queries;
    private final TicketVoidMapper voids;
    private final SettlementMapper settlements;
    private final CompensationMapper compensations;
    private final OutboxMapper outbox;
    private final ProfitSharingOrderMapper sharingOrders;
    private final OrderWorkflowMapper workflow;
    private final ResponseMapper responses;

    public RefundDecisionVo decide(String admin, String id, RefundDecisionRequest body) {
        String note = body.note();
        return db.transaction(() -> {
            Refund row = refund(id);
            Order order = orders.requireOrder(row.getOrderId(), true);
            boolean approve = body.approve();
            if (List.of("approved", "refunded", "processing").contains(row.getStatus())) {
                require(approve, "REFUND_STATE", "退款已审批不可再次拒绝", 409);
                return view(row, order);
            }
            require("requested".equals(row.getStatus()), "REFUND_STATE", "退款不在待审批状态", 409);
            row.setNote(note);
            row.setDecidedAt(now());
            if (approve) {
                approve(row, order, body.compensation(), note);
            } else {
                row.setStatus("rejected");
                refunds.updateById(row);
                orderStatus(order.getId(), row.getOriginalStatus());
            }
            db.audit(admin, approve ? "refund.approve" : "refund.reject", "refund", id, map("note", note));
            return view(refund(id), orders.requireOrder(order.getId(), false));
        });
    }

    private void approve(Refund row, Order order, long compensation, String note) {
        boolean counterfeit = "counterfeit".equals(row.getType());
        require(counterfeit || compensation == 0, "COMPENSATION", "普通退款不能自动变为赔付");
        if (counterfeit) {
            long expected = expected(row, order);
            require(compensation <= expected, "COMPENSATION", "批准赔偿不得超过订单快照规则；超限须走独立规则确认流程");
            require(compensation == expected || !note.isBlank(), "COMPENSATION_REASON", "偏离约定赔偿金额须填写审批理由");
        }
        require(compensation == 0 || sessions.development() || flag(db.settings().get("rules_confirmed")),
                "RULES_UNCONFIRMED", "赔偿规则尚未确认", 409);
        row.setApprovedCompensationCents(compensation);
        row.setStatus("approved");
        refunds.updateById(row);
        if ("ticket".equals(order.getKind())) voidTickets(row, order);
        queue("refund", row.getId(), map("refund_id", row.getId(), "order_id", order.getId(), "amount_cents", amount(row, order),
                "paid_reference", order.getPaidReference()));
        if (compensation > 0) compensation(row, order, compensation);
        String provider = order.getPaymentProvider();
        boolean sandbox = "sandbox".equals(provider);
        if (sandbox && sessions.development() || "alipay_sim".equals(provider) || "bankcard_sim".equals(provider)) {
            guard(order.getId());
            markRefunded(row, order, (sandbox ? "sandbox-refund:" : "sim-refund:") + row.getId());
        }
    }

    public RefundDecisionVo find(String id) {
        Refund row = refund(id);
        return view(row, orders.requireOrder(row.getOrderId(), false));
    }

    private Refund refund(String id) {
        Refund row = refunds.selectById(id);
        require(row != null, "NOT_FOUND", "退款不存在", 404);
        return row;
    }

    private long expected(Refund row, Order order) {
        if (!"counterfeit".equals(row.getType())) return 0;
        return row.getOriginalTotalCents() * number(orders.rulesFor(order.getId()).get("counterfeit_multiplier"));
    }

    long amount(Refund row, Order order) {
        TicketVoid ticket = voids.selectById(order.getId());
        return ticket != null && row.getId().equals(ticket.getRefundId()) ? ticket.getRefundCents() : row.getOriginalTotalCents();
    }

    private void voidTickets(Refund row, Order order) {
        String id = order.getId();
        List<OrderVo.ItemVo> items = orders.view(order).items();
        long total = items.stream().mapToLong(OrderVo.ItemVo::quantity).sum();
        long redeemed = queries.redeemed(id);
        long remaining = total - redeemed;
        require(remaining > 0, "TICKET_REDEEMED", "水票已全部核销，不能退款", 409);
        long paid = order.getPaidCents();
        long amount = paid;
        if (redeemed > 0) {
            amount = items.size() == 1 ? Math.min(paid, items.get(0).priceCents() * remaining)
                    : BigInteger.valueOf(paid).multiply(BigInteger.valueOf(remaining)).divide(BigInteger.valueOf(total)).longValueExact();
        }
        if (voids.selectById(id) == null) {
            TicketVoid ticket = new TicketVoid();
            ticket.setOrderId(id);
            ticket.setRefundId(row.getId());
            ticket.setVoidedQuantity(remaining);
            ticket.setRedeemedQuantity(redeemed);
            ticket.setRefundCents(amount);
            ticket.setConsumedCents(paid - amount);
            ticket.setCreatedAt(now());
            voids.insert(ticket);
        }
        db.audit(null, "ticket.void", "order", id, map("refund_id", row.getId(), "voided", remaining, "redeemed", redeemed, "refund_cents", amount));
    }

    void guard(String id) {
        ProfitSharingOrder row = sharingOrders.selectById(id);
        if (row == null || "disabled".equals(row.getMode())) return;
        String status = row.getStatus();
        require(row.getLeaseUntil() <= now() && !List.of("submitting", "processing").contains(status),
                "PROFITSHARING_RECONCILIATION", "分账结果未核清，退款任务保留待重试", 409);
        if ("review_required".equals(status)) {
            require(!queries.sharingLineExists(id, "pending"), "PROFITSHARING_RECONCILIATION", "仍有分账接收方结果待核对", 409);
        }
        require(!queries.sharingLineExists(id, "paid"), "PROFITSHARING_RETURN_REQUIRED",
                "先回退商户分账；个人分账不支持回退，须另核对退款资金来源", 409);
        if (List.of("queued", "prepared").contains(status)) {
            sharingOrders.update(null, Wrappers.<ProfitSharingOrder>lambdaUpdate().eq(ProfitSharingOrder::getOrderId, id)
                    .set(ProfitSharingOrder::getStatus, "cancelled"));
            queries.cancelPendingSharingLines(id);
            complete("profitsharing", id);
        }
    }

    void markRefunded(Refund row, Order order, String reference) {
        String id = order.getId();
        if ("refunded".equals(row.getStatus())) {
            require(reference.equals(row.getProviderReference()), "REFUND_CONFLICT", "退款回调流水不一致", 409);
            return;
        }
        require(List.of("approved", "processing").contains(row.getStatus()), "REFUND_STATE", "退款尚未获批准", 409);
        TicketVoid ticket = voids.selectById(id);
        if (ticket != null && row.getId().equals(ticket.getRefundId()) && ticket.getConsumedCents() > 0) {
            partialTicket(order, ticket);
        } else {
            reverse(order, row);
        }
        row.setStatus("refunded");
        row.setProviderReference(reference);
        refunds.updateById(row);
        orderStatus(id, "refunded");
        complete("refund", row.getId());
        db.audit(null, "refund.confirmed", "refund", row.getId(), map("provider_reference", reference));
    }

    private void partialTicket(Order order, TicketVoid ticket) {
        String id = order.getId();
        long consumed = ticket.getConsumedCents();
        long amount = ticket.getRefundCents();
        require(consumed + amount == order.getPaidCents(), "LEDGER_BALANCE", "水票退款金额与实付不一致", 500);
        require(settlements.selectById(id) == null, "ALREADY_SETTLED", "订单已经结算，不能重新分账", 409);
        List<List<Object>> allocations = orders.allocations(order, consumed, orders.rulesFor(id));
        List<List<Object>> lines = new ArrayList<>();
        lines.add(List.of("escrow", id, -consumed));
        lines.addAll(allocations);
        orders.entries("settlement:" + id, id, lines, "settlement", "水票部分核销：已核销部分结算");
        workflow.insertSettlement(id, db.encode(allocations), consumed, now());
        orders.entries("refund:" + id, id, List.of(List.of("escrow", id, -amount), List.of("external", order.getPaymentProvider(), amount)),
                "refund", "未核销水票退款并作废");
        List<OrderVo.ItemVo> items = orders.view(order).items();
        if (items.size() == 1) {
            String product = items.get(0).productId();
            orders.inventory(product, ticket.getVoidedQuantity(), "退款作废水票恢复库存", order.getUserId(), id);
            workflow.increaseSalesCount(-ticket.getVoidedQuantity(), product);
        }
    }

    private void reverse(Order order, Refund row) {
        String id = order.getId();
        Settlement settled = settlements.selectById(id);
        List<List<Object>> lines = new ArrayList<>();
        if (settled == null) {
            lines.add(List.of("escrow", id, -order.getPaidCents()));
        } else {
            require(!flag(settled.getReversed()), "REFUND_STATE", "原分账已冲正", 409);
            List<?> stored = (List<?>) db.decode(settled.getAllocations());
            for (Object value : stored) {
                List<?> allocation = (List<?>) value;
                lines.add(List.of(allocation.get(0), allocation.get(1), -number(allocation.get(2))));
            }
            settlements.update(null, Wrappers.<Settlement>lambdaUpdate().eq(Settlement::getOrderId, id).set(Settlement::getReversed, 1));
        }
        lines.add(List.of("external", order.getPaymentProvider(), order.getPaidCents()));
        orders.entries("refund:" + id, id, lines, "refund", settled == null ? "" : "原实付退款及原分配冲正");
        for (OrderVo.ItemVo item : orders.view(order).items().stream().sorted(Comparator.comparing(OrderVo.ItemVo::productId)).toList()) {
            if ("paid".equals(row.getOriginalStatus())) {
                orders.inventory(item.productId(), item.quantity(), "订单取消/退款恢复库存", order.getUserId(), id);
            }
            if (!"cancelled".equals(row.getOriginalStatus())) workflow.increaseSalesCount(-item.quantity(), item.productId());
        }
    }

    private void orderStatus(String id, String status) {
        orderMapper.update(null, Wrappers.<Order>lambdaUpdate().eq(Order::getId, id).set(Order::getStatus, status));
    }

    private void compensation(Refund row, Order order, long cents) {
        if (!compensations.exists(Wrappers.<Compensation>lambdaQuery().eq(Compensation::getRefundId, row.getId()))) {
            Compensation item = new Compensation();
            item.setId(uid("comp_"));
            item.setRefundId(row.getId());
            item.setAmountCents(cents);
            item.setStatus("pending_payment");
            item.setCreatedAt(now());
            compensations.insert(item);
        }
        queue("compensation", row.getId(), map("refund_id", row.getId(), "amount_cents", cents, "user_id", order.getUserId()));
    }

    private void queue(String kind, String id, Map<String, Object> payload) {
        if (outbox.exists(Wrappers.<Outbox>lambdaQuery().eq(Outbox::getOperation, kind).eq(Outbox::getEntityId, id))) return;
        Outbox row = new Outbox();
        row.setId(uid("out_"));
        row.setOperation(kind);
        row.setEntityId(id);
        row.setPayload(db.encode(payload));
        row.setStatus("pending");
        row.setCreatedAt(now());
        outbox.insert(row);
    }

    private void complete(String operation, String id) {
        outbox.update(null, Wrappers.<Outbox>lambdaUpdate().eq(Outbox::getOperation, operation).eq(Outbox::getEntityId, id)
                .set(Outbox::getStatus, "completed"));
    }

    RefundDecisionVo view(Refund row, Order order) {
        Map<String, Object> fields = responses.toDatabaseFields(row);
        fields.put("amount_cents", amount(row, order));
        fields.put("expected_compensation_cents", expected(row, order));
        return new RefundDecisionVo(responses.toView(fields, RefundVo.class), orders.view(order));
    }
}
