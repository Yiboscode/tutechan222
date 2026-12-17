package cn.jianyun.mall.vo;

import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

import java.util.List;

@JsonNaming(SnakeCaseStrategy.class)
public record DashboardVo(String from, String to, String cityId, long generatedAt, Summary summary, Summary previous, Todo todo,
                          List<Day> trend, List<Status> statusDistribution, List<Kind> kindDistribution, List<Product> topProducts,
                          List<City> citySales, List<Allocation> allocation, List<Seller> topSellers, List<Hour> hourly) {
    @JsonNaming(SnakeCaseStrategy.class)
    public record Summary(long orderCount, long paidOrders, long paidCents, long completedCents, long refundedCents,
                          long buyerCount, long newUsers, long ticketRedeemed, long avgOrderCents, double payRate) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Todo(long pendingProducts, long pendingRefunds, long pendingWithdrawals, long pendingLicenses) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Day(String day, long orderCount, long paidOrders, long paidCents, long completedCents, long refundedCents,
                      long newUsers, long waterBuckets, long ticketRedeemed) {}

    public record Status(String status, String label, long count) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Kind(String kind, String label, long count, long paidCents) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Product(String productId, String name, long quantity, long revenueCents) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record City(String cityId, String name, long orderCount, long paidCents) {}

    public record Allocation(String type, String label, long cents) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Seller(String userId, String name, Long tier, long orderCount, long salesCents, long buyerCount, String tierName) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Hour(int hour, long orderCount, long paidOrders) {}
}
