package cn.jianyun.mall.vo;

import com.fasterxml.jackson.annotation.JsonUnwrapped;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

public final class StoreManagementResponses {
    private StoreManagementResponses() {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Overview(AdminRows.StoreVo store, long orderCount, long revenueCents, long commissionCents,
                           long pendingOrders, @JsonUnwrapped WorkbenchVo.Earnings earnings) {}

    public record OrderTotals(long orderCount, long revenueCents, long pendingOrders) {}
    public record CustomerRow(String userId, String name, String phone, long orderCount) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Customer(String userId, String name, long orderCount, String phoneMasked, boolean platformOwned) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Followup(String id, String orderId, String actorId, String note, long createdAt) {}
}
