package cn.jianyun.mall.mapper;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.List;
import java.util.Map;

@Mapper
public interface ReportingMapper {
    Map<String, Object> orderSummary(@Param("lower") long lower, @Param("upper") long upper, @Param("city") String city);

    long createdUsers(@Param("lower") long lower, @Param("upper") long upper, @Param("city") String city);

    long activeUsers(@Param("lower") long lower, @Param("upper") long upper, @Param("city") String city);

    List<Map<String, Object>> dailyOrders(@Param("lower") long lower, @Param("upper") long upper, @Param("city") String city);

    List<Map<String, Object>> productSales(@Param("lower") long lower, @Param("upper") long upper, @Param("city") String city);

    long productCount();

    long merchantCount();

    long pendingProductCount();

    long pendingRefundCount();

    long platformBalance();

    long heldWithdrawals();

    long unallocatedBalance();

    long totalPaid();

    long totalRefunded();

    long ledgerBalance();

    Map<String,Object> ledgerDiscrepancies();

    List<Map<String, Object>> exportProducts(@Param("city") String city, @Param("query") String query,
                                             @Param("status") String status);
    List<Map<String, Object>> exportOrders(@Param("lower") long lower, @Param("upper") long upper,
                                           @Param("city") String city, @Param("status") String status);
    List<Map<String, Object>> exportFinance(@Param("lower") long lower, @Param("upper") long upper,
                                            @Param("city") String city);
    List<Map<String, Object>> exportUsers(@Param("city") String city, @Param("query") String query);
}
