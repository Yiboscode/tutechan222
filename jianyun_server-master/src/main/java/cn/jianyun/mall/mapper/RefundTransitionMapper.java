package cn.jianyun.mall.mapper;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

@Mapper
public interface RefundTransitionMapper {
    long redeemed(@Param("id") String id);
    boolean sharingLineExists(@Param("id") String id, @Param("status") String status);
    int cancelPendingSharingLines(@Param("id") String id);
}
