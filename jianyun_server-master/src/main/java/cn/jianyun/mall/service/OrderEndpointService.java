package cn.jianyun.mall.service;

import cn.jianyun.mall.model.Order;
import cn.jianyun.mall.mapper.OrderWorkflowMapper;
import cn.jianyun.mall.request.CommerceRequests.GoodsCheckoutRequest;
import cn.jianyun.mall.request.CommerceRequests.ReviewRequest;
import cn.jianyun.mall.request.CommerceRequests.TicketOrderRequest;
import cn.jianyun.mall.request.CommerceRequests.WaterOrderRequest;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.OrderVo;
import cn.jianyun.mall.vo.OrderVo.CheckoutVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.request.CheckoutRequest;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Service;

import java.util.Map;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.utils.Api.*;

@Service
public class OrderEndpointService {
    private final DataStore db;
    private final OrderWorkflowMapper persistence;
    private final ResponseMapper responseMapper;
    private final SessionService auth;
    private final OrderService orders;

    public OrderEndpointService(DataStore db, SessionService auth, OrderService orders, ResponseMapper responseMapper, OrderWorkflowMapper persistence) {
        this.db = db;
        this.persistence = persistence;
        this.responseMapper = responseMapper;
        this.auth = auth;
        this.orders = orders;
    }

    public ApiResponse<PageVo<OrderVo>> list(String status, String kind,
                int page, int size,
                HttpServletRequest request, HttpServletResponse response) {
        pagination(page, size, Integer.MAX_VALUE);
        return orders.list(auth.current(request, response), status, kind, page, size);
    }

    public ApiResponse<OrderVo> detail(String id, HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = auth.current(request, response);
        Order order = orders.requireOrder(id, false);
        orders.access(user, order, false);
        return data(orders.view(order, user));
    }

    public ApiResponse<Map<String,Object>> settlement(String kind, Map<String,Object> body,
                                                      HttpServletRequest request, HttpServletResponse response) {
        var user = auth.current(request, response);
        return data(orders.settlement(user, CheckoutRequest.preview(kind,body).payload(), kind));
    }

    public ApiResponse<CheckoutVo> create(GoodsCheckoutRequest body, HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = auth.current(request, response);
        return checkout(user, body.checkout(), "goods");
    }

    public ApiResponse<CheckoutVo> water(WaterOrderRequest body, HttpServletRequest request, HttpServletResponse response) {
        return checkout(auth.current(request, response), body.checkout(), "water");
    }

    public ApiResponse<CheckoutVo> tickets(TicketOrderRequest body, HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = auth.current(request, response);
        return checkout(user, body.checkout(), "ticket");
    }

    private ApiResponse<CheckoutVo> checkout(Map<String, Object> user, CheckoutRequest request, String kind) {
        orders.expirePending();
        return data(responseMapper.toView(orders.checkout(user, request.payload(), kind), CheckoutVo.class));
    }

    public ApiResponse<OrderVo> cancel(String id, HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = auth.current(request, response);
        return data(responseMapper.toView(orders.cancel(user, id, false), OrderVo.class));
    }

    public ApiResponse<OrderVo> sandbox(String id, HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = auth.current(request, response);
        require(auth.development(), "SANDBOX_DISABLED", "生产环境禁止模拟支付", 403);
        return db.transaction(() -> data(responseMapper.toView(orders.sandbox(user, id), OrderVo.class)));
    }

    public ApiResponse<OrderVo> receive(String id, HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = auth.current(request, response);
        return db.transaction(() -> data(responseMapper.toView(orders.receive(user, id), OrderVo.class)));
    }

    public ApiResponse<OrderVo> review(String id, ReviewRequest body,
                  HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = auth.current(request, response);
        Map<String, Object> review = map("rating", body.rating(), "content", body.content(), "created_at", now());
        return db.transaction(() -> {
            Order order = orders.requireOrder(id, true);
            orders.access(user, order, true);
            require("completed".equals(order.getStatus()), "ORDER_STATE", "仅已完成订单可评价", 409);
            require(order.getReview() == null || order.getReview().isEmpty() || db.decode(order.getReview()) == null, "REVIEW_EXISTS", "订单已经评价", 409);
            persistence.saveReview(db.encode(review), id);
            return data(responseMapper.toView(orders.details(id), OrderVo.class));
        });
    }
}
