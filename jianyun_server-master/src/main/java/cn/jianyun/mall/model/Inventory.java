package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the inventory table. */
@Getter
@Setter
@TableName("inventory")
public class Inventory {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String productId;
    private Long delta;
    private Long beforeQuantity;
    private Long afterQuantity;
    private String reason;
    private String actorId;
    private String orderId;
    private Long createdAt;
}
