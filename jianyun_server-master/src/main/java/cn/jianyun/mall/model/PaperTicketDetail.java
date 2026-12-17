package cn.jianyun.mall.model;

import lombok.Getter;
import lombok.Setter;

@Getter
@Setter
public class PaperTicketDetail extends PaperTicket {
    private String storeName;
    private String productName;
    private String cityId;
    private boolean storeActive;
    private String redeemedByName;
    private String redeemedByRole;
}
