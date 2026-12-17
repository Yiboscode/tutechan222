package cn.jianyun.mall.request;

import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ObjectNode;

import static cn.jianyun.mall.utils.Api.require;

public final class PaymentRequests {
    private PaymentRequests() {}

    public static final class StartAlipay extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public StartAlipay(ObjectNode fields) { super(fields); }
        public String channel() {
            allowOnly("channel");
            return node("channel") == null ? null : text("channel", 1, 16);
        }
    }

    public record Code(String challengeId, String value) {}

    public static final class BindCard extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public BindCard(ObjectNode fields) { super(fields); }

        public void validate() { allowOnly("card_number", "holder_name", "phone"); }
        public String number() { return text("card_number", 12, 30); }
        public String holder() { return text("holder_name", 1, 50); }
        public String phone() {
            String phone = text("phone", 1, 30);
            require(phone.matches("[+0-9 ()-]{5,30}"), "PHONE", "联系电话格式无效");
            return phone;
        }
    }

    public static final class SelectCard extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public SelectCard(ObjectNode fields) { super(fields); }

        public String cardId() {
            allowOnly("card_id");
            return text("card_id", 1, 96);
        }
    }

    public static final class ConfirmAlipay extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public ConfirmAlipay(ObjectNode fields) { super(fields); }

        public String tradeNo() {
            allowOnly("trade_no");
            return text("trade_no", 1, 64);
        }
    }

    public static class VerifyCode extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public VerifyCode(ObjectNode fields) { super(fields); }

        public void validate() { allowOnly("challenge_id", "code"); }

        public Code verification() {
            JsonNode id = node("challenge_id");
            JsonNode code = node("code");
            require(id != null && id.isTextual() && code != null && code.isTextual(), "VALIDATION", "请填写验证码");
            return new Code(id.textValue(), code.textValue());
        }
    }

    public static final class ConfirmBankcard extends VerifyCode {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public ConfirmBankcard(ObjectNode fields) { super(fields); }

        public String tradeNo() {
            allowOnly("trade_no", "challenge_id", "code");
            return text("trade_no", 1, 64);
        }
    }
}
