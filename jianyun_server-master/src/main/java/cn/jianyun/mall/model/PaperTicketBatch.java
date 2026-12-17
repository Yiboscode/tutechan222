package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the paper_ticket_batches table. */
@Getter
@Setter
@TableName("paper_ticket_batches")
public class PaperTicketBatch {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String storeId;
    private String productId;
    private String storeName;
    private String productName;
    private Long quantity;
    private Long firstSeq;
    private String hotline;
    private String terms;
    private String note;
    private String createdBy;
    private Long createdAt;
}
