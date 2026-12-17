package cn.jianyun.mall.mapper;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;


@Mapper
public interface MediaReadMapper {
    Integer isPublic(@Param("mediaId") String mediaId);
}
