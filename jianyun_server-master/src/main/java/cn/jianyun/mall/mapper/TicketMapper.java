package cn.jianyun.mall.mapper;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.List;
import java.util.Map;

@Mapper
public interface TicketMapper {
    List<Map<String, Object>> staffRecords(@Param("actor") Object actor, @Param("limit") long limit, @Param("offset") long offset);

    Map<String, Object> findHolder(@Param("code") String code);

    List<Map<String, Object>> redeemable(@Param("customer") Object customer, @Param("store") boolean store,
                                        @Param("scopeId") Object scopeId, @Param("lock") boolean lock);

    int deleteExpiredCodes(@Param("cutoff") long cutoff);

    Map<String, Object> findReusableCode(@Param("userId") Object userId, @Param("minimumExpiry") long minimumExpiry);

    int deleteUserCodes(@Param("userId") Object userId);

    int insertHolderCode(@Param("code") String code,
                         @Param("userId") Object userId,
                         @Param("expiresAt") long expiresAt,
                         @Param("createdAt") long createdAt);

    String storeName(@Param("storeId") Object storeId);

    int insertRedemption(@Param("id") String id,
                         @Param("batchId") String batchId,
                         @Param("orderId") Object orderId,
                         @Param("userId") Object userId,
                         @Param("storeId") Object storeId,
                         @Param("quantity") long quantity,
                         @Param("createdAt") long createdAt);

    int insertStaffRedemption(@Param("batchId") String batchId,
                              @Param("actorId") Object actorId,
                              @Param("role") Object role,
                              @Param("createdAt") long createdAt);

    long staffRecordCount(@Param("actorId") Object actorId);
}
