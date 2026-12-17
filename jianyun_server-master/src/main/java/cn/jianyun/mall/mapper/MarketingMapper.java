package cn.jianyun.mall.mapper;

import cn.jianyun.mall.vo.MarketingResponses.CityReport;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

@Mapper
public interface MarketingMapper {
    CityReport cityReport(@Param("city") String city);
}
