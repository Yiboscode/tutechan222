package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the buyouts table. */
@Getter
@Setter
@TableName("buyouts")
public class Buyout {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String storeId;
    private Long amountCents;
    private String status;
    private String proofMediaId;
    private String note;
    private Long createdAt;
}
