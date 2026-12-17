package cn.jianyun.mall.vo;

import com.fasterxml.jackson.core.JsonParser;
import com.fasterxml.jackson.databind.DeserializationContext;
import com.fasterxml.jackson.databind.JsonDeserializer;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonDeserialize;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

import java.io.IOException;
import java.math.BigDecimal;

@JsonDeserialize(using = OrderAddressVo.Reader.class)
public sealed interface OrderAddressVo permits OrderAddressVo.Full, OrderAddressVo.Masked,
        OrderAddressVo.CommunityDelivery, OrderAddressVo.PickupArea {
    @JsonDeserialize(using = JsonDeserializer.None.class)
    @JsonNaming(SnakeCaseStrategy.class)
    record Full(String id, String userId, String name, String phone, String cityId, String communityId, String detail,
                Double latitude, Double longitude, String coordSystem, Integer isDefault, Integer active) implements OrderAddressVo {}

    @JsonDeserialize(using = JsonDeserializer.None.class)
    @JsonNaming(SnakeCaseStrategy.class)
    record Masked(String name, String cityId, String communityId, String phoneMasked) implements OrderAddressVo {}

    @JsonDeserialize(using = JsonDeserializer.None.class)
    @JsonNaming(SnakeCaseStrategy.class)
    record CommunityDelivery(String name, String cityId, String communityId, String detail, Double latitude,
                             Double longitude, String coordSystem, String phoneMasked) implements OrderAddressVo {}

    @JsonDeserialize(using = JsonDeserializer.None.class)
    @JsonNaming(SnakeCaseStrategy.class)
    record PickupArea(String cityId, String communityId, String coordSystem, BigDecimal latitude,
                      BigDecimal longitude) implements OrderAddressVo {}

    final class Reader extends JsonDeserializer<OrderAddressVo> {
        @Override
        public OrderAddressVo deserialize(JsonParser parser, DeserializationContext context) throws IOException {
            JsonNode node = parser.getCodec().readTree(parser);
            if (node.has("phone_masked")) {
                return node.has("detail") ? parser.getCodec().treeToValue(node, CommunityDelivery.class)
                        : parser.getCodec().treeToValue(node, Masked.class);
            }
            if (node.has("name") || node.has("phone") || node.has("id")) {
                return parser.getCodec().treeToValue(node, Full.class);
            }
            return parser.getCodec().treeToValue(node, PickupArea.class);
        }
    }
}
