package cn.jianyun.mall.mapper;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

@Mapper
public interface FulfillmentMapper {

    int markCarrierShipped(@Param("trackingNo") String trackingNo,
                           @Param("carrierCode") String carrierCode,
                           @Param("orderId") Object orderId);

    int markCommunityShipped(@Param("orderId") Object orderId);

    int insertShippedEvent(@Param("id") String id,
                           @Param("orderId") Object orderId,
                           @Param("actorId") Object actorId,
                           @Param("note") String note,
                           @Param("createdAt") long createdAt);
}
