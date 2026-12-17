package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the delivery_events table. */
@Getter
@Setter
@TableName("delivery_events")
public class DeliveryEvent {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String orderId;
    private String actorId;
    private String event;
    private String note;
    private Long createdAt;
}
