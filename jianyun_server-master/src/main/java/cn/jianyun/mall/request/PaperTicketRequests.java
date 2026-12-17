package cn.jianyun.mall.request;

import cn.jianyun.mall.utils.Api;
import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.databind.node.ObjectNode;

public final class PaperTicketRequests {
    private PaperTicketRequests() {}

    public static final class Batch extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public Batch(ObjectNode fields) { super(fields); }
        public void validate() { allowOnly("store_id", "product_id", "quantity", "hotline", "terms", "note", "idempotency_key"); }
        public String idempotencyKey() { return supplied("idempotency_key") ? text("idempotency_key",8,128) : null; }
        public String storeId() { return text("store_id", 1, 200); }
        public String productId() { return text("product_id", 1, 200); }
        public long quantity() { return integer("quantity", 1, 500); }
        public String hotline() { return Api.textValue(valueOr("hotline", ""), "hotline", 0, 40); }
        public String terms(String fallback) { return Api.textValue(valueOr("terms", fallback), "terms", 0, 600); }
        public String note() { return Api.textValue(valueOr("note", ""), "note", 0, 200); }
    }

    public static final class Redeem extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public Redeem(ObjectNode fields) { super(fields); }
        public void validate() { allowOnly("code", "note"); }
        public String code() { return node("code") == null ? null : node("code").textValue(); }
        public String note() { return Api.textValue(valueOr("note", ""), "note", 0, 200); }
    }

    public static final class VoidTicket extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public VoidTicket(ObjectNode fields) { super(fields); }
        public String reason() { return text("reason", 2, 200); }
    }
}
