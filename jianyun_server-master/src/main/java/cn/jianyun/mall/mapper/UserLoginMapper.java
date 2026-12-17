package cn.jianyun.mall.mapper;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.Map;

@Mapper
public interface UserLoginMapper {
    Map<String, Object> lockActiveUsername(@Param("username") String username);

    String lockPasswordHash(@Param("userId") Object userId);

    int deleteExpiredRegistrationAttempts(@Param("cutoff") long cutoff);

    long countRecentRegistrations(@Param("ip") String ip, @Param("cutoff") long cutoff);

    Integer usernameExists(@Param("username") String username);

    int insertPasswordUser(@Param("id") Object id,
                           @Param("username") String username,
                           @Param("passwordHash") String passwordHash,
                           @Param("name") String name,
                           @Param("phone") String phone,
                           @Param("referrerId") Object referrerId,
                           @Param("referralCode") Object referralCode,
                           @Param("createdAt") long createdAt);

    Map<String, Object> findUser(@Param("id") Object id);

    long countLoginIpAttempts(@Param("ip") String ip, @Param("cutoff") long cutoff);

    long countLoginAccountAttempts(@Param("username") Object username, @Param("cutoff") long cutoff);

    Map<String, Object> findActiveUsername(@Param("username") String username);

    int deleteExpiredLoginAttempts(@Param("cutoff") Object cutoff);

    int insertLoginAttempt(@Param("ip") String ip, @Param("username") Object username, @Param("createdAt") long createdAt);

    int clearLoginAttempts(@Param("ip") String ip, @Param("username") Object username);

    int deleteSession(@Param("tokenHash") String tokenHash);

    String findPasswordHash(@Param("userId") Object userId);

    int updatePasswordHash(@Param("passwordHash") String passwordHash, @Param("userId") Object userId);

    int revokeUserSessions(@Param("userId") Object userId);
}
