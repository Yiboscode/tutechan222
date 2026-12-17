package cn.jianyun.mall.request;

import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.databind.node.ObjectNode;

import java.util.Set;

import static cn.jianyun.mall.utils.Api.*;

public final class ProfitSharingReceiverRequest extends JsonRequest {
    @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
    public ProfitSharingReceiverRequest(ObjectNode fields) { super(fields); }

    public void validate() { allowOnly("owner_type", "owner_id", "type", "account", "name", "relation_type", "consent_reference"); }
    public String ownerType() { return text("owner_type", 1, 200); }
    public String ownerId() { return text("owner_id", 1, 200); }
    public String account() { return textValue(valueOr("account", ""), "account", 0, 64); }
    public String name() { return text("name", 1, 100); }
    public String consent() { return text("consent_reference", 5, 200); }
    public String receiverType() {
        Object value = value("type");
        require("MERCHANT_ID".equals(value) || "PERSONAL_OPENID".equals(value), "RECEIVER_TYPE", "接收方类型无效");
        return (String) value;
    }
    public String relation() {
        String value = textValue(valueOr("relation_type", "PARTNER"), "relation_type", 1, 32);
        require(Set.of("STORE", "STAFF", "STORE_OWNER", "PARTNER", "HEADQUARTER", "BRAND", "DISTRIBUTOR", "USER", "SUPPLIER").contains(value),
                "RELATION", "分账关系类型无效");
        return value;
    }
}
