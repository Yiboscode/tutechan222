package cn.jianyun.mall.mapper;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.Map;

@Mapper
public interface WechatMapper {
    Map<String, Object> boundUser(@Param("appId") Object appId, @Param("openId") Object openId);

    int saveBinding(@Param("userId") Object userId,
                    @Param("appId") Object appId,
                    @Param("openId") Object openId,
                    @Param("now") long now);

    Map<String, Object> lockLoginTicket(@Param("tokenHash") String tokenHash);

    int deleteExpiredTickets(@Param("now") long now);

    int insertLoginTicket(@Param("tokenHash") String tokenHash,
                          @Param("appId") Object appId,
                          @Param("openId") Object openId,
                          @Param("expiresAt") long expiresAt,
                          @Param("createdAt") long createdAt);

    int deleteLoginTicket(@Param("tokenHash") String tokenHash);

    Integer usernameExists(@Param("username") String username);

    int insertWechatUser(@Param("id") Object id,
                         @Param("username") String username,
                         @Param("passwordHash") Object passwordHash,
                         @Param("name") String name,
                         @Param("phone") String phone,
                         @Param("referrerId") Object referrerId,
                         @Param("referralCode") Object referralCode,
                         @Param("createdAt") long createdAt);

    Map<String, Object> findUser(@Param("id") Object id);

    int deleteExpiredAttempts(@Param("cutoff") long cutoff, @Param("username") Object username);

    long countRecentAttempts(@Param("ip") String ip, @Param("username") Object username, @Param("cutoff") long cutoff);

    int insertLoginAttempt(@Param("ip") String ip, @Param("username") Object username, @Param("createdAt") long createdAt);

    String findLinkedUser(@Param("appId") Object appId, @Param("openId") Object openId);
}
