package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the integration_events table. */
@Getter
@Setter
@TableName("integration_events")
public class IntegrationEvent {
    @TableId(value = "event_id", type = IdType.INPUT)
    private String eventId;
    private String kind;
    private String bodyHash;
    private String entityId;
    private String status;
    private Long createdAt;
}
