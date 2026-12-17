package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the refunds table. */
@Getter
@Setter
@TableName("refunds")
public class Refund {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String orderId;
    private String reason;
    private String type;
    private String evidenceMediaIds;
    private String status;
    private String originalStatus;
    private Long originalTotalCents;
    private Long approvedCompensationCents;
    private String note;
    private Long createdAt;
    private Long decidedAt;
    private String providerReference;
}
