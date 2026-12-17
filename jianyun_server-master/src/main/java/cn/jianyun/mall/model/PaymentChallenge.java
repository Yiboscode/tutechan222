package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the payment_challenges table. */
@Getter
@Setter
@TableName("payment_challenges")
public class PaymentChallenge {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String purpose;
    private String userId;
    private String entityId;
    private String codeHash;
    private Long attempts;
    private Long expiresAt;
    private Long consumedAt;
    private Long createdAt;
}
