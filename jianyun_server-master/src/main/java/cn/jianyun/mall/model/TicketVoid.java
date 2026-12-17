package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the ticket_voids table. */
@Getter
@Setter
@TableName("ticket_voids")
public class TicketVoid {
    @TableId(value = "order_id", type = IdType.INPUT)
    private String orderId;
    private String refundId;
    private Long voidedQuantity;
    private Long redeemedQuantity;
    private Long refundCents;
    private Long consumedCents;
    private Long createdAt;
}
