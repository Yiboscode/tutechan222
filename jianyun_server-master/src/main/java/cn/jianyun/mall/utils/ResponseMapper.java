package cn.jianyun.mall.utils;

import cn.jianyun.mall.vo.AdminRows.MerchantVo;
import cn.jianyun.mall.vo.AdminRows.StoreVo;
import cn.jianyun.mall.vo.PermissionsVo;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.PropertyNamingStrategies;
import org.springframework.stereotype.Component;

import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

@Component
public class ResponseMapper {
    private static final Set<String> MERCHANT_COLUMNS = Set.of("id", "name", "city_id", "source", "status");
    private static final Set<String> STORE_COLUMNS = Set.of("id", "name", "city_id", "community_id", "active",
            "latitude", "longitude", "coord_system", "buyout_status", "ticket_code");
    private final ObjectMapper json;
    private final ObjectMapper databaseFields;

    public ResponseMapper(ObjectMapper json) {
        this.json = json.copy().disable(DeserializationFeature.FAIL_ON_UNKNOWN_PROPERTIES);
        this.databaseFields = json.copy().setPropertyNamingStrategy(PropertyNamingStrategies.SNAKE_CASE);
    }

    public Map<String, Object> toDatabaseFields(cn.jianyun.mall.model.Order order) {
        return databaseFields.convertValue(order, new TypeReference<>() {});
    }

    public Map<String, Object> toDatabaseFields(cn.jianyun.mall.model.User user) {
        return databaseFields.convertValue(user, new TypeReference<>() {});
    }

    public Map<String, Object> toDatabaseFields(cn.jianyun.mall.model.Product product) {
        return databaseFields.convertValue(product, new TypeReference<>() {});
    }

    public Map<String, Object> toDatabaseFields(cn.jianyun.mall.model.Withdrawal withdrawal) {
        return databaseFields.convertValue(withdrawal, new TypeReference<>() {});
    }

    public Map<String, Object> toDatabaseFields(cn.jianyun.mall.model.Refund refund) {
        return databaseFields.convertValue(refund, new TypeReference<>() {});
    }

    public <T> T toView(Map<String, Object> row, Class<T> type) {
        return row == null ? null : json.convertValue(row, type);
    }

    public <T> List<T> toViews(Collection<Map<String, Object>> rows, Class<T> type) {
        return rows.stream().map(row -> toView(row, type)).toList();
    }

    public PermissionsVo permissions(Object permissions) {
        Map<String, List<String>> byTier = json.convertValue(permissions, new TypeReference<Map<String, List<String>>>() {});
        return new PermissionsVo(byTier);
    }

    public MerchantVo merchant(Map<String, Object> row) {
        MerchantVo base = toView(row, MerchantVo.class);
        return new MerchantVo(base.id(), base.name(), base.cityId(), base.source(), base.status(), extras(row, MERCHANT_COLUMNS));
    }

    public StoreVo store(Map<String, Object> row) {
        StoreVo base = toView(row, StoreVo.class);
        return new StoreVo(base.id(), base.name(), base.cityId(), base.communityId(), base.active(), base.latitude(),
                base.longitude(), base.coordSystem(), base.buyoutStatus(), base.ticketCode(), extras(row, STORE_COLUMNS));
    }

    private Map<String, JsonNode> extras(Map<String, Object> row, Set<String> columns) {
        Map<String, JsonNode> extras = new LinkedHashMap<>();
        row.forEach((key, value) -> {
            if (!columns.contains(key)) extras.put(key, json.valueToTree(value));
        });
        return extras;
    }
}
