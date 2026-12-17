package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.FollowupMapper;
import cn.jianyun.mall.mapper.StoreManagementMapper;
import cn.jianyun.mall.mapper.StoreMapper;
import cn.jianyun.mall.mapper.UserMapper;
import cn.jianyun.mall.model.Order;
import cn.jianyun.mall.model.Store;
import cn.jianyun.mall.model.User;
import cn.jianyun.mall.request.StoreManagementRequests;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.AdminRows.StoreVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.StoreManagementResponses.*;
import cn.jianyun.mall.vo.WorkbenchVo;
import com.baomidou.mybatisplus.core.conditions.update.LambdaUpdateWrapper;
import com.baomidou.mybatisplus.core.toolkit.Wrappers;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.Map;
import java.util.Objects;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.*;

@Service
@RequiredArgsConstructor
public class StoreManagementService {
    private final DataStore db;
    private final StoreMapper stores;
    private final UserMapper users;
    private final FollowupMapper followups;
    private final StoreManagementMapper queries;
    private final WorkbenchService workbench;
    private final OrderService orders;
    private final ResponseMapper responses;

    public StoreVo profile(Map<String, Object> user) {
        Map<String, Object> fields = storeFields(store(user));
        fields.put("phone", user.get("phone"));
        return responses.store(fields);
    }

    public StoreVo patch(Map<String, Object> user, StoreManagementRequests.Profile body) {
        body.validate();
        return db.transaction(() -> {
            Store row = store(user);
            String id = row.getId();
            String actor = (String) user.get("id");
            LambdaUpdateWrapper<Store> update = Wrappers.<Store>lambdaUpdate().eq(Store::getId, id);
            if (body.has("name")) update.set(Store::getName, body.name());
            if (body.has("phone")) users.update(null, Wrappers.<User>lambdaUpdate().eq(User::getId, actor).set(User::getPhone, body.phone()));
            if (body.has("latitude") || body.has("longitude")) {
                StoreManagementRequests.Point point = body.point();
                update.set(Store::getLatitude, point.latitude()).set(Store::getLongitude, point.longitude())
                        .set(Store::getCoordSystem, point.system());
            }
            Map<String, Object> profile = db.object(row.getProfile());
            for (String key : List.of("note", "service", "address", "description")) {
                if (body.has(key)) profile.put(key, body.profile(key));
            }
            update.set(Store::getProfile, db.encode(profile));
            stores.update(null, update);
            db.audit(actor, "store.profile", "store", id, Map.of());
            return responses.store(storeFields(stores.selectById(id)));
        });
    }

    public Overview overview(Map<String, Object> user) {
        Store row = store(user);
        OrderTotals totals = queries.orders(row.getId());
        WorkbenchVo.Earnings earnings = workbench.earnings(user);
        return new Overview(responses.store(storeFields(row)), totals.orderCount(), totals.revenueCents(), earnings.balanceCents(),
                totals.pendingOrders(), earnings);
    }

    public ApiResponse<PageVo<Customer>> customers(Map<String, Object> user) {
        return page(queries.customers(store(user).getId()).stream()
                .map(row -> new Customer(row.userId(), row.name(), row.orderCount(), mask(row.phone()), true)).toList());
    }

    public Followup followup(Map<String, Object> user, String orderId, StoreManagementRequests.Followup body) {
        requireStore(user);
        String note = body.note();
        return db.transaction(() -> {
            Order order = orders.requireOrder(orderId, false);
            require(Objects.equals(order.getStoreId(), user.get("store_id")), "FORBIDDEN", "无权跟进其他门店订单", 403);
            cn.jianyun.mall.model.Followup row = new cn.jianyun.mall.model.Followup();
            row.setId(uid("fu_"));
            row.setOrderId(orderId);
            row.setActorId((String) user.get("id"));
            row.setNote(note);
            row.setCreatedAt(now());
            followups.insert(row);
            db.audit(row.getActorId(), "store.followup", "order", orderId, map("note", note));
            return new Followup(row.getId(), orderId, row.getActorId(), note, row.getCreatedAt());
        });
    }

    private Store store(Map<String, Object> user) {
        requireStore(user);
        Store row = stores.selectById((String) user.get("store_id"));
        require(row != null && flag(row.getActive()), "STORE", "门店未开通", 403);
        return row;
    }

    private static void requireStore(Map<String, Object> user) {
        require("store".equals(user.get("role")), "FORBIDDEN", "当前角色无权执行此操作", 403);
    }

    private Map<String, Object> storeFields(Store row) {
        Map<String, Object> fields = db.object(row.getProfile());
        fields.putAll(map("id", row.getId(), "name", row.getName(), "city_id", row.getCityId(), "community_id", row.getCommunityId(),
                "active", row.getActive(), "latitude", row.getLatitude(), "longitude", row.getLongitude(), "coord_system", row.getCoordSystem(),
                "buyout_status", row.getBuyoutStatus(), "ticket_code", row.getTicketCode()));
        return fields;
    }

    private static String mask(String phone) {
        return phone == null || phone.length() < 7 ? "***" : phone.substring(0, 3) + "****" + phone.substring(phone.length() - 4);
    }
}
