package cn.jianyun.mall.mapper;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.List;
import java.util.Map;

@Mapper
public interface WaterMapper {
    List<Map<String, Object>> availableProducts(@Param("city") Object city);

    List<Map<String, Object>> recentRedemptions(@Param("user") Object user);

    List<Map<String, Object>> recentWaterOrders(@Param("userId") Object userId);
}
