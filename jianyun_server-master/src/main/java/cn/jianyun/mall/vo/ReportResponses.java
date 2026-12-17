package cn.jianyun.mall.vo;

import com.fasterxml.jackson.annotation.JsonUnwrapped;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

import java.util.List;

public final class ReportResponses {
    private ReportResponses() {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record SummaryVo(long orderCount, long paidCents, long revenueCents, long refundedCents, long purchasingUsers,
                            long userCount, long activeUsers, long salesCount) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record DailyVo(String day, long orderCount, long revenueCents) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record ProductSalesVo(String id, String name, String category, long quantity, long revenueCents) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record ReportVo(@JsonUnwrapped SummaryVo totals, SummaryVo summary, List<DailyVo> daily,
                           List<ProductSalesVo> products, String from, String to, String cityId) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record OverviewVo(@JsonUnwrapped ReportVo report, long productCount, long merchantCount,
                             long pendingProducts, long pendingRefunds) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record FinanceVo(long balanceCents, long heldCents, long unallocatedCents, long totalPaidCents,
                            long totalRefundedCents, long ledgerBalanceCents) {}
}
