package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the ticket_holder_codes table. */
@Getter
@Setter
@TableName("ticket_holder_codes")
public class TicketHolderCode {
    @TableId(value = "code", type = IdType.INPUT)
    private String code;
    private String userId;
    private Long expiresAt;
    private Long createdAt;
}
