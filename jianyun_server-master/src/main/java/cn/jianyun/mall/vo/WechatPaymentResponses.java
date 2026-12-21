package cn.jianyun.mall.vo;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.annotation.JsonProperty;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;
import java.util.List;

public final class WechatPaymentResponses {
    private WechatPaymentResponses() {}

    public sealed interface PaymentParams permits Jsapi, AppParams {}

    public record Jsapi(String appId, String timeStamp, String nonceStr, @JsonProperty("package") String packageValue,
                        String signType, String paySign) implements PaymentParams {}

    public record AppParams(String appid, String partnerid, String prepayid, @JsonProperty("package") String packageValue,
                            String nonceStr, String timeStamp, String sign) implements PaymentParams {}

    @JsonInclude(JsonInclude.Include.NON_NULL)
    @JsonNaming(SnakeCaseStrategy.class)
    public record Prepay(String provider, String mode, String orderId, String status, String codeUrl, String qrDataUrl,
                         String h5Url, String redirectUrl, PaymentParams paymentParams, Long amountCents) {}

    public record Acknowledgement(String code, String message) {}
    @JsonNaming(SnakeCaseStrategy.class)
    public record ReconcileError(String orderId, String code) {}
    public record Reconcile(List<String> recovered, List<ReconcileError> errors) {}

    public record Pending(String id, String reason) {}
    public record Failed(String id, String code, String reason) {}
    public record Processed(List<String> completed, List<Pending> pending, List<Failed> errors) {}
}
