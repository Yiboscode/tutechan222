package cn.jianyun.mall.service;

import java.util.List;
import java.util.Map;
import cn.jianyun.mall.request.CommerceRequests.GiftRedemptionRequest;
import cn.jianyun.mall.request.CommerceRequests.LegacyTicketRedemptionRequest;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.TicketResponses.WaterVo;
import cn.jianyun.mall.vo.OrderVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.WaterMapper;
import cn.jianyun.mall.utils.Api;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Service;


import static cn.jianyun.mall.utils.Api.*;

@Service
public class WaterService {
    private static final String FLOW_CHANGED = "水票改为由门店或送水员核销：请在「社区订水 → 我的水票」出示核销码，由门店或送水员扫码";
    private final WaterMapper mapper;
    private final DataStore db;
    private final ResponseMapper responseMapper;
    private final SessionService auth;
    private final ProductViews products;
    private final OrderService orders;

    public WaterService(WaterMapper mapper, DataStore db, SessionService auth, ProductViews products, OrderService orders, ResponseMapper responseMapper) {
        this.db = db;
        this.responseMapper = responseMapper;
        this.mapper = mapper;
        this.auth = auth;
        this.products = products;
        this.orders = orders;
    }

    public ApiResponse<WaterVo> water(HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = auth.current(request, response);
        Object city = user.get("city_id");
        Object id = user.get("id");
        List<Map<String, Object>> visible = mapper.availableProducts(city);
        List<Map<String, Object>> recent = mapper.recentWaterOrders(id).stream().map(row -> orders.details(row.get("id"))).toList();
        List<Map<String, Object>> redemptions = mapper.recentRedemptions(id);
        Map<String, Object> tickets = orders.ticketSummary(id);
        tickets.put("redemptions", redemptions);
        return data(responseMapper.toView(map("products", products.views(visible), "progress", orders.waterProgress(id),
                "orders", recent, "tickets", tickets), WaterVo.class));
    }

    public ApiResponse<OrderVo> redeem(GiftRedemptionRequest body, HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = auth.current(request, response);
        Map<String, Object> payload = map("address_id", body.addressId(), "idempotency_key", body.idempotencyKey());
        return data(responseMapper.toView(db.transaction(() -> orders.redeemWater(user, payload)), OrderVo.class));
    }

    public ApiResponse<Void> oldLookup(String code, HttpServletRequest request, HttpServletResponse response) {
        query(SessionService.length(code) <= 64);
        auth.current(request, response);
        throw new Api.Error("TICKET_FLOW_CHANGED", FLOW_CHANGED, 410);
    }

    public ApiResponse<Void> oldRedemption(LegacyTicketRedemptionRequest body, HttpServletRequest request, HttpServletResponse response) {
        auth.current(request, response);
        throw new Api.Error("TICKET_FLOW_CHANGED", FLOW_CHANGED, 410);
    }
}
