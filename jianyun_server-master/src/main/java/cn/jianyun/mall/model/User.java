package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.FieldStrategy;
import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the users table. */
@Getter
@Setter
@TableName("users")
public class User {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String username;
    private String passwordHash;
    private String name;
    private String phone;
    private String role;
    private String cityId;
    private String merchantId;
    private String storeId;
    private Long tier;
    private String referrerId;
    private String referralCode;
    private Integer active;
    private Long createdAt;
    private Integer mustChangePassword;
    private String salesUserId;
    private Long salesBoundAt;
    @TableField(value = "username_fold", insertStrategy = FieldStrategy.NEVER, updateStrategy = FieldStrategy.NEVER)
    private String usernameFold;
}
