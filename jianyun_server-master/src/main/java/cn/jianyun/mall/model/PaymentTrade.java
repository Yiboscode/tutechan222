package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the payment_trades table. */
@Getter
@Setter
@TableName("payment_trades")
public class PaymentTrade {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String orderId;
    private String provider;
    private String outTradeNo;
    private Long amountCents;
    private String status;
    private String cardId;
    private String providerReference;
    private String response;
    private Long createdAt;
    private Long updatedAt;
}
