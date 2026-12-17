package cn.jianyun.mall.service;

import cn.jianyun.mall.model.Order;
import cn.jianyun.mall.mapper.FulfillmentMapper;
import cn.jianyun.mall.request.CommerceRequests.ShipmentRequest;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.OrderVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.dao.DataStore;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Service;

import java.util.Locale;
import java.util.Map;
import java.util.Objects;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.*;

@Service
public class FulfillmentService {
    private final DataStore db;
    private final FulfillmentMapper persistence;
    private final ResponseMapper responseMapper;
    private final SessionService auth;
    private final OrderService orders;

    public FulfillmentService(DataStore db, SessionService auth, OrderService orders, ResponseMapper responseMapper, FulfillmentMapper persistence) {
        this.db = db;
        this.persistence = persistence;
        this.responseMapper = responseMapper;
        this.auth = auth;
        this.orders = orders;
    }

    public ApiResponse<PageVo<OrderVo>> merchantOrders(String status, int page,
                          int size, boolean fulfillmentOnly,
                          HttpServletRequest request, HttpServletResponse response) {
        pagination(page, size, Integer.MAX_VALUE);
        return orders.list(role("merchant", request, response), status, fulfillmentOnly ? "physical" : "", page, size);
    }

    public ApiResponse<OrderVo> ship(String id, ShipmentRequest body,
                HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = role("merchant", request, response);
        String carrierInput = body.carrierCode().toLowerCase(Locale.ROOT);
        String carrier = Map.of("sf", "shunfeng", "yd", "yunda", "zto", "zhongtong").getOrDefault(carrierInput, carrierInput);
        require(carrier.matches("[a-z0-9]{1,40}"), "CARRIER", "请填写承运商小写接口代码，如ems、youzhengguonei");
        String tracking = body.trackingNo();
        boolean community = carrier.equals("community");
        if (community) require(tracking.isEmpty(), "TRACKING", "社区配送无需承运快递单号");
        else require(tracking.matches("[A-Za-z0-9-]{6,32}"), "TRACKING", "请输入6至32位有效承运单号");
        return db.transaction(() -> {
            Order order = orders.requireOrder(id, true);
            require(Objects.equals(order.getMerchantId(), user.get("merchant_id")), "FORBIDDEN", "订单不属于当前供应商", 403);
            require(!"ticket".equals(order.getKind()), "ORDER_KIND", "线上水票在门店核销，无需发货", 409);
            if (community) orders.communityStore(order);
            if ("shipped".equals(order.getStatus()) && tracking.equals(order.getTrackingNo()) && carrier.equals(order.getCarrierCode())) {
                return data(orders.view(order));
            }
            require("paid".equals(order.getStatus()), "ORDER_STATE", "订单尚未付款或已发货/退款", 409);
            persistence.markCarrierShipped(tracking, carrier, id);
            event(id, user.get("id"), community ? "商家确认已交付社区配送，等待本城配送员接单" : "商家录入承运单号；外部轨迹以物流服务返回为准");
            db.audit(user.get("id"), "order.ship", "order", id, map("carrier_code", carrier, "tracking_no", tracking));
            return data(responseMapper.toView(orders.details(id), OrderVo.class));
        });
    }

    public ApiResponse<PageVo<OrderVo>> storeOrders(String status, int page,
                       int size, boolean fulfillmentOnly,
                       HttpServletRequest request, HttpServletResponse response) {
        pagination(page, size, Integer.MAX_VALUE);
        return orders.list(role("store", request, response), status, fulfillmentOnly ? "physical" : "", page, size, true);
    }

    public ApiResponse<OrderVo> dispatch(String id, HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = role("store", request, response);
        return db.transaction(() -> {
            Order order = orders.requireOrder(id, true);
            require(Objects.equals(order.getStoreId(), user.get("store_id")), "FORBIDDEN", "只能交付本门店订单", 403);
            require("water".equals(order.getKind()) || "gift".equals(order.getKind()), "ORDER_KIND", "门店仅交付水和赠水订单", 409);
            orders.communityStore(order);
            if ("shipped".equals(order.getStatus()) && "community".equals(order.getCarrierCode())) {
                return data(orders.view(order, user));
            }
            require("paid".equals(order.getStatus()), "ORDER_STATE", "订单尚未付款或已交付/退款", 409);
            persistence.markCommunityShipped(id);
            event(id, user.get("id"), "门店确认已交付社区配送，等待本城配送员接单");
            db.audit(user.get("id"), "store.dispatch", "order", id, Map.of());
            return data(responseMapper.toView(orders.present(orders.details(id), user), OrderVo.class));
        });
    }

    private void event(Object order, Object user, String note) {
        persistence.insertShippedEvent(uid("de_"), order, user, note, now());
    }

    private Map<String, Object> role(String role, HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = auth.current(request, response);
        require(role.equals(user.get("role")), "FORBIDDEN", "当前角色无权执行此操作", 403);
        return user;
    }
}
