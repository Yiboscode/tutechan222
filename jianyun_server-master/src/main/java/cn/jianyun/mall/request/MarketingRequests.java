package cn.jianyun.mall.request;

import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ObjectNode;

import static cn.jianyun.mall.utils.Api.*;

public final class MarketingRequests {
    private MarketingRequests() {}

    public static final class Join extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public Join(ObjectNode fields) { super(fields); }

        public String referral() { return optional("referral_code"); }
        public String city() { return optional("city_id"); }

        private String optional(String key) {
            JsonNode node = node(key);
            if (node == null || node.isNull() || node.isTextual() && node.textValue().isEmpty() || node.isBoolean() && !node.booleanValue()
                    || node.isNumber() && node.doubleValue() == 0 || node.isContainerNode() && node.isEmpty()) return null;
            return text(key, 1, 200);
        }
    }

    public static final class License extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public License(ObjectNode fields) { super(fields); }

        public String kind() {
            Object raw = value("kind");
            require("individual".equals(raw) || "company".equals(raw), "LICENSE_KIND", "执照类型无效");
            return (String) raw;
        }
        public String number() { return text("number", 5, 100); }
        public String mediaId() { return text("media_id", 1, 200); }
    }

    public static final class Review extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public Review(ObjectNode fields) { super(fields); }

        public boolean approve() {
            JsonNode raw = node("approve");
            require(raw != null && raw.isBoolean(), "VALIDATION", "approve须为布尔值");
            return raw.booleanValue();
        }
        public String note() { return textValue(valueOr("note", ""), "note", 0, 2000); }
    }

    public static final class Promote extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public Promote(ObjectNode fields) { super(fields); }
    }
}
