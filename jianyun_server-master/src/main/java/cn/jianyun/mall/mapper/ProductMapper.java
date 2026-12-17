package cn.jianyun.mall.mapper;

import cn.jianyun.mall.model.Product;
import com.baomidou.mybatisplus.core.conditions.update.LambdaUpdateWrapper;
import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import org.apache.ibatis.annotations.Mapper;

@Mapper
public interface ProductMapper extends BaseMapper<Product> {
    // Adapted from Yudao ProductSkuMapper. This project counts sales at payment.
    default int updateStockDecr(String id, long count, long now) {
        if (count <= 0) throw new IllegalArgumentException("count");
        return update(null, new LambdaUpdateWrapper<Product>()
                .setDecrBy(Product::getStock, count)
                .set(Product::getUpdatedAt, now)
                .eq(Product::getId, id)
                .ge(Product::getStock, count));
    }

    default int updateStockIncr(String id, long count, long now) {
        if (count <= 0) throw new IllegalArgumentException("count");
        return update(null, new LambdaUpdateWrapper<Product>()
                .setIncrBy(Product::getStock, count)
                .set(Product::getUpdatedAt, now)
                .eq(Product::getId, id)
                .le(Product::getStock, Long.MAX_VALUE - count));
    }
}
