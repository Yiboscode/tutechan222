package cn.jianyun.mall.request;

import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ObjectNode;

import static cn.jianyun.mall.utils.Api.*;

public final class FinanceWriteRequests {
    private FinanceWriteRequests() {}

    public static final class Withdraw extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public Withdraw(ObjectNode fields) { super(fields); }

        public long amount() { return integer("amount_cents", 1, 100_000_000_000L); }
        public String key() { return text("idempotency_key", 8, 128); }
    }

    public static final class Decision extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public Decision(ObjectNode fields) { super(fields); }

        public boolean approve() {
            JsonNode node = node("approve");
            require(node != null && node.isBoolean(), "VALIDATION", "approve须为布尔值");
            return node.booleanValue();
        }
        public String note() { return textValue(valueOr("note", ""), "note", 0, 2000); }
    }

    public static final class Manual extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public Manual(ObjectNode fields) { super(fields); }

        public boolean confirmed() { return bool(selectedFields("confirm_manual"), "confirm_manual", false); }
        public String reference() { return text("reference", 6, 128); }
        public String proof() { return text("proof_media_id", 1, 200); }
        public String note() { return text("note", 5, 2000); }
    }
}
