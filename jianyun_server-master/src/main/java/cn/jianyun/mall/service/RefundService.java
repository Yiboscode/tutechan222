package cn.jianyun.mall.service;

import cn.jianyun.mall.request.CommerceRequests.RefundRequest;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.RefundVo;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.OrderWorkflowMapper;
import cn.jianyun.mall.mapper.RefundMapper;
import cn.jianyun.mall.mapper.MediaMapper;
import cn.jianyun.mall.mapper.OrderMapper;
import cn.jianyun.mall.model.Order;
import cn.jianyun.mall.model.Refund;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.Map;
import java.util.Set;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.*;

@Service
public class RefundService {
    private final DataStore db;
    private final ResponseMapper responseMapper;
    private final OrderWorkflowMapper mapper;
    private final SessionService auth;
    private final OrderService orders;
    private final RefundMapper refundMapper;
    private final MediaMapper mediaMapper;
    private final OrderMapper orderMapper;

    public RefundService(DataStore db, SessionService auth, OrderService orders, OrderWorkflowMapper mapper,
                         ResponseMapper responseMapper, RefundMapper refundMapper, MediaMapper mediaMapper, OrderMapper orderMapper) {
        this.db = db;
        this.responseMapper = responseMapper;
        this.mapper = mapper;
        this.auth = auth;
        this.orders = orders;
        this.refundMapper = refundMapper;
        this.mediaMapper = mediaMapper;
        this.orderMapper = orderMapper;
    }

    public ApiResponse<RefundVo> create(String id, RefundRequest body,
                  HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = auth.current(request, response);
        String reason = body.reason();
        String type = body.type();
        List<?> evidence = body.evidence();
        return db.transaction(() -> {
            Order order = orders.requireOrder(id, true);
            require(order.getUserId().equals(user.get("id")), "FORBIDDEN", "只能操作本人订单", 403);
            Refund existing = refundMapper.findByOrderId(id);
            require(existing == null || "rejected".equals(existing.getStatus()), "ORDER_STATE", "当前状态不能申请退款", 409);
            String kind = order.getKind();
            String status = order.getStatus();
            require(!"gift".equals(kind), "GIFT_REFUND", "赠品不产生现金退款；未发货可取消");
            Long expectedRefund = order.getPaidCents();
            if ("ticket".equals(kind)) {
                require("paid".equals(status), "TICKET_REFUND_STATE", "水票已全部核销或订单不在可退款状态", 409);
                Map<String, Object> ticket = orders.ticketBalance(order);
                require(number(ticket.get("remaining")) > 0, "TICKET_REDEEMED", "没有可退款的未核销水票", 409);
                expectedRefund = orders.ticketRefund(order, number(ticket.get("redeemed")));
                require("refund".equals(type), "TICKET_REFUND_TYPE", "水票订单只能申请普通退款");
            }
            require(Set.of("paid", "shipped", "delivering", "delivered", "completed").contains(status),
                    "ORDER_STATE", "当前状态不能申请退款", 409);
            String actor = (String) user.get("id");
            for (Object media : evidence) {
                require(media instanceof String, "EVIDENCE", "退款证据标识须为文本");
                require(mediaMapper.ownedBy((String) media, actor), "MEDIA_OWNER", "退款证据必须属于本人", 403);
            }
            Refund refund = existing == null ? new Refund() : existing;
            refund.setReason(reason);
            refund.setType(type);
            refund.setEvidenceMediaIds(db.encode(evidence));
            refund.setOriginalStatus(status);
            refund.setCreatedAt(now());
            if (existing == null) {
                refund.setId(uid("rf_"));
                refund.setOrderId(id);
                refund.setOriginalTotalCents(order.getPaidCents());
                refundMapper.insert(refund);
            } else {
                refundMapper.reopen(refund);
            }
            orderMapper.markRefundPending(id, refund.getId());
            db.audit(actor, "refund.request", "refund", refund.getId(), Map.of());
            Refund saved = refundMapper.selectById(refund.getId());
            return data(new RefundVo(saved.getId(), saved.getOrderId(), saved.getReason(), saved.getType(), saved.getEvidenceMediaIds(),
                    saved.getStatus(), saved.getOriginalStatus(), saved.getOriginalTotalCents(), saved.getApprovedCompensationCents(),
                    saved.getNote(), saved.getCreatedAt(), saved.getDecidedAt(), saved.getProviderReference(), expectedRefund, null, null));
        });
    }

    public ApiResponse<PageVo<RefundVo>> list(String status, int page,
                int size,
                HttpServletRequest request, HttpServletResponse response) {
        pagination(page, size, Integer.MAX_VALUE);
        Map<String, Object> user = auth.current(request, response);
        OrderService.Scope scope = orders.scope(user);
        long total = mapper.countRefunds(scope.role(), scope.owner(), status);
        List<Map<String, Object>> rows = mapper.refundOrders(scope.role(), scope.owner(), status, size, (long) (page - 1) * size);
        List<RefundVo> refunds = orders.detailsForPage(rows, false).stream().map(row -> {
            @SuppressWarnings("unchecked")
            Map<String, Object> refund = (Map<String, Object>) row.get("refund");
            refund.put("order_number", row.get("number"));
            return responseMapper.toView(refund, RefundVo.class);
        }).toList();
        return page(refunds, total, page, size);
    }
}
