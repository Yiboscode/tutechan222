package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the wechat_tokens table. */
@Getter
@Setter
@TableName("wechat_tokens")
public class WechatToken {
    @TableId(value = "app_id", type = IdType.INPUT)
    private String appId;
    private String token;
    private Long expiresAt;
}
