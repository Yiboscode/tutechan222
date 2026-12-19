package cn.jianyun.mall.mapper;

import java.util.Map;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.List;

@Mapper
public interface DeliveryMapper {
    List<String> taskIds(@Param("city") Object city, @Param("rider") Object rider, @Param("state") String state);
    long availableCount(@Param("city") Object city);

    int acceptTask(@Param("riderId") Object riderId, @Param("orderId") Object orderId);

    int reopenReleasedTask(@Param("riderId") Object riderId, @Param("orderId") Object orderId,
                           @Param("time") long time);

    int createAcceptedProof(@Param("riderId") Object riderId, @Param("orderId") Object orderId,
                            @Param("time") long time);

    int markDelivered(@Param("orderId") Object orderId);

    long countDelivering(@Param("riderId") Object riderId);

    long countDelivered(@Param("actorId") Object actorId);

    List<Map<String, Object>> deliveredOrderIds(@Param("actorId") Object actorId);

    int insertDeliveryEvent(@Param("id") String id,
                            @Param("orderId") Object orderId,
                            @Param("actorId") Object actorId,
                            @Param("event") String event,
                            @Param("note") String note,
                            @Param("createdAt") long createdAt);
}
