package cn.jianyun.mall.vo;

import cn.jianyun.mall.vo.AdminRows.WithdrawalVo;
import com.fasterxml.jackson.annotation.JsonUnwrapped;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

public final class FinanceWriteResponses {
    private FinanceWriteResponses() {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record ManualPaymentVo(String id, String kind, String entityId, String reference, String proofMediaId, long amountCents,
                                   String note, String actorId, long createdAt) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record WithdrawalPaymentVo(@JsonUnwrapped WithdrawalVo withdrawal, String paymentConfirmation, ManualPaymentVo manualPayment) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record CompensationPaymentVo(String id, String refundId, long amountCents, String status, long createdAt,
                                         String paymentConfirmation, ManualPaymentVo manualPayment) {}
}
