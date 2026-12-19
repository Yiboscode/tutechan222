package cn.jianyun.mall.mapper;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.List;
import java.util.Map;

@Mapper
public interface CartMapper {
    String lockOwner(@Param("userId") Object userId);

    Long availableStock(@Param("id") String id);

    List<Map<String, Object>> cartItems(@Param("user") Object user);

    int saveQuantity(@Param("user") Object user, @Param("product") Object product, @Param("quantity") long quantity);

    Long findQuantity(@Param("userId") Object userId, @Param("productId") Object productId);

    int updateQuantity(@Param("quantity") long quantity,
                       @Param("userId") Object userId,
                       @Param("productId") Object productId);

    int removeItem(@Param("userId") Object userId, @Param("productId") Object productId);
}
