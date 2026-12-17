package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the outbox table. */
@Getter
@Setter
@TableName("outbox")
public class Outbox {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String operation;
    private String entityId;
    private String payload;
    private String status;
    private Long createdAt;
}
