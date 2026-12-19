package cn.jianyun.mall.service;

import cn.jianyun.mall.model.Order;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.OrderVo;
import cn.jianyun.mall.vo.OrderVo.DeliveryStatsVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.DeliveryMapper;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Service;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.Map;
import java.util.Objects;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.*;

@Service
public class DeliveryService {
    private final DeliveryMapper mapper;
    private final DataStore db;
    private final ResponseMapper responseMapper;
    private final SessionService auth;
    private final OrderService orders;

    public DeliveryService(DataStore db, SessionService auth, OrderService orders, DeliveryMapper mapper, ResponseMapper responseMapper) {
        this.db = db;
        this.responseMapper = responseMapper;
        this.mapper = mapper;
        this.auth = auth;
        this.orders = orders;
    }

    public ApiResponse<PageVo<OrderVo>> tasks(String status, HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = rider(request, response);
        String state = Map.of("available", "shipped", "accepted", "delivering", "completed", "delivered").getOrDefault(status, status);
        return page(mapper.taskIds(user.get("city_id"), user.get("id"), state).stream()
                .map(orders::details)
                .filter(row -> row.get("rider_id") == null || user.get("id").equals(row.get("rider_id")))
                .map(row -> responseMapper.toView(availableView(row),OrderVo.class)).toList());
    }

    private Map<String, Object> availableView(Map<String, Object> order) {
        if (order.get("rider_id") != null) return order;
        Map<?, ?> address = (Map<?, ?>) order.get("address");
        order.put("address", map("city_id", address.get("city_id"), "community_id", address.get("community_id"),
                "coord_system", address.get("coord_system"), "latitude", round(address.get("latitude")), "longitude", round(address.get("longitude"))));
        order.put("user_id", null);
        return order;
    }

    private Object round(Object coordinate) {
        return coordinate == null ? null : new BigDecimal(((Number) coordinate).doubleValue()).setScale(3, RoundingMode.HALF_EVEN);
    }

    public ApiResponse<OrderVo> accept(String id, HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = rider(request, response);
        Object rider = user.get("id");
        return db.transaction(() -> {
            Order order = orders.requireOrder(id, true);
            require(Objects.equals(user.get("city_id"), order.getCityId()), "CITY_SCOPE", "无权访问其他城市数据", 403);
            require("community".equals(order.getCarrierCode()), "TASK_KIND", "该订单由承运快递配送，不属于社区配送任务", 409);
            orders.communityStore(order);
            if (rider.equals(order.getRiderId()) && "delivering".equals(order.getStatus())) return data(orders.view(order));
            require("shipped".equals(order.getStatus()) && order.getRiderId() == null,
                    "TASK_TAKEN", "任务已被接取或不在待配送状态", 409);
            require(mapper.acceptTask(rider, id)==1,"TASK_TAKEN","任务已被接取",409);
            if (mapper.reopenReleasedTask(rider, id, now()) == 0) {
                mapper.createAcceptedProof(rider, id, now());
            }
            event(id, rider, "accepted", "配送员已接单", "delivery.accept");
            return data(responseMapper.toView(orders.details(id), OrderVo.class));
        });
    }

    public ApiResponse<OrderVo> complete(String id, HttpServletRequest request, HttpServletResponse response) {
        Map<String,Object> user = rider(request,response);
        Object rider = user.get("id");
        return db.transaction(() -> {
            Order order = orders.requireOrder(id, true);
            require(rider.equals(order.getRiderId()) && Objects.equals(user.get("city_id"),order.getCityId()),
                    "FORBIDDEN", "只能完成本人接取的同城任务", 403);
            Object state = order.getStatus();
            if ("delivered".equals(state) || "completed".equals(state)) return data(orders.view(order));
            require("delivering".equals(state), "ORDER_STATE", "任务不在配送中", 409);
            require(mapper.markDelivered(id)==1,"PROOF_REQUIRED","请在骑手工作台完成签到和签收",409);
            event(id, rider, "delivered", "配送员确认送达，等待用户收货", "delivery.complete");
            return data(responseMapper.toView(orders.details(id), OrderVo.class));
        });
    }

    public ApiResponse<DeliveryStatsVo> stats(HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = rider(request, response);
        Object id = user.get("id");
        return data(new DeliveryStatsVo(mapper.availableCount(user.get("city_id")),
                mapper.countDelivering(id),
                mapper.countDelivered(id)));
    }

    public ApiResponse<PageVo<OrderVo>> records(HttpServletRequest request, HttpServletResponse response) {
        Object id = rider(request, response).get("id");
        return page(mapper.deliveredOrderIds(id).stream()
                .map(row -> responseMapper.toView(orders.details(row.get("order_id")), OrderVo.class)).toList());
    }

    private void event(Object order, Object rider, String event, String note, String action) {
        mapper.insertDeliveryEvent(uid("de_"), order, rider, event, note, now());
        db.audit(rider, action, "order", order, Map.of());
    }

    private Map<String, Object> rider(HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = auth.current(request, response);
        require("rider".equals(user.get("role")), "FORBIDDEN", "当前角色无权执行此操作", 403);
        return user;
    }
}
