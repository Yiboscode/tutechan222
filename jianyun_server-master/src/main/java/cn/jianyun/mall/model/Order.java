package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the orders table. */
@Getter
@Setter
@TableName("orders")
public class Order {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String number;
    private String checkoutId;
    private String kind;
    private String userId;
    private String merchantId;
    private String storeId;
    private String cityId;
    private String referralUserId;
    private String address;
    private String items;
    private Long totalCents;
    private Long paidCents;
    private String status;
    private String trackingNo;
    private String carrierCode;
    private String riderId;
    private Long createdAt;
    private Long expiresAt;
    private Long paidAt;
    private Long settledAt;
    private String paymentProvider;
    private String paidReference;
    private Long receivedAt;
    private String review;
    private String originalStatus;
    private String refundId;
    private Long completedAt;
}
