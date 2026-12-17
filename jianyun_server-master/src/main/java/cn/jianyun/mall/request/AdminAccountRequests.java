package cn.jianyun.mall.request;

import cn.jianyun.mall.service.Locations;
import cn.jianyun.mall.utils.Api;
import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ObjectNode;

import java.util.List;

import static cn.jianyun.mall.utils.Api.*;

public final class AdminAccountRequests {
    private AdminAccountRequests() {}

    public static final class Create extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public Create(ObjectNode fields) { super(fields); }

        public String username() { return text("username", 3, 64); }
        public String password() { return optionalPassword(node("password")); }
        public String name() { return text("name", 1, 200); }
        public String cityId(boolean required) { return required || value("city_id") != null && !"".equals(value("city_id")) ? text("city_id", 1, 200) : null; }
        public String communityId() { return nullableId(value("community_id"), "COMMUNITY", "小区不属于该城市或未开通"); }
        public String ownerName(String fallback) {
            return value("owner_name") instanceof String name && !name.strip().isEmpty() ? text("owner_name", 1, 200) : fallback;
        }
        public String source() { return textValue(valueOr("source", ""), "source", 0, 500); }
        public String status() { return merchantStatus(valueOr("status", "approved")); }
        public String role() { return accountRole(valueOr("role", "user"), "商家/门店账号请通过主体开户入口创建"); }
        public String phone() {
            if (!supplied("phone")) return "";
            return Api.phone(selectedFields("phone"));
        }
        public Point point() { return coordinates(value("latitude"), value("longitude")); }
    }

    public static final class Patch extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public Patch(ObjectNode fields) { super(fields); }

        public void merchant() { allowOnly("name", "source", "status", "city_id", "phone"); }
        public void store() { allowOnly("name", "city_id", "community_id", "active", "latitude", "longitude"); }
        public void user() { allowOnly("name", "phone", "active", "city_id", "role", "sales_user_id"); }
        public boolean has(String key) { return supplied(key); }
        public List<String> keys() { return suppliedFields().keySet().stream().sorted().toList(); }
        public String name(int max) { return text("name", 1, max); }
        public String merchantCity() { return text("city_id", 1, 200); }
        public String city() {
            Object raw = value("city_id");
            require(raw == null || raw instanceof String, "CITY", "城市不存在或未开通");
            return (String) raw;
        }
        public String community() { return nullableId(value("community_id"), "COMMUNITY", "小区不属于该城市或未开通"); }
        public String source() { return text("source", 0, 500); }
        public String status() { return merchantStatus(value("status")); }
        public String role() { return accountRole(value("role"), "不能脱离主体映射任意改变商家/门店角色"); }
        public boolean active(boolean old) { return bool(selectedFields("active"), "active", old); }
        public String merchantPhone() { return Api.phone(selectedFields("phone")); }
        public String userPhone() { return text("phone", 0, 100); }
        public String seller() {
            Object raw = value("sales_user_id");
            require(raw == null || raw instanceof String, "SALES_USER", "专属业务员无效");
            return (String) raw;
        }
        public Point point(Double lat, Double lng) {
            return coordinates(valueOr("latitude", lat), valueOr("longitude", lng));
        }
    }

    public static final class Reset extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public Reset(ObjectNode fields) { super(fields); }
        public String password() { return optionalPassword(node("password")); }
    }

    public static final class Buyout extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public Buyout(ObjectNode fields) { super(fields); }
        public boolean confirm() { return bool(selectedFields("confirm"), "confirm", false); }
        public String note() { return textValue(valueOr("note", ""), "note", 0, 2000); }
        public String proof() {
            Object raw = value("proof_media_id");
            require(raw == null || raw instanceof String, "BUYOUT_PROOF", "须提供管理员本人上传的私有付款核验凭证(kind=license)", 409);
            return (String) raw;
        }
    }

    private static String optionalPassword(JsonNode node) {
        if (node == null || node.isNull() || node.isTextual() && node.textValue().isEmpty()
                || node.isBoolean() && !node.booleanValue() || node.isNumber() && node.doubleValue() == 0
                || node.isContainerNode() && node.isEmpty()) return null;
        require(node.isTextual(), "PASSWORD_POLICY", "密码须为10至128个字符");
        return node.textValue();
    }

    private static String nullableId(Object raw, String code, String message) {
        if (raw == null || "".equals(raw)) return null;
        require(raw instanceof String, code, message);
        return (String) raw;
    }

    private static String merchantStatus(Object status) {
        require(status != null && List.of("pending", "approved", "rejected", "inactive").contains(status), "STATUS", "供应商状态无效");
        return (String) status;
    }

    private static String accountRole(Object role, String error) {
        require(role != null && List.of("user", "rider", "admin").contains(role), "ROLE", error);
        return (String) role;
    }

    public record Point(Double latitude, Double longitude) {}

    private static Point coordinates(Object latitude, Object longitude) {
        Locations.coordinates(map("latitude", latitude, "longitude", longitude));
        return new Point(latitude == null ? null : ((Number) latitude).doubleValue(),
                longitude == null ? null : ((Number) longitude).doubleValue());
    }
}
