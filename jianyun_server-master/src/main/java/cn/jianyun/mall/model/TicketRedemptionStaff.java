package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the ticket_redemption_staff table. */
@Getter
@Setter
@TableName("ticket_redemption_staff")
public class TicketRedemptionStaff {
    @TableId(value = "batch_id", type = IdType.INPUT)
    private String batchId;
    private String actorId;
    private String actorRole;
    private Long createdAt;
}
