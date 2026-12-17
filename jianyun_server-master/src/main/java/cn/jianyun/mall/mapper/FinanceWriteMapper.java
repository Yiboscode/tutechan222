package cn.jianyun.mall.mapper;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

@Mapper
public interface FinanceWriteMapper {
    long balance(@Param("type") String type, @Param("owner") String owner);
}
