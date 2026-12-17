package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.dao.PaymentDao;
import cn.jianyun.mall.mapper.PaymentIntegrationMapper;
import cn.jianyun.mall.model.Order;
import cn.jianyun.mall.model.PaymentTrade;
import cn.jianyun.mall.vo.WechatPaymentResponses.Reconcile;
import cn.jianyun.mall.vo.WechatPaymentResponses.ReconcileError;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

import java.util.List;
import java.util.function.Supplier;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.*;

class PaymentReconciliationTest {
    private final PaymentChannels channels = mock(PaymentChannels.class);
    private final PaymentIntegrationMapper attempts = mock(PaymentIntegrationMapper.class);
    private final AlipayGateway gateway = mock(AlipayGateway.class);
    private final AlipayGateway seller = mock(AlipayGateway.class);
    private final OrderService orders = mock(OrderService.class);
    private final PaymentDao dao = mock(PaymentDao.class);
    private final DataStore db = mock(DataStore.class);
    private final PaymentService payments = new PaymentService(null, orders, db, dao, gateway, null, channels, attempts);
    private final Order order = new Order();
    private final PaymentTrade trade = new PaymentTrade();

    @BeforeEach void arrange() {
        order.setMerchantId("tea");
        order.setTotalCents(6800L);
        order.setId("order1");
        order.setStatus("pending_payment");
        trade.setOrderId(order.getId());
        trade.setId("t1");
        trade.setOutTradeNo("A11");
        trade.setAmountCents(6800L);
        trade.setStatus("created");
        when(orders.requireOrder(eq("order1"), anyBoolean())).thenReturn(order);
        when(dao.trade("A11", "order1", "alipay", true)).thenReturn(trade);
        when(attempts.awaitingAlipay(anyLong(), anyLong(), eq(20))).thenReturn(List.of(trade));
        when(channels.live()).thenReturn(true);
        when(channels.value("MALL_ENABLE_ALIPAY")).thenReturn("1");
        when(gateway.merchant("tea")).thenReturn(seller);
        when(seller.matches(order, "A11")).thenReturn(true);
        when(db.transaction(any())).thenAnswer(i -> ((Supplier<?>) i.getArgument(0)).get());
        when(db.encode(any())).thenReturn("{}");
        when(seller.query("A11")).thenReturn(new AlipayGateway.Notice("A11","ref","68.00","TRADE_SUCCESS"));
        when(orders.markPaid("order1","ref","alipay",6800,false)).thenReturn(order);
    }

    @Test void noCallsInPreviewOrWhenDisabled() {
        when(channels.live()).thenReturn(false);
        assertThat(payments.reconcileAlipay().recovered()).isEmpty();
        when(channels.live()).thenReturn(true);
        when(channels.value("MALL_ENABLE_ALIPAY")).thenReturn("0");
        assertThat(payments.reconcileAlipay().recovered()).isEmpty();
        verifyNoInteractions(attempts, gateway, seller);
    }

    @Test void unpaidApplicationCanRecoverOnceEvenAfterCustomerClosesBrowser() {
        Reconcile result = payments.reconcileAlipay();
        assertThat(result.recovered()).containsExactly("order1");
        assertThat(result.errors()).isEmpty();
        verify(orders).markPaid("order1","ref","alipay",6800,false);
        verify(dao).updateTrade(eq("t1"),eq("paid"),eq("ref"),anyString(),anyLong());
    }

    @Test void callbackThatWonDuringQueryIsNeverOverwritten() {
        when(seller.query("A11")).thenAnswer(i -> {
            trade.setStatus("paid");
            return new AlipayGateway.Notice("A11","ref","68.00","TRADE_SUCCESS");
        });
        assertThat(payments.reconcileAlipay().recovered()).isEmpty();
        verify(orders,never()).markPaid(any(), any(), any(), anyLong(), anyBoolean());
        verify(dao,never()).updateTrade(any(), any(), any(), any(), anyLong());
    }

    @ParameterizedTest @ValueSource(strings={"WAIT_BUYER_PAY","NOT_FOUND","TRADE_CLOSED"})
    void doesNotBookMoneyForOtherStates(String state) {
        when(seller.query("A11")).thenReturn(new AlipayGateway.Notice("A11",null,"68.00",state));
        Reconcile result = payments.reconcileAlipay();
        assertThat(result.recovered()).isEmpty();
        assertThat(result.errors()).isEmpty();
        verify(orders,never()).markPaid(any(), any(), any(), anyLong(), anyBoolean());
        verify(dao).updateTrade(eq("t1"),eq(state.equals("TRADE_CLOSED") ? "closed" : null),isNull(),anyString(),anyLong());
    }

    @Test void mismatchedAmountAndUnknownStateReportErrorsWithoutBlockingWechat() {
        var wechat = mock(WechatPaymentService.class);
        when(wechat.reconcile()).thenReturn(new Reconcile(List.of("wx1"),List.of()));
        when(seller.query("A11")).thenReturn(new AlipayGateway.Notice("A11","ref","68.01","TRADE_SUCCESS"),
                new AlipayGateway.Notice(null,null,null,"UNKNOWN"));
        Reconcile result = new PaymentReconciliation(payments,wechat).reconcile();
        assertThat(result.recovered()).containsExactly("wx1");
        assertThat(result.errors()).containsExactly(new ReconcileError("order1","ALIPAY_TRADE"));
        assertThat(payments.reconcileAlipay().errors()).containsExactly(new ReconcileError("order1","ALIPAY_QUERY"));
        verify(orders,never()).markPaid(any(), any(), any(), anyLong(), anyBoolean());
    }

    @Test void changedSellerIsNotQueried() {
        when(seller.matches(order,"A11")).thenReturn(false);
        assertThat(payments.reconcileAlipay().errors()).containsExactly(new ReconcileError("order1","PAYMENT_CHANGED"));
        verify(seller,never()).query(anyString());
    }
}
