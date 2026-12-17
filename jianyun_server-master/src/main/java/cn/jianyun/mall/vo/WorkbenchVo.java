package cn.jianyun.mall.vo;

import com.fasterxml.jackson.annotation.JsonUnwrapped;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;
import java.util.List;

public final class WorkbenchVo {
    private WorkbenchVo() {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Inventory(String id, String productId, long delta, long beforeQuantity, long afterQuantity,
                            String reason, String actorId, String orderId, long createdAt, String productName) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Review(String orderId, int rating, String content, long createdAt, List<String> productNames) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Earnings(long balanceCents, long heldCents, long availableCents, long debtCents,
                           long paidOutCents, String ownerType, String ownerId) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Overview(@JsonUnwrapped Earnings earnings, long orderCount, long pendingOrders,
                           long productCount, long revenueCents) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Ledger(String id, String eventKey, String orderId, String ownerType, String ownerId,
                         long amountCents, String kind, String note, long createdAt, String status) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Compensation(String id, String refundId, long amountCents, String status, long createdAt,
                               String orderId, String reason, String type) {}
}
