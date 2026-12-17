package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps login_attempts, which has no primary key. */
@Getter
@Setter
@TableName("login_attempts")
public class LoginAttempt {
    private String ip;
    private String username;
    private Long createdAt;
}
