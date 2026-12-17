package cn.jianyun.mall.mapper;

import cn.jianyun.mall.request.AdminModuleQuery;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.List;
import java.util.Map;

@Mapper
public interface AdminModuleMapper {
    List<String> columns(@Param("module") String module);

    long count(@Param("query") AdminModuleQuery query, @Param("columns") List<String> columns,
               @Param("term") String term);

    List<Map<String, Object>> list(@Param("query") AdminModuleQuery query, @Param("columns") List<String> columns,
                                   @Param("term") String term, @Param("offset") long offset);

    Map<String, Object> subjectAccount(@Param("id") Object id, @Param("store") boolean store);

    String merchantStatus(@Param("merchantId") Object merchantId);

    int reviewProduct(@Param("status") Object status,
                      @Param("note") Object note,
                      @Param("updatedAt") long updatedAt,
                      @Param("id") Object id);

    int takeProductOffline(@Param("updatedAt") long updatedAt, @Param("id") Object id);

    Map<String, Object> findProduct(@Param("id") Object id);
}
