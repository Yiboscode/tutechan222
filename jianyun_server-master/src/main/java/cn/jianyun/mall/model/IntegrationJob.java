package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the integration_jobs table. */
@Getter
@Setter
@TableName("integration_jobs")
public class IntegrationJob {
    @TableId(value = "outbox_id", type = IdType.INPUT)
    private String outboxId;
    private Long leaseUntil;
    private Long attempts;
    private String lastError;
    private Long updatedAt;
}
