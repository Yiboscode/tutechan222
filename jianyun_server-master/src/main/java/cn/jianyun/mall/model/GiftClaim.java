package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the gift_claims table. */
@Getter
@Setter
@TableName("gift_claims")
public class GiftClaim {
    @TableId(value = "order_id", type = IdType.INPUT)
    private String orderId;
    private String userId;
    private Long quantity;
    private String status;
}
