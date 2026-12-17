package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps profitsharing_receivers. Composite key: owner_type, owner_id. */
@Getter
@Setter
@TableName("profitsharing_receivers")
public class ProfitSharingReceiver {
    private String ownerType;
    private String ownerId;
    private String receiverType;
    private String account;
    private String name;
    private String relationType;
    private String consentReference;
    private String status;
    private Long updatedAt;
}
