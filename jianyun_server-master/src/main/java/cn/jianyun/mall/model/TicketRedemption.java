package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the ticket_redemptions table. */
@Getter
@Setter
@TableName("ticket_redemptions")
public class TicketRedemption {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String batchId;
    private String orderId;
    private String userId;
    private String storeId;
    private Long quantity;
    private Long createdAt;
}
