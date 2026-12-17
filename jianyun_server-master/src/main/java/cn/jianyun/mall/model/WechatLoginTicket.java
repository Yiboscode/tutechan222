package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the wechat_login_tickets table. */
@Getter
@Setter
@TableName("wechat_login_tickets")
public class WechatLoginTicket {
    @TableId(value = "token_hash", type = IdType.INPUT)
    private String tokenHash;
    private String appId;
    private String openid;
    private Long expiresAt;
    private Long createdAt;
}
