package cn.jianyun.mall.trade;

import cn.iocoder.yudao.module.trade.enums.order.TradeOrderStatusEnum;
import cn.jianyun.mall.mapper.OrderWorkflowMapper;
import cn.jianyun.mall.mapper.ProductMapper;
import cn.jianyun.mall.model.Order;
import cn.jianyun.mall.utils.Api;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

import java.util.List;

import static cn.jianyun.mall.trade.MallPricing.*;
import static cn.jianyun.mall.utils.Api.map;
import static org.assertj.core.api.Assertions.*;
import static org.mockito.Mockito.*;

class TradeTest {
    @Test void keepsTheUpstreamCentLimitAndTheWideRangeOnTheSameContract() {
        for (long total : new long[]{0, 1, Integer.MAX_VALUE, (long) Integer.MAX_VALUE + 1, 100_000_000_000L}) {
            assertThat(quote(List.of(map("price_cents", total, "quantity", 1))))
                    .isEqualTo(new Price(1, total, total));
        }
        assertThat(quote(List.of(map("name", "甲", "price_cents", 33L, "quantity", 3),
                map("name", "乙", "price_cents", 0, "quantity", 7)))).isEqualTo(new Price(10,99,99));
    }

    @Test void usesIntegerCentsAndGuardsMultiplication() {
        assertThat(calculateTotalPayPrice(List.of(map("price_cents", 29L, "quantity", 3),
                map("price_cents", 1, "quantity", 1)))).isEqualTo(88);
        assertThat(calculateTotalPayPrice(List.of(map("price_cents", 10000000, "quantity", 10000)))).isEqualTo(100000000000L);
        assertThatThrownBy(() -> calculateTotalPayPrice(List.of(map("price_cents", Long.MAX_VALUE, "quantity", 2))))
                .isInstanceOf(Api.Error.class);
        assertThatThrownBy(() -> calculateTotalPayPrice(List.of(map("price_cents", 1, "quantity", 0))))
                .isInstanceOf(Api.Error.class);
    }

    @Test void fractionalBasisPointsRoundDownAndNeverLoseTheResidual() {
        for (long amount : new long[]{0, 1, 9999, 80_000_000_001L, 100_000_000_000L}) {
            for (long bps : new long[]{0, 1, 2501, 3333, 5677, 9999, 10000}) {
                assertThat(share(amount, bps)).isEqualTo(amount * bps / 10000);
            }
        }
        assertThatThrownBy(() -> share(15, 10001)).isInstanceOf(Api.Error.class);
    }

    @ParameterizedTest @ValueSource(strings = {"shipped", "delivering", "delivered"})
    void mapsCommunityMilestonesToTheYudaoDeliveryStage(String state) {
        assertThat(TradeOrderStatusEnum.isDelivered(tradeStatus(state))).isTrue();
        assertThat(TradeOrderStatusEnum.isDelivered(tradeStatus("refund_pending"))).isFalse();
    }

    @Test void insufficientStockNeverWritesALedgerRow() {
        var products = mock(ProductMapper.class);
        var workflow = mock(OrderWorkflowMapper.class);
        when(workflow.lockProductStock("sku")).thenReturn(1L);
        var handler = new TradeProductSkuOrderHandler(products, workflow);
        Order order = new Order();
        order.setUserId("customer");
        order.setId("order");
        assertThatThrownBy(() -> handler.beforeOrderCreate(order, List.of(map("product_id", "sku", "quantity", 2))))
                .isInstanceOf(Api.Error.class).hasMessageContaining("库存不足");
        verify(products).updateStockDecr(eq("sku"), eq(2L), anyLong());
        verify(workflow).lockProductStock("sku");
        verifyNoMoreInteractions(workflow);
    }
}
