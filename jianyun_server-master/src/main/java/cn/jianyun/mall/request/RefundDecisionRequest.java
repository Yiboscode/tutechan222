package cn.jianyun.mall.request;

import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ObjectNode;

import static cn.jianyun.mall.utils.Api.*;

public final class RefundDecisionRequest extends JsonRequest {
    @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
    public RefundDecisionRequest(ObjectNode fields) { super(fields); }

    public boolean approve() {
        JsonNode raw = node("approve");
        require(raw != null && raw.isBoolean(), "VALIDATION", "approve须为布尔值");
        return raw.booleanValue();
    }

    public String note() { return textValue(valueOr("note", ""), "note", 0, 2000); }

    public long compensation() {
        JsonNode raw = node("approved_compensation_cents");
        if (raw == null || raw.isNull() || raw.isBoolean() && !raw.booleanValue()
                || raw.isTextual() && raw.textValue().isEmpty() || raw.isNumber() && raw.doubleValue() == 0
                || raw.isContainerNode() && raw.isEmpty()) return 0;
        require(raw.isIntegralNumber() && raw.canConvertToLong() && raw.longValue() >= 0 && raw.longValue() <= 100_000_000_000L,
                "COMPENSATION", "赔偿金额无效");
        return raw.longValue();
    }
}
