package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the paper_tickets table. */
@Getter
@Setter
@TableName("paper_tickets")
public class PaperTicket {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String batchId;
    private Long seq;
    private String code;
    private String storeId;
    private String productId;
    private String status;
    private Long redeemedAt;
    private String redeemedBy;
    private String redeemNote;
    private Long voidedAt;
    private String voidedBy;
    private String voidReason;
    private Long createdAt;
}
