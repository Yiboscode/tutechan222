package cn.jianyun.mall.mapper;

import cn.jianyun.mall.request.DashboardQuery;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.List;
import java.util.Map;

@Mapper
public interface DashboardMapper {
    Integer cityExists(@Param("city") String city);
    Map<String, Object> summary(@Param("lower") long lower, @Param("upper") long upper, @Param("city") String city);
    Map<String, Object> todo();
    List<Map<String, Object>> dailyOrders(DashboardQuery query);
    List<Map<String, Object>> dailyUsers(DashboardQuery query);
    List<Map<String, Object>> dailyWater(DashboardQuery query);
    List<Map<String, Object>> dailyTickets(DashboardQuery query);
    List<Map<String, Object>> statuses(DashboardQuery query);
    List<Map<String, Object>> kinds(DashboardQuery query);
    List<Map<String, Object>> products(DashboardQuery query);
    List<Map<String, Object>> cities(DashboardQuery query);
    List<Map<String, Object>> allocation(DashboardQuery query);
    List<Map<String, Object>> sellers(DashboardQuery query);
    List<Map<String, Object>> hours(DashboardQuery query);
}
