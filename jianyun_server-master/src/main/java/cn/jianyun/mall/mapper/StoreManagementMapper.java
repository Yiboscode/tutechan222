package cn.jianyun.mall.mapper;

import cn.jianyun.mall.vo.StoreManagementResponses.CustomerRow;
import cn.jianyun.mall.vo.StoreManagementResponses.OrderTotals;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.List;

@Mapper
public interface StoreManagementMapper {
    OrderTotals orders(@Param("id") String id);
    List<CustomerRow> customers(@Param("id") String id);
}
