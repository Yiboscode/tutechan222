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

    /** The caller already acquired FOR UPDATE on every SKU in ID order inside this transaction. */
    public void beforeOrderCreate(Order order, List<Map<String, Object>> items, Map<String,Long> lockedStocks) {
        for (var line : items) {
            String product = (String) line.get("product_id");
            Long before = lockedStocks.get(product);
            require(before != null, "STOCK_SNAPSHOT", "缺少订单库存记录", 409);
            adjust(product, -number(line.get("quantity")), "订单预占库存", order.getUserId(), order.getId(), before);
        }
    }

    public void afterCancelOrder(Order order, List<Map<String, Object>> items) {
        items.stream().sorted(Comparator.comparing(item -> (String) item.get("product_id")))
                .forEach(item -> updateSkuStock((String) item.get("product_id"), number(item.get("quantity")),
                        "订单取消/退款恢复库存", order.getUserId(), order.getId()));
    }

    public void updateSkuStock(String product, long delta, String reason, Object actor, Object order) {
        // The inventory.actor_id foreign key would otherwise acquire its user lock after the
        // product lock, inverting the order of a concurrent cart edit. Checkout already holds
        // that shared user lock through the order's foreign key.
        if (actor != null) {
            require(orders.lockInventoryActor(actor) != null, "NOT_FOUND", "库存操作人不存在", 404);
        }
        Long before = orders.lockProductStock(product);
        require(before != null, "NOT_FOUND", "商品不存在", 404);
        adjust(product, delta, reason, actor, order, before);
    }

    private void adjust(String product, long delta, String reason, Object actor, Object order, long before) {
        require(delta != 0 && delta >= -1_000_000 && delta <= 1_000_000, "QUANTITY", "库存变更数量无效");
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
