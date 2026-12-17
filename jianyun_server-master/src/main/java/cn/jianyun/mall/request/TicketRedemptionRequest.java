package cn.jianyun.mall.request;

import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.databind.node.ObjectNode;

public final class TicketRedemptionRequest extends JsonRequest {
    @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
    public TicketRedemptionRequest(ObjectNode fields) { super(fields); }

    public void validateFields() { allowOnly("code", "quantity", "idempotency_key"); }
    public String code() { return text("code", 4, 64); }
    public long quantity() { return integer("quantity", 1, 100); }
    public String idempotencyKey() { return text("idempotency_key", 8, 128); }
}
