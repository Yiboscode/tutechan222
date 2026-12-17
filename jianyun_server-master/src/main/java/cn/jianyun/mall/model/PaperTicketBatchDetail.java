package cn.jianyun.mall.model;

import lombok.Getter;
import lombok.Setter;

@Getter
@Setter
public class PaperTicketBatchDetail extends PaperTicketBatch {
    private String createdByName;
    private long redeemedCount;
    private long voidCount;
}
