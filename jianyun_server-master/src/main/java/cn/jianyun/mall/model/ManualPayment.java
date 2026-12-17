package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the manual_payments table. */
@Getter
@Setter
@TableName("manual_payments")
public class ManualPayment {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String kind;
    private String entityId;
    private String reference;
    private String proofMediaId;
    private Long amountCents;
    private String note;
    private String actorId;
    private Long createdAt;
}
