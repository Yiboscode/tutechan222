package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps integration_bindings. Composite key: user_id, app_id. */
@Getter
@Setter
@TableName("integration_bindings")
public class IntegrationBinding {
    private String userId;
    private String appId;
    private String openid;
    private Long createdAt;
}
