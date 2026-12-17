package cn.jianyun.mall.mapper;

import cn.jianyun.mall.vo.PromotionResponses.*;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.List;

@Mapper
public interface PromotionMapper {
    long customerCount(@Param("id") String id);
    long teamCount(@Param("id") String id);
    long commission(@Param("id") String id);
    Sales sales(@Param("id") String id, @Param("monthStart") long monthStart);
    List<Month> trend(@Param("id") String id, @Param("cutoff") long cutoff);
    List<CustomerRow> customers(@Param("id") String id, @Param("limit") int limit, @Param("offset") long offset);
    long redemptionCount(@Param("id") String id);
    List<RedemptionRow> redemptions(@Param("id") String id, @Param("limit") int limit, @Param("offset") long offset);
    RedemptionStats redemptionStats(@Param("id") String id, @Param("today") long today);
}
