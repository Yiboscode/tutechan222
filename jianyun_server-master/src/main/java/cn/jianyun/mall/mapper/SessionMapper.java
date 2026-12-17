package cn.jianyun.mall.mapper;

import cn.jianyun.mall.model.Session;
import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.Map;

@Mapper
public interface SessionMapper extends BaseMapper<Session> {
    Map<String, Object> findActiveSession(@Param("tokenHash") String tokenHash, @Param("now") long now);
    int renewSession(@Param("newExpiry") long newExpiry, @Param("tokenHash") String tokenHash, @Param("now") long now);
    String merchantStatus(@Param("merchantId") Object merchantId);
    Integer storeActive(@Param("storeId") Object storeId);
    int deleteExpiredSessions(@Param("cutoff") long cutoff);
    int insertSession(@Param("tokenHash") String tokenHash, @Param("userId") Object userId, @Param("csrfToken") String csrfToken,
                      @Param("expiresAt") long expiresAt, @Param("createdAt") long createdAt);
}
