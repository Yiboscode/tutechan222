package cn.jianyun.mall.request;

import cn.jianyun.mall.utils.Api;
import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.util.List;
import java.util.Map;
import java.util.Set;

import static cn.jianyun.mall.utils.Api.require;

public final class ManagementRequests {
    private ManagementRequests() {}

    public static final class CityWriteRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public CityWriteRequest(ObjectNode fields) { super(fields); }

        public String name() { return text("name", 1, 200); }
        public String nameOr(String existing) { return Api.textValue(valueOr("name", existing), "name", 1, 200); }
        public boolean activeOr(boolean existing) { return Api.bool(selectedFields("active"), "active", existing); }
    }

    public static final class CommunityWriteRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public CommunityWriteRequest(ObjectNode fields) { super(fields); }

        public String cityId() { return text("city_id", 1, 200); }
        public boolean activeOr(boolean existing) { return Api.bool(selectedFields("active"), "active", existing); }
        public Map<String, Object> changes() { return selectedFields("city_id", "name", "latitude", "longitude"); }
    }

    public static final class ProductReviewRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public ProductReviewRequest(ObjectNode fields) { super(fields); }

        public boolean approve() {
            Object value = value("approve");
            require(value instanceof Boolean, "VALIDATION", "approve须为布尔值");
            return (Boolean) value;
        }
        public Object reviewNote() { return valueOr("note", ""); }
    }

    public static final class ProductStatusRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public ProductStatusRequest(ObjectNode fields) { super(fields); }

        public String status() {
            Object value = value("status");
            require("offline".equals(value) || "approved".equals(value), "STATUS", "只支持上下架状态");
            return (String) value;
        }
        public ProductReviewRequest relisting() {
            ObjectNode fields = com.fasterxml.jackson.databind.node.JsonNodeFactory.instance.objectNode();
            fields.put("approve", true);
            if (supplied("note")) fields.set("note", node("note"));
            else fields.put("note", "重新上架审核");
            return new ProductReviewRequest(fields);
        }
    }

    public static final class SettingsUpdateRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public SettingsUpdateRequest(ObjectNode fields) { super(fields); }

        public Map<String, Object> changes() {
            allowOnly("rules_confirmed", "merchant_bps", "platform_bps", "referral_bps", "store_bps",
                    "counterfeit_multiplier", "water_gift_every", "session_seconds", "payment_expiry_seconds",
                    "buyout_price_cents", "video_min_seconds", "video_max_seconds");
            return suppliedFields();
        }
    }

    public static final class PermissionsUpdateRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public PermissionsUpdateRequest(ObjectNode fields) { super(fields); }

        public Map<String, List<String>> changes(Set<String> permissions) {
            Map<String, Object> fields = suppliedFields();
            require(fields.keySet().stream().allMatch(key -> key.matches("[0-5]")), "PERMISSION", "等级键须为0至5");
            require(fields.values().stream().allMatch(value -> value instanceof List<?> list
                    && list.stream().allMatch(item -> item instanceof String name && permissions.contains(name))),
                    "PERMISSION", "权限不在已支持能力白名单");
            Map<String, List<String>> result = new java.util.LinkedHashMap<>();
            fields.forEach((key, values) -> result.put(key, ((List<?>) values).stream().map(String.class::cast).toList()));
            return result;
        }
    }
}
