package cn.jianyun.mall.vo;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

import java.util.List;

public final class PromotionResponses {
    private PromotionResponses() {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Qr(String type, String title, String note, String scene, String page, String source, String image,
                     String link, @JsonInclude(JsonInclude.Include.NON_NULL) String ownerName) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Sales(long orderCount, long salesCents, long buyerCount, long completedOrderCount, long completedSalesCents,
                        long monthOrderCount, long monthSalesCents) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Month(String month, long orderCount, long salesCents) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Performance(long customerCount, long teamCount, long orderCount, long salesCents, long buyerCount,
                               long completedOrderCount, long completedSalesCents, long monthOrderCount, long monthSalesCents,
                               long commissionCents, List<Month> trend) {}

    public record CustomerRow(String id, String name, String phone, Long boundAt, long orderCount, long salesCents) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Customer(String id, String nameMasked, String phoneMasked, Long boundAt, long orderCount, long salesCents) {}

    public record RedemptionRow(String batchId, long quantity, long createdAt, String name, String phone, String staffName,
                                String actorRole) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Redemption(String batchId, long quantity, long createdAt, String customerName, String phoneMasked,
                             String staffName, String staffRole) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record RedemptionStats(long todayQuantity, long totalQuantity, long outstanding) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Redemptions(List<Redemption> items, long total, int page, int pageSize, RedemptionStats stats) {}
}
