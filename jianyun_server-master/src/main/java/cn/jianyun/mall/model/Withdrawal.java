package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the withdrawals table. */
@Getter
@Setter
@TableName("withdrawals")
public class Withdrawal {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String userId;
    private String ownerType;
    private String ownerId;
    private Long amountCents;
    private String status;
    private String note;
    private Long createdAt;
    private Long decidedAt;
    private String paidReference;
}
