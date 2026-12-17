package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps profitsharing_lines. Composite key: order_id, owner_type, owner_id. */
@Getter
@Setter
@TableName("profitsharing_lines")
public class ProfitSharingLine {
    private String orderId;
    private String ownerType;
    private String ownerId;
    private String receiverType;
    private String account;
    private Long amountCents;
    private String status;
    private String returnStatus;
    private String returnReference;
}
