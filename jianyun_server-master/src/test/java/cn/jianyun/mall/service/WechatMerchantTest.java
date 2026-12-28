package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.dao.PaymentDao;
import cn.jianyun.mall.mapper.*;
import cn.jianyun.mall.model.*;
import cn.jianyun.mall.request.WechatPaymentRequest;
import cn.jianyun.mall.utils.Api;
import com.fasterxml.jackson.databind.*;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.AfterEach;
import org.springframework.context.annotation.*;
import org.springframework.mock.env.MockEnvironment;
import java.util.*;
import java.util.function.Supplier;

import static cn.jianyun.mall.dao.DataStore.now;
import static org.assertj.core.api.Assertions.*;
import static org.mockito.Mockito.*;

class WechatMerchantTest {
    private final AnnotationConfigApplicationContext context = new AnnotationConfigApplicationContext();
    private final MockEnvironment env = new MockEnvironment();
    private final OrderService orders = mock(OrderService.class);
    private final PaymentIntegrationMapper attempts = mock(PaymentIntegrationMapper.class);
    private final PaymentDao dao = mock(PaymentDao.class);
    private final WechatPayGateway gateway = mock(WechatPayGateway.class);
    private final ObjectMapper json = new ObjectMapper();
    private final Order order = new Order();
    private final Map<String,Object> user = Map.of("id","buyer");
    private final Map<String,Object> payload = new HashMap<>();
    private final List<String> paths = new ArrayList<>();
    private IntegrationAttempt saved;
    private WechatPaymentService payments;

    @ComponentScan(basePackageClasses=WechatPaymentService.class, useDefaultFilters=false,
            includeFilters=@ComponentScan.Filter(type=FilterType.REGEX,
                    pattern="cn\\.jianyun\\.mall\\.service\\.(PaymentChannels|WechatPaymentService)"))
    static class Beans {}

    @BeforeEach void setup() {
        env.setActiveProfiles("prod");
        env.withProperty("WECHATPAY_MODE","partner").withProperty("WECHATPAY_CHANNELS", "jsapi,h5,native")
           .withProperty("WECHATPAY_SUB_MERCHANTS","tea:1000000001,water:1000000002")
           .withProperty("WECHAT_MINIAPP_SECRET","fixture").withProperty("MALL_DIRECT_MERCHANT_IDS","home");
        order.setId("o_1"); order.setNumber("0101"); order.setMerchantId("tea");
        order.setStatus("pending_payment"); order.setTotalCents(2719L); order.setExpiresAt(now()+600);
        when(orders.requireOrder(eq("o_1"), anyBoolean())).thenReturn(order);
        when(gateway.configured()).thenReturn(true);
        when(gateway.merchantId()).thenReturn("1000000000");
        when(gateway.appId()).thenReturn("wxexample");
        when(gateway.origin()).thenReturn("https://shop.example");
        when(gateway.sign(anyString())).thenReturn("fixture");
        when(gateway.request(anyString(),anyString(),any())).thenAnswer(a -> {
            paths.add(a.getArgument(1));
            Map<String,Object> fields = a.getArgument(2);
            if (fields != null) payload.putAll(fields);
            return json.createObjectNode().put("prepay_id","wx123").put("h5_url","https://wx.tenpay.com/example")
                    .put("code_url","weixin://wxpay/bizpayurl?pr=example");
        });
        when(attempts.openid("buyer", "wxexample")).thenReturn("for-this-app");
        when(attempts.ensure(eq("payment"),eq("o_1"),anyString(),anyLong())).thenAnswer(a -> {
            if (saved == null) {
                saved = new IntegrationAttempt(); saved.setEntityId("o_1"); saved.setExternalNo(a.getArgument(2));
            }
            return 1;
        });
        when(attempts.attempt("payment","o_1")).thenAnswer(a -> saved);
        var db = mock(DataStore.class);
        when(db.settings()).thenReturn(Map.of("rules_confirmed",true));
        when(db.transaction(any())).thenAnswer(a -> ((Supplier<?>)a.getArgument(0)).get());
        context.setEnvironment(env);
        context.registerBean(ObjectMapper.class, () -> json);
        context.registerBean(DataStore.class, () -> db);
        context.registerBean(WechatPayGateway.class, () -> gateway);
        context.registerBean(OrderService.class, () -> orders);
        context.registerBean(PaymentIntegrationMapper.class, () -> attempts);
        context.registerBean(PaymentDao.class, () -> dao);
        context.registerBean(ProfitSharingService.class, () -> mock(ProfitSharingService.class));
        context.registerBean(WechatIdentity.class, () -> mock(WechatIdentity.class));
        context.registerBean(RefundDecisionService.class, () -> mock(RefundDecisionService.class));
        context.registerBean(RefundMapper.class, () -> mock(RefundMapper.class));
        context.registerBean(IntegrationEventMapper.class, () -> mock(IntegrationEventMapper.class));
        context.registerBean(WechatMapper.class, () -> mock(WechatMapper.class));
        context.register(Beans.class);
        context.refresh();
        payments = context.getBean(WechatPaymentService.class);
    }
    @AfterEach void finish() { context.close(); }

    private void charge(String mode) {
        payments.create(user, "o_1", new WechatPaymentRequest(json.createObjectNode().put("mode",mode)), "192.0.2.1");
    }

