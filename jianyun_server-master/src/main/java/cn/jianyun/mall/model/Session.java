package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the sessions table. */
@Getter
@Setter
@TableName("sessions")
public class Session {
    @TableId(value = "token_hash", type = IdType.INPUT)
    private String tokenHash;
    private String userId;
    private String csrfToken;
    private Long expiresAt;
    private Long createdAt;
}
