package cn.jianyun.mall.vo;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

import java.util.List;

@JsonNaming(SnakeCaseStrategy.class)
public record OrderVo(String id, String number, String checkoutId, String kind, String userId, String merchantId,
                      String storeId, String cityId, String referralUserId, OrderAddressVo address, List<ItemVo> items,
                      long totalCents, long paidCents, String status, String trackingNo, String carrierCode, String riderId,
                      long createdAt, Long expiresAt, Long paidAt, Long settledAt, String paymentProvider, String paidReference,
                      Long receivedAt, ReviewVo review, String originalStatus, String refundId, Long completedAt,
                      RefundVo refund, String paymentMethodName, RuleSnapshotVo ruleSnapshot, List<DeliveryEventVo> logisticsEvents,
                      @JsonInclude(JsonInclude.Include.NON_NULL) TicketBalanceVo ticket,
                      @JsonInclude(JsonInclude.Include.NON_NULL) List<FollowupVo> followups,
                      @JsonInclude(JsonInclude.Include.NON_NULL) String providerState) implements AdminRowVo {
    @JsonNaming(SnakeCaseStrategy.class)
    public record ItemVo(String productId, String name, long priceCents, long quantity) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record ReviewVo(int rating, String content, long createdAt) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record RuleSnapshotVo(long merchantBps, long platformBps, long referralBps, long storeBps, long counterfeitMultiplier) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record DeliveryEventVo(String event, String note, long createdAt) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record FollowupVo(String id, String note, long createdAt) {}

    public record TicketBalanceVo(long quantity, long redeemed, long voided, long remaining, long frozen) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record CheckoutVo(List<OrderVo> orders, String checkoutId, long totalCents) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record DeliveryStatsVo(long availableCount, long acceptedCount, long completedCount) {}
}
