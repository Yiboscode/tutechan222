package cn.jianyun.mall.mapper;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import java.util.List;
import java.util.Map;

@Mapper
public interface WorkbenchMapper {
    long productCount(@Param("id") String merchant, @Param("term") String term, @Param("status") String status);
    List<Map<String, Object>> products(@Param("id") String merchant, @Param("term") String term,
                                       @Param("status") String status, @Param("limit") int limit, @Param("offset") long offset);
    List<Map<String, Object>> inventory(@Param("id") String merchant);
    Map<String, Object> merchant(@Param("id") String merchant);
    List<Map<String, Object>> reviews(@Param("id") String merchant);
    Map<String, Object> merchantOverview(@Param("id") String merchant);
    Map<String, Object> earnings(@Param("type") String type, @Param("owner") String owner, @Param("referral") String referral);
    List<Map<String, Object>> ledgers(@Param("type") String type, @Param("owner") String owner);
    List<Map<String, Object>> withdrawals(@Param("type") String type, @Param("owner") String owner, @Param("id") String userId);
    List<Map<String, Object>> compensations();
}
