package cn.jianyun.mall.request;

import cn.jianyun.mall.model.Product;
import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.databind.node.ObjectNode;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import static cn.jianyun.mall.utils.Api.*;

public final class MerchantWriteRequests {
    private MerchantWriteRequests() {}

    public static final class SaveProduct extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public SaveProduct(ObjectNode fields) { super(fields); }

        public void validate(boolean create) {
            List<String> fields = new ArrayList<>(List.of("name", "category", "city_id", "kind", "price_cents", "description", "image_ids", "video_id"));
            if (create) fields.add("stock");
            allowOnly(fields.toArray(String[]::new));
        }

        public String city(String fallback) {
            Object city = valueOr("city_id", fallback);
            require(city instanceof String, "CITY", "城市不存在或未开通");
            return (String) city;
        }
        public String name(Product old) { return textValue(valueOr("name", old.getName()), "name", 1, 200); }
        public String category(Product old) { return textValue(valueOr("category", old.getCategory()), "category", 1, 100); }
        public long price(Product old) { return integerValue(valueOr("price_cents", old.getPriceCents()), "price_cents", 1, 100_000_000_000L); }
        public String description(Product old) { return textValue(valueOr("description", old.getDescription()), "description", 0, 20000); }
        public String kind(Product old) {
            Object value = valueOr("kind", old.getKind());
            require("goods".equals(value) || "water".equals(value), "PRODUCT_KIND", "商品类型无效");
            return (String) value;
        }
        public List<String> images(Object fallback) {
            Object images = valueOr("image_ids", fallback);
            require(images instanceof List<?> values && values.size() <= 10 && values.stream().allMatch(String.class::isInstance),
                    "MEDIA", "图片列表无效，最多10张");
            return ((List<?>) images).stream().map(String.class::cast).toList();
        }
        public String video(Product old) {
            Object video = valueOr("video_id", old.getVideoId());
            if (video == null || "".equals(video) || Boolean.FALSE.equals(video)
                    || video instanceof Number number && number.doubleValue() == 0) return null;
            require(video instanceof String, "MEDIA", "视频标识须为文本");
            return (String) video;
        }
        public long stock() { return integerValue(valueOr("stock", 0), "stock", 0, 1_000_000); }
    }

    public static final class AdjustStock extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public AdjustStock(ObjectNode fields) { super(fields); }

        public long delta() { return integer("delta", -1_000_000, 1_000_000); }
        public String reason() { return text("reason", 1, 500); }
        public String key() { return text("idempotency_key", 8, 128); }
        public Map<String, Object> snapshot(String productId) {
            Map<String, Object> fields = suppliedFields();
            fields.put("product_id", productId);
            return fields;
        }
    }

    public static final class Profile extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public Profile(ObjectNode fields) { super(fields); }
        public void validate() { allowOnly("name", "source", "phone", "shipping_policy", "service", "guarantee", "description"); }
        public List<String> fields() { return List.copyOf(suppliedFields().keySet()); }
        public String field(String field) { return text(field, 0, 2000); }
        public String phone() { return cn.jianyun.mall.utils.Api.phone(selectedFields("phone")); }
    }
}
