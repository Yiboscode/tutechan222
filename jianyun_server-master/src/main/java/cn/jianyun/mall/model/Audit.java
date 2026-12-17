package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the audit table. */
@Getter
@Setter
@TableName("audit")
public class Audit {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String actorId;
    private String action;
    private String entityType;
    private String entityId;
    private String details;
    private Long createdAt;
}
