package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the ledgers table. */
@Getter
@Setter
@TableName("ledgers")
public class Ledger {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String eventKey;
    private String orderId;
    private String ownerType;
    private String ownerId;
    private Long amountCents;
    private String kind;
    private String note;
    private Long createdAt;
}
