package cn.jianyun.mall.trade;

import cn.jianyun.mall.mapper.OrderWorkflowMapper;
import cn.jianyun.mall.mapper.ProductMapper;
import cn.jianyun.mall.model.Order;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;

import java.util.Comparator;
import java.util.List;
import java.util.Map;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.dao.DataStore.uid;
import static cn.jianyun.mall.utils.Api.number;
import static cn.jianyun.mall.utils.Api.require;

/** Yudao TradeProductSkuOrderHandler adapted for string product IDs and the inventory journal. */
@Component
@RequiredArgsConstructor
@Transactional(propagation = Propagation.MANDATORY)
public class TradeProductSkuOrderHandler {
    private final ProductMapper products;
    private final OrderWorkflowMapper orders;

    public void beforeOrderCreate(Order order, List<Map<String, Object>> items) {
        change(order, items, -1, "订单预占库存");
    }

    public void afterCancelOrder(Order order, List<Map<String, Object>> items) {
        // Only the unpaid / unsent gift cancellation transitions enter this handler.
        // RefundDecisionService restores only actual voided tickets and returned goods.
        change(order, items, 1, "订单取消/退款恢复库存");
    }

    private void change(Order order, List<Map<String, Object>> items, int sign, String reason) {
        items.stream().sorted(Comparator.comparing(item -> (String) item.get("product_id")))
                .forEach(item -> updateSkuStock((String) item.get("product_id"), sign * number(item.get("quantity")),
                        reason, order.getUserId(), order.getId()));
    }

    public void updateSkuStock(String product, long delta, String reason, Object actor, Object order) {
        require(delta != 0 && delta >= -1_000_000 && delta <= 1_000_000, "QUANTITY", "库存变更数量无效");
        Long before = orders.lockProductStock(product);
        require(before != null, "NOT_FOUND", "商品不存在", 404);
        long timestamp = now();
        if (delta < 0) {
            require(products.updateStockDecr(product, -delta, timestamp) == 1,
                    "OUT_OF_STOCK", "库存不足，未进行任何扣减", 409);
        } else {
            require(products.updateStockIncr(product, delta, timestamp) == 1,
                    "STOCK_LIMIT", "库存超出可记录上限", 409);
        }
        orders.insertInventoryEntry(uid("iv_"), product, delta, before, before + delta, reason, actor, order, timestamp);
    }
}
