package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the settlements table. */
@Getter
@Setter
@TableName("settlements")
public class Settlement {
    @TableId(value = "order_id", type = IdType.INPUT)
    private String orderId;
    private String allocations;
    private Long totalCents;
    private Integer reversed;
    private Long createdAt;
}
