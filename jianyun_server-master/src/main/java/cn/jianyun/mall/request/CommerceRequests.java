package cn.jianyun.mall.request;

import cn.jianyun.mall.model.Address;
import cn.jianyun.mall.utils.Api;
import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.util.List;

import static cn.jianyun.mall.utils.Api.require;

public final class CommerceRequests {
    private CommerceRequests() {}

    public static final class AddressWriteRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public AddressWriteRequest(ObjectNode fields) { super(fields); }

        public AddressRequest resolve(Address existing) {
            return AddressRequest.from(suppliedFields(), existing);
        }
        public void validateFields() { AddressRequest.validateFields(suppliedFields()); }
    }

    public static final class CartAddRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public CartAddRequest(ObjectNode fields) { super(fields); }

        public String productId() { return text("product_id", 1, 200); }
        public long quantity() { return integer("quantity", 1, 10000); }
    }

    public static final class CartQuantityRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public CartQuantityRequest(ObjectNode fields) { super(fields); }

        public long quantity() { return integer("quantity", 1, 10000); }
    }

    public static final class GoodsCheckoutRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public GoodsCheckoutRequest(ObjectNode fields) { super(fields); }

        public CheckoutRequest checkout() { return CheckoutRequest.goods(suppliedFields()); }
    }

    public static final class WaterOrderRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public WaterOrderRequest(ObjectNode fields) { super(fields); }

        public CheckoutRequest checkout() { return CheckoutRequest.water(suppliedFields()); }
    }

    public static final class TicketOrderRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public TicketOrderRequest(ObjectNode fields) { super(fields); }

        public CheckoutRequest checkout() { return CheckoutRequest.tickets(suppliedFields()); }
    }

    public static final class GiftRedemptionRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public GiftRedemptionRequest(ObjectNode fields) { super(fields); }

        public String addressId() { return text("address_id", 1, 200); }
        public String idempotencyKey() { return text("idempotency_key", 8, 128); }
    }

    public static final class LegacyTicketRedemptionRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public LegacyTicketRedemptionRequest(ObjectNode fields) { super(fields); }
    }

    public static final class ReviewRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public ReviewRequest(ObjectNode fields) { super(fields); }

        public long rating() { return integer("rating", 1, 5); }
        public String content() { return text("content", 1, 2000); }
    }

    public static final class RefundRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public RefundRequest(ObjectNode fields) { super(fields); }

        public String reason() { return text("reason", 1, 2000); }
        public String type() {
            Object type = valueOr("type", "refund");
            require("refund".equals(type) || "counterfeit".equals(type), "REFUND_TYPE", "售后类型无效");
            return (String) type;
        }
        public List<?> evidence() {
            Object evidence = valueOr("evidence_media_ids", List.of());
            require(evidence instanceof List<?> list && list.size() <= 10, "EVIDENCE", "证据列表无效");
            return (List<?>) evidence;
        }
    }

    public static final class ShipmentRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public ShipmentRequest(ObjectNode fields) { super(fields); }

        public String carrierCode() { return text("carrier_code", 1, 40); }
        public String trackingNo() { return Api.textValue(valueOr("tracking_no", ""), "tracking_no", 0, 32); }
    }
}
