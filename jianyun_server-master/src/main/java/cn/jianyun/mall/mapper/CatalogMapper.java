package cn.jianyun.mall.mapper;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.List;
import java.util.Map;
import java.util.Set;

@Mapper
public interface CatalogMapper {
    List<Map<String,Object>> searchPage(@Param("city") String city,@Param("category") String category,
            @Param("term") String term,@Param("ids") List<String> ids);
    long countGoods(@Param("city") String city, @Param("category") String category, @Param("term") String term);
    List<Map<String, Object>> goods(@Param("city") String city, @Param("category") String category,
                                    @Param("term") String term, @Param("limit") int limit, @Param("offset") long offset);
    List<Map<String, Object>> categories(@Param("city") String city);
    Map<String, Object> visibleProduct(@Param("id") String id);
    List<String> productReviews(@Param("id") String id);
    List<Map<String, Object>> merchantNames(@Param("ids") Set<Object> ids);
    List<Map<String, Object>> mediaByIds(@Param("ids") Set<Object> ids);

    boolean hasBrowseIndexes();
    List<Map<String, Object>> browseGoods(@Param("city") String city, @Param("category") String category, @Param("limit") int limit,
                                          @Param("offset") long offset);
    long countVisibleGoods(@Param("city") String city, @Param("category") String category);
    Integer healthCheck();

    List<Map<String, Object>> publicStores(@Param("cityFilter") Object cityFilter,
                                           @Param("cityId") Object cityId,
                                           @Param("communityFilter") Object communityFilter,
                                           @Param("communityId") Object communityId);
}