    @Test void subMerchantFromStoredOrderAndBuyerFromBoundOpenId() {
        charge("jsapi");
        assertThat(paths).containsExactly("/v3/pay/partner/transactions/jsapi");
        assertThat(payload).containsEntry("sp_appid","wxexample").containsEntry("sp_mchid","1000000000")
                .containsEntry("sub_mchid","1000000001").doesNotContainKeys("mchid","appid","settle_info")
                .containsEntry("payer",Map.of("sp_openid","for-this-app"))
                .containsEntry("amount",Map.of("total",2719L,"currency","CNY"));
        env.setProperty("WECHATPAY_SUB_MERCHANTS","tea:1000000003");
        assertThatThrownBy(() -> charge("jsapi")).isInstanceOf(Api.Error.class);
        assertThat(paths).hasSize(1);
    }
    @Test void noPaymentIfMerchantIsNotOnboardedOrHasNoChannel() {
        order.setMerchantId("not-bound");
        assertThatThrownBy(() -> charge("native")).isInstanceOf(Api.Error.class);
        order.setMerchantId("water");
        env.setProperty("WECHATPAY_CHANNELS", "jsapi");
        assertThatThrownBy(() -> charge("native")).isInstanceOf(Api.Error.class);
        assertThat(paths).isEmpty();
        assertThat(saved).isNull();
    }
    @Test void h5CannotStartAWechatChargeEvenIfTheOldConfigStillListsIt() {
        assertThat(context.getBean(PaymentChannels.class).wechatProducts()).containsExactly("jsapi", "native");
        assertThatThrownBy(() -> charge("h5")).isInstanceOf(Api.Error.class);
        assertThat(saved).isNull();
        assertThat(paths).isEmpty();
    }
    @Test void directAccountCannotCollectForThirdParties() {
        env.setProperty("WECHATPAY_MODE","direct");
        env.setProperty("WECHATPAY_SUB_MERCHANTS","");
        assertThatThrownBy(() -> charge("native")).isInstanceOf(Api.Error.class);
        order.setMerchantId("home");
        charge("native");
        assertThat(paths).containsExactly("/v3/pay/transactions/native");
        assertThat(payload).containsEntry("mchid","1000000000").doesNotContainKey("sub_mchid");
    }
    @Test void eachProviderLocksOutTheOtherAndQueryDoesNotCreatePayments() {
        when(dao.latestAlipay("o_1",false)).thenReturn(new PaymentTrade());
        assertThatThrownBy(() -> charge("jsapi")).isInstanceOf(Api.Error.class);
        assertThatThrownBy(() -> payments.refresh(user,"o_1")).isInstanceOf(Api.Error.class);
        assertThat(saved).isNull();
        assertThat(paths).isEmpty();
    }
    @Test void partnerQueryChecksTheSubMerchantBeforeMarkingPaid() {
        charge("jsapi");
        String no = saved.getExternalNo();
        var result = json.createObjectNode().put("sp_mchid","1000000000").put("sp_appid","wxexample")
            .put("sub_mchid","1000000002").put("trade_state","SUCCESS").put("out_trade_no",no).put("transaction_id","T1");
        result.putObject("amount").put("currency","CNY").put("total",2719);
        String path = "/v3/pay/partner/transactions/out-trade-no/" + no + "?sp_mchid=1000000000&sub_mchid=1000000001";
        when(gateway.request("GET", path, null)).thenReturn(result);
        when(attempts.byNumber("payment",no)).thenReturn(saved);
        assertThatThrownBy(() -> payments.refresh(user,"o_1")).isInstanceOf(Api.Error.class);
        verify(orders,never()).markPaid(any(),any(),any(),anyLong(),anyBoolean());
        result.put("sub_mchid","1000000001");
        payments.refresh(user,"o_1");
        verify(orders).markPaid("o_1","T1","wechat",2719L,false);
    }
    @Test void wrongCurrencyOrAmountIsNeverPassedToTheOrderEvenOnARetry() {
        charge("jsapi");
        String no = saved.getExternalNo();
        var reply = json.createObjectNode().put("sp_mchid","1000000000").put("sp_appid","wxexample")
                .put("sub_mchid","1000000001").put("trade_state","SUCCESS").put("out_trade_no",no).put("transaction_id","T1");
        var amount = reply.putObject("amount").put("currency","CNY").put("total",2718);
        doReturn(reply).when(gateway).request(eq("GET"), anyString(), isNull());
        when(attempts.byNumber("payment",no)).thenReturn(saved);
        assertThatThrownBy(() -> payments.refresh(user,"o_1")).isInstanceOf(Api.Error.class);
        amount.put("currency","USD").put("total",2719);
        assertThatThrownBy(() -> payments.refresh(user,"o_1")).isInstanceOf(Api.Error.class);
        verify(orders,never()).markPaid(any(),any(),any(),anyLong(),anyBoolean());
    }

    @Test void refundsAreRoutedToTheOriginalSubMerchant() {
        charge("jsapi");
        order.setPaidCents(2719L); order.setPaidReference("T1"); order.setPaymentProvider("wechat");
        payload.clear();
        payments.submitRefund(new Refund(),order,200,"R1");
        assertThat(payload).containsEntry("sub_mchid","1000000001").containsEntry("transaction_id","T1");
        env.setProperty("WECHATPAY_SUB_MERCHANTS","tea:1000000003");
        assertThatThrownBy(() -> payments.submitRefund(new Refund(),order,200,"R1")).isInstanceOf(Api.Error.class);
    }
}
