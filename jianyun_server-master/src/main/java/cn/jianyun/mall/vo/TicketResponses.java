package cn.jianyun.mall.vo;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

import java.util.List;

public final class TicketResponses {
    private TicketResponses() {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record WaterVo(List<ProductVo> products, ProgressVo progress, List<OrderVo> orders, SummaryVo tickets) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record ProgressVo(long paidCompletedQuantity, long earnedGifts, long claimedGifts, long availableGifts, long giftDebt) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record SummaryVo(long total, long frozenTotal, List<StoreBalanceVo> stores, List<TicketOrderVo> orders,
                            @JsonInclude(JsonInclude.Include.NON_NULL) List<RecentRedemptionVo> redemptions) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record StoreBalanceVo(String storeId, String storeName, long remaining, long frozen) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record TicketOrderVo(String orderId, String number, String storeId, Long paidAt, long quantity,
                                long redeemed, long voided, long remaining, long frozen) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record RecentRedemptionVo(String batchId, String storeId, String storeName, long quantity, long createdAt) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record HolderCodeVo(String code, String scene, long expiresAt, long ttlSeconds, String image, String source,
                               SummaryVo tickets, String note) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record LookupVo(MaskedCustomerVo customer, long remaining, List<StoreBalanceVo> stores, long outsideScope,
                           long expiresAt) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record MaskedCustomerVo(String name, String phoneMasked) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record RedemptionVo(String batchId, long quantity, List<RedemptionLineVo> lines, long remaining, long totalRemaining,
                               long redeemedAt, StaffVo staff, MaskedCustomerVo customer) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record RedemptionLineVo(String orderId, String number, String storeId, long quantity) {}

    public record StaffVo(String id, String role, String name) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record StaffRecordVo(String batchId, long quantity, long createdAt, String customerName, String phoneMasked) {}
}
