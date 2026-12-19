package cn.jianyun.mall.service;

import cn.jianyun.mall.mapper.DashboardMapper;
import cn.jianyun.mall.request.DashboardQuery;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.DashboardVo;
import org.springframework.stereotype.Service;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.utils.Api.*;

@Service
public class DashboardService {
    private static final Map<String, String> STATUS = Map.of(
            "pending_payment", "待付款", "paid", "已付款", "shipped", "已发货", "delivering", "配送中",
            "delivered", "已送达", "completed", "已完成", "refund_pending", "售后中", "refunded", "已退款", "cancelled", "已取消");
    private static final Map<String, String> KIND = Map.of("goods", "商城商品", "water", "社区订水", "ticket", "水票", "gift", "满赠赠水");
    private static final Map<String, String> ALLOCATION = Map.of(
            "merchant", "商家货款", "platform", "平台收入", "referral", "推广提成", "unallocated_referral", "推广待分配",
            "store", "门店分成", "unallocated_store", "门店待分配");
    private static final List<String> TIERS = List.of("业务员", "业务经理", "个体合伙人", "有限公司合伙人", "公司副总", "城市总");
    private final DashboardMapper mapper;
    private final ResponseMapper responses;

    public DashboardService(DashboardMapper mapper, ResponseMapper responses) {
        this.mapper = mapper;
        this.responses = responses;
    }

    public DashboardVo dashboard(DashboardQuery query) {
        require(query.city().isEmpty() || mapper.cityExists(query.city()) != null, "CITY", "城市不存在", 404);
        long span = query.upper() - query.lower();
        return new DashboardVo(query.from().toString(), query.to().toString(), query.city(), now(),
                summary(query.lower(), query.upper(), query.city()), summary(query.lower() - span, query.lower(), query.city()),
                responses.toView(mapper.todo(), DashboardVo.Todo.class), daily(query),
                responses.toViews(labels(mapper.statuses(query), "status", STATUS), DashboardVo.Status.class),
                responses.toViews(labels(mapper.kinds(query), "kind", KIND), DashboardVo.Kind.class),
                responses.toViews(mapper.products(query), DashboardVo.Product.class),
                responses.toViews(mapper.cities(query), DashboardVo.City.class),
                responses.toViews(labels(mapper.allocation(query), "type", ALLOCATION), DashboardVo.Allocation.class),
                sellers(query), hours(query));
    }

    private DashboardVo.Summary summary(long lower, long upper, String city) {
        Map<String, Object> row = mapper.summary(lower, upper, city);
        long orders = number(row.get("billable_orders"));
        long paid = number(row.get("paid_orders"));
        long cents = number(row.get("paid_cents"));
        row.put("avg_order_cents", paid == 0 ? 0 : cents / paid);
        row.put("pay_rate", orders == 0 ? 0
                : new BigDecimal((double) paid / orders).setScale(4, RoundingMode.HALF_EVEN));
        return responses.toView(row, DashboardVo.Summary.class);
    }

    private List<DashboardVo.Day> daily(DashboardQuery query) {
        Map<String, Map<String, Object>> rows = new LinkedHashMap<>();
        for (LocalDate day = query.from(); !day.isAfter(query.to()); day = day.plusDays(1)) {
            rows.put(day.toString(), map("day", day.toString()));
        }
        for (List<Map<String, Object>> source : List.of(mapper.dailyOrders(query), mapper.dailyUsers(query),
                mapper.dailyWater(query), mapper.dailyTickets(query))) {
            for (Map<String, Object> row : source) {
                Map<String, Object> day = rows.get(row.get("day"));
                if (day != null) day.putAll(row);
            }
        }
        return responses.toViews(rows.values(), DashboardVo.Day.class);
    }

    private List<Map<String, Object>> labels(List<Map<String, Object>> rows, String key, Map<String, String> labels) {
        for (Map<String, Object> row : rows) {
            String code = (String) row.get(key);
            row.put("label", labels.getOrDefault(code, code));
        }
        return rows;
    }

    private List<DashboardVo.Seller> sellers(DashboardQuery query) {
        List<Map<String, Object>> rows = mapper.sellers(query);
        for (Map<String, Object> row : rows) {
            Number tier = (Number) row.get("tier");
            long level = tier == null ? -1 : tier.longValue();
            row.put("tier_name", level >= 0 && level < TIERS.size() ? TIERS.get((int) level) : "");
        }
        return responses.toViews(rows, DashboardVo.Seller.class);
    }

    private List<DashboardVo.Hour> hours(DashboardQuery query) {
        List<DashboardVo.Hour> hours = new ArrayList<>(24);
        for (int hour = 0; hour < 24; hour++) hours.add(new DashboardVo.Hour(hour, 0, 0));
        for (DashboardVo.Hour hour : responses.toViews(mapper.hours(query), DashboardVo.Hour.class)) {
            hours.set(hour.hour(), hour);
        }
        return hours;
    }
}
