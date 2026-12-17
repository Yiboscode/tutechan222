package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the profitsharing_orders table. */
@Getter
@Setter
@TableName("profitsharing_orders")
public class ProfitSharingOrder {
    @TableId(value = "order_id", type = IdType.INPUT)
    private String orderId;
    private String mode;
    private String mchid;
    private Long maxBps;
    private String approvalReference;
    private String snapshot;
    private String outOrderNo;
    private String status;
    private String providerOrderId;
    private String response;
    private String lastError;
    private Long leaseUntil;
    private Long updatedAt;
}
