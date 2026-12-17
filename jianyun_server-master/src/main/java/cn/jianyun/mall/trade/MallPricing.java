package cn.jianyun.mall.trade;

import cn.iocoder.yudao.framework.common.util.number.MoneyUtils;
import cn.iocoder.yudao.module.product.api.sku.dto.ProductSkuRespDTO;
import cn.iocoder.yudao.module.product.api.spu.dto.ProductSpuRespDTO;
import cn.iocoder.yudao.module.trade.enums.order.TradeOrderStatusEnum;
import cn.iocoder.yudao.module.trade.service.price.bo.TradePriceCalculateReqBO;
import cn.iocoder.yudao.module.trade.service.price.calculator.TradePriceCalculatorHelper;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import static cn.jianyun.mall.utils.Api.number;
import static cn.jianyun.mall.utils.Api.require;

/** Bridge existing string SKU identifiers and long cents to Yudao's mall pricing model. */
public final class MallPricing {
    private static final long MAX_ORDER_CENTS = 100_000_000_000L;

    private MallPricing() {}

    public record Price(long quantity, long subtotal, long payable) {}

    public static long calculateTotalPayPrice(List<Map<String, Object>> items) {
        return quote(items).payable();
    }

    public static Price quote(List<Map<String, Object>> items) {
        require(!items.isEmpty() && items.size() <= 100, "ITEMS", "订单商品数量超限");
        long total = 0;
        long quantity = 0;
        for (var item : items) {
            long unit = number(item.get("price_cents"));
            long count = number(item.get("quantity"));
            require(count > 0 && count <= 10000 && unit >= 0 && unit <= (MAX_ORDER_CENTS - total) / count,
                    "AMOUNT", "订单金额超限");
            total += unit * count;
            quantity += count;
        }
        // Existing wholesale orders can exceed the upstream Integer-cent limit. Never narrow
        // those values or silently discard a promotion during overflow.
        if (total > Integer.MAX_VALUE) return new Price(quantity, total, total);

        var skus = new ArrayList<ProductSkuRespDTO>();
        var spus = new ArrayList<ProductSpuRespDTO>();
        var lines = new ArrayList<TradePriceCalculateReqBO.Item>();
        for (var item : items) {
            // A local ordinal is unique within this quote. It is never stored or sent to the client.
            long key = lines.size() + 1L;
            int price = Math.toIntExact(number(item.get("price_cents")));
            skus.add(new ProductSkuRespDTO().setId(key).setSpuId(key).setPrice(price));
            spus.add(new ProductSpuRespDTO().setId(key).setName((String) item.get("name")).setGiveIntegral(0));
            lines.add(new TradePriceCalculateReqBO.Item().setSkuId(key).setSelected(true)
                    .setCount(Math.toIntExact(number(item.get("quantity")))));
        }
        var request = new TradePriceCalculateReqBO().setItems(lines).setPointStatus(false);
        var result = TradePriceCalculatorHelper.buildCalculateResp(request, spus, skus);
        long count = TradePriceCalculatorHelper.calculateTotalCount(result.getItems());
        var price = result.getPrice();
        require(result.getItems().size() == lines.size() && quantity == count && total == price.getTotalPrice(),
                "CALCULATION", "商品计价信息不完整", 409);
        return new Price(count, price.getTotalPrice(), price.getPayPrice());
    }

    public static long share(long amount, long bps) {
        require(bps >= 0 && bps <= 10000 && amount >= 0, "RULES", "分账金额或比例无效", 409);
        return MoneyUtils.calculateRatePrice(amount, BigDecimal.valueOf(bps, 2), 0, RoundingMode.FLOOR).longValueExact();
    }

    public static Integer tradeStatus(String state) {
        return switch (state) {
            case "pending_payment" -> TradeOrderStatusEnum.UNPAID.getStatus();
            case "paid" -> TradeOrderStatusEnum.UNDELIVERED.getStatus();
            case "shipped", "delivering", "delivered" -> TradeOrderStatusEnum.DELIVERED.getStatus();
            case "completed" -> TradeOrderStatusEnum.COMPLETED.getStatus();
            case "cancelled" -> TradeOrderStatusEnum.CANCELED.getStatus();
            default -> null; // Refund states have a separate lifecycle.
        };
    }
}
