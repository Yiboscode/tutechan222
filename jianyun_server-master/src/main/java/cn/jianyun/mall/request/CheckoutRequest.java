package cn.jianyun.mall.request;

import java.util.List;
import java.util.LinkedHashMap;
import java.util.Map;

import static cn.jianyun.mall.utils.Api.*;

public final class CheckoutRequest {
    private final Map<String, Object> payload;

    private CheckoutRequest(Map<String, Object> payload) {
        this.payload = payload;
    }

    public static CheckoutRequest goods(Map<String, Object> body) {
        allowed(body, "items", "address_id", "referral_user_id", "idempotency_key", "quote_hash", "from_cart");
        if (body.containsKey("from_cart")) require(body.get("from_cart") instanceof Boolean,
                "CART_SOURCE", "购物车来源须为布尔值");
        if (body.containsKey("quote_hash")) string(body,"quote_hash",64,64);
        require(body.get("items") instanceof List<?> items && items.stream().allMatch(item -> item instanceof Map<?, ?>),
                "ITEMS", "商品列表无效");
        for (Object raw : (List<?>) body.get("items")) {
            @SuppressWarnings("unchecked")
            Map<String, Object> item = (Map<String, Object>) raw;
            allowed(item, "product_id", "quantity");
            string(item, "product_id", 1, 200);
            integer(item, "quantity", 1, 10000);
        }
        string(body, "address_id", 1, 200);
        string(body, "idempotency_key", 8, 128);
        // Goods checkouts hash the original validated request, including whether optional keys were supplied.
        return new CheckoutRequest(body);
    }

    public static CheckoutRequest water(Map<String, Object> body) {
        return singleItem(body, 10000);
    }

    public static CheckoutRequest tickets(Map<String, Object> body) {
        allowed(body, "product_id", "quantity", "address_id", "idempotency_key","quote_hash");
        return singleItem(body, 1000);
    }

    public static CheckoutRequest preview(String kind, Map<String,Object> source) {
        Map<String,Object> body = new LinkedHashMap<>(source);
        body.putIfAbsent("idempotency_key","preview-only");
        return switch(kind) {
            case "goods" -> goods(body);
            case "water" -> water(body);
            case "ticket" -> tickets(body);
            default -> throw new cn.jianyun.mall.utils.Api.Error("PRODUCT_KIND","订单类型不支持",400);
        };
    }

    private static CheckoutRequest singleItem(Map<String, Object> body, int maximum) {
        var result = map("items", List.of(map("product_id", string(body, "product_id", 1, 200),
                        "quantity", integer(body, "quantity", 1, maximum))),
                "address_id", string(body, "address_id", 1, 200),
                "idempotency_key", string(body, "idempotency_key", 8, 128));
        if (body.containsKey("quote_hash")) result.put("quote_hash",string(body,"quote_hash",64,64));
        return new CheckoutRequest(result);
    }

    public Map<String, Object> payload() { return payload; }
}
