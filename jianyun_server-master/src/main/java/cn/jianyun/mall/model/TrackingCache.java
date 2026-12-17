package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the tracking_cache table. */
@Getter
@Setter
@TableName("tracking_cache")
public class TrackingCache {
    @TableId(value = "order_id", type = IdType.INPUT)
    private String orderId;
    private String carrierCode;
    private String trackingNo;
    private String response;
    private Long fetchedAt;
}
