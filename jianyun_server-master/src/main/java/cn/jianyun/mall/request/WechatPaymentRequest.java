package cn.jianyun.mall.request;

import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ObjectNode;

import static cn.jianyun.mall.utils.Api.query;

public final class WechatPaymentRequest extends JsonRequest {
    @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
    public WechatPaymentRequest(ObjectNode fields) { super(fields); }

    public String mode() {
        allowOnly("mode", "wx_code");
        JsonNode value = node("mode");
        query(value == null || value.isTextual());
        return value == null ? "native" : value.textValue();
    }

    public String wxCode() {
        JsonNode value = node("wx_code");
        query(value == null || value.isNull() || value.isTextual() && value.textValue().codePointCount(0, value.textValue().length()) <= 512);
        return value == null ? null : value.textValue();
    }
}
