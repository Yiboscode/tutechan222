package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps cart. Composite key: user_id, product_id. */
@Getter
@Setter
@TableName("cart")
public class Cart {
    private String userId;
    private String productId;
    private Long quantity;
}
