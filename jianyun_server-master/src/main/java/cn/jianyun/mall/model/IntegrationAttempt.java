package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps integration_attempts. Composite key: kind, entity_id. */
@Getter
@Setter
@TableName("integration_attempts")
public class IntegrationAttempt {
    private String kind;
    private String entityId;
    private String externalNo;
    private String providerReference;
    private String response;
    private Long updatedAt;
}
