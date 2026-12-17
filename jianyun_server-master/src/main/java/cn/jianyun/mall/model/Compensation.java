package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the compensations table. */
@Getter
@Setter
@TableName("compensations")
public class Compensation {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String refundId;
    private Long amountCents;
    private String status;
    private Long createdAt;
}
