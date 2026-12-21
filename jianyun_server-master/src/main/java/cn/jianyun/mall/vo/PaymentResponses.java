package cn.jianyun.mall.vo;

import cn.jianyun.mall.vo.CatalogResponses.PaymentMethodVo;
import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

import java.util.List;
import java.util.Map;

public final class PaymentResponses {
    private PaymentResponses() {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record MethodsVo(List<PaymentMethodVo> methods, boolean simulation,
                            @JsonInclude(JsonInclude.Include.NON_NULL) String pendingProvider) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record CardVo(String id, String bankName, String cardType, String last4, String holder, String phoneMasked,
                         String status, boolean simulated, long createdAt) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record CardsVo(List<CardVo> items, int maxCards, boolean simulated) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record BindCardVo(CardVo card, String challengeId, int expiresIn, String sandboxCode, String smsNote) {}

    public record RemovedVo(boolean removed) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record BankPaymentVo(String method, String mode, String tradeNo, long amountCents, CardVo card,
                                String challengeId, int expiresIn, String sandboxCode, String smsNote) {}

    public record CashierForm(String action, Map<String,String> fields) {}

    @JsonInclude(JsonInclude.Include.NON_NULL)
    @JsonNaming(SnakeCaseStrategy.class)
    public record AlipayTradeVo(String method, String mode, String tradeNo, long amountCents, String title,
                                 String note, Boolean sandbox, String qrCode, String qrImage, CashierForm form,
                                 String channel, String orderId, String orderInfo, String appId) {
        public AlipayTradeVo(String method, String mode, String tradeNo, long amountCents, String title,
                             String note, Boolean sandbox, String qrCode, String qrImage, CashierForm form) {
            this(method, mode, tradeNo, amountCents, title, note, sandbox, qrCode, qrImage, form,
                    null, null, null, null);
        }
    }
}
