package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the bank_cards table. */
@Getter
@Setter
@TableName("bank_cards")
public class BankCard {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String userId;
    private String bankName;
    private String cardType;
    private String cardLast4;
    private String holderMasked;
    private String phoneMasked;
    private String provider;
    private String providerToken;
    private String status;
    private Long createdAt;
    private Long verifiedAt;
    private Long removedAt;
}
