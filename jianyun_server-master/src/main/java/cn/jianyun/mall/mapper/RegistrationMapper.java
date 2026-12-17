package cn.jianyun.mall.mapper;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.Map;

@Mapper
public interface RegistrationMapper {
    Map<String, Object> lockCustomer(@Param("id") Object id);

    Map<String, Object> findActiveReferrer(@Param("code") String code);

    Map<String, Object> findReferrerLink(@Param("id") Object id);

    Map<String, Object> findSalesperson(@Param("code") String code);

    Map<String, Object> findSalespersonById(@Param("id") Object id);

    int bindSalesperson(@Param("salesUserId") Object salesUserId,
                        @Param("boundAt") long boundAt,
                        @Param("userId") Object userId);
}
