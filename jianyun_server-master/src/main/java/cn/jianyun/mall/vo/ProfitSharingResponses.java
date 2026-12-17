package cn.jianyun.mall.vo;

import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;
import java.util.List;

public final class ProfitSharingResponses {
    private ProfitSharingResponses() {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Registered(String ownerType, String ownerId, String status, boolean simulated) {}
    @JsonNaming(SnakeCaseStrategy.class)
    public record Line(String ownerType, String ownerId, long amountCents, String status, String returnStatus) {}
    @JsonNaming(SnakeCaseStrategy.class)
    public record Sharing(String orderId, String status, String mode, boolean simulated, String lastError, String message, List<Line> items) {}
    public record Batch(List<String> completed, List<WechatPaymentResponses.ReconcileError> errors, String mode) {}
    @JsonNaming(SnakeCaseStrategy.class)
    public record Snapshot(String ownerType, String ownerId, long amountCents, String receiverType, String account,
                           String name, boolean retained, String appId) {}
}
