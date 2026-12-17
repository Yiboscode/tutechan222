package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps idempotency. Composite key: scope, user_id, key. */
@Getter
@Setter
@TableName("idempotency")
public class Idempotency {
    private String scope;
    private String userId;
    @TableField("`key`")
    private String key;
    private String payloadHash;
    private String response;
    private Long createdAt;
}
