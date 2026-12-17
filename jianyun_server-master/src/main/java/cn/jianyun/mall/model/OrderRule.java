package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the order_rules table. */
@Getter
@Setter
@TableName("order_rules")
public class OrderRule {
    @TableId(value = "order_id", type = IdType.INPUT)
    private String orderId;
    private String rules;
}
