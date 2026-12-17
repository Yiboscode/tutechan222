package cn.jianyun.mall.mapper;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.Map;

@Mapper
public interface SalesBindingMapper {
    Map<String, Object> findBinding(@Param("user") Object user);
}
