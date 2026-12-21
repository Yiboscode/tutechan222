package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.dao.PaymentDao;
import cn.jianyun.mall.mapper.IntegrationEventMapper;
import cn.jianyun.mall.mapper.PaymentIntegrationMapper;
import cn.jianyun.mall.mapper.RefundMapper;
import cn.jianyun.mall.mapper.WechatMapper;
import cn.jianyun.mall.model.IntegrationAttempt;
import cn.jianyun.mall.model.Order;
import cn.jianyun.mall.model.Refund;
import cn.jianyun.mall.request.WechatPaymentRequest;
import cn.jianyun.mall.utils.Api;
import cn.jianyun.mall.vo.WechatPaymentResponses.Prepay;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.mock.env.MockEnvironment;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.security.KeyPairGenerator;
import java.security.PrivateKey;
import java.security.Signature;
import java.util.Base64;
import java.util.Map;
import java.util.function.Supplier;

import static cn.jianyun.mall.dao.DataStore.digest;
import static cn.jianyun.mall.dao.DataStore.now;
import static java.nio.charset.StandardCharsets.UTF_8;
import static org.assertj.core.api.Assertions.*;
import static org.mockito.Mockito.*;

class WechatAppPaymentTest {
    private static final String MINI = "wx1111111111111111", MOBILE = "wx2222222222222222";
    private static final String MERCHANT = "1000000000";
    private static final String APP_PATH = "/v3/pay/transactions/app";
    private final MockEnvironment env = new MockEnvironment();
    private final PaymentChannels channels = new PaymentChannels(env);
    private final WechatPayGateway gateway = mock(WechatPayGateway.class);
    private final OrderService orders = mock(OrderService.class);
    private final ProfitSharingService sharing = mock(ProfitSharingService.class);
    private final PaymentIntegrationMapper attempts = mock(PaymentIntegrationMapper.class);
    private final IntegrationEventMapper events = mock(IntegrationEventMapper.class);
    private final ObjectMapper json = new ObjectMapper();
    private final Order order = new Order();
    private final Map<String, Object> buyer = Map.of("id", "buyer");
    private final ObjectNode prepay = json.createObjectNode().put("prepay_id", "wxPrepay0123");
    private IntegrationAttempt saved;
    private WechatPaymentService payments;

    @BeforeEach void configure() {
        env.withProperty("WECHATPAY_MODE", "direct").withProperty("MALL_DIRECT_MERCHANT_IDS", "company")
                .withProperty("WECHATPAY_CHANNELS", "app,jsapi,native,h5")
                .withProperty("WECHATPAY_ANDROID_APP_ID", MOBILE).withProperty("WECHATPAY_APP_ID", MINI)
                .withProperty("WECHAT_MINIAPP_SECRET", "fixture");
        order.setId("o1");
        order.setMerchantId("company");
        order.setNumber("0101");
        order.setStatus("pending_payment");
        order.setTotalCents(2719L);
        order.setExpiresAt(now() + 600);
        when(orders.requireOrder(eq("o1"), anyBoolean())).thenReturn(order);
        when(orders.markPaid("o1", "T1", "wechat", 2719L, false)).thenReturn(order);
        when(gateway.appId()).thenReturn(MINI);
        when(gateway.androidAppId()).thenAnswer(a -> channels.value("WECHATPAY_ANDROID_APP_ID"));
        when(gateway.merchantId()).thenReturn(MERCHANT);
        when(gateway.origin()).thenReturn("https://shop.example");
        when(gateway.request(eq("POST"), anyString(), any())).thenReturn(prepay);
        when(gateway.sign(anyString())).thenReturn("fixture-signature");
        when(attempts.openid("buyer", MINI)).thenReturn("mini-openid");
        when(attempts.ensure(eq("payment"), eq("o1"), anyString(), anyLong())).thenAnswer(a -> {
            if (saved == null) {
                saved = new IntegrationAttempt();
                saved.setExternalNo(a.getArgument(2));
                saved.setEntityId("o1");
            }
            return 1;
        });
        when(attempts.attempt("payment", "o1")).thenAnswer(a -> saved);
        when(attempts.byNumber(eq("payment"), anyString())).thenAnswer(a ->
                saved != null && saved.getExternalNo().equals(a.getArgument(1)) ? saved : null);
        var db = mock(DataStore.class);
        when(db.settings()).thenReturn(Map.of("rules_confirmed", true));
        when(db.transaction(any())).thenAnswer(a -> ((Supplier<?>) a.getArgument(0)).get());
        payments = new WechatPaymentService(gateway, channels, mock(PaymentDao.class), sharing,
                mock(WechatIdentity.class), orders, mock(RefundDecisionService.class), mock(RefundMapper.class),
                attempts, events, mock(WechatMapper.class), db, json);
    }

    private Prepay charge(String mode) {
        return payments.create(buyer, "o1", new WechatPaymentRequest(json.createObjectNode().put("mode", mode)), "192.0.2.1");
    }

    private ObjectNode success() {
        ObjectNode reply = json.createObjectNode().put("trade_type", "APP").put("appid", MOBILE).put("mchid", MERCHANT)
                .put("out_trade_no", saved.getExternalNo()).put("trade_state", "SUCCESS").put("transaction_id", "T1");
        reply.putObject("amount").put("total", 2719).put("currency", "CNY");
        return reply;
    }

    @Test void requiresOptInSeparateRegistrationAndDirectMerchantWithoutSharing() {
        env.setProperty("WECHATPAY_CHANNELS", "jsapi,native,h5");
        assertThatThrownBy(() -> charge("app")).isInstanceOf(Api.Error.class);
        env.setProperty("WECHATPAY_CHANNELS", "app,jsapi");
        for (String id : new String[]{"", MINI, "invalid"}) {
            env.setProperty("WECHATPAY_ANDROID_APP_ID", id);
            assertThat(channels.wechatProducts()).containsExactly("jsapi");
            assertThatThrownBy(() -> charge("app")).isInstanceOf(Api.Error.class);
        }
        env.setProperty("WECHATPAY_ANDROID_APP_ID", MOBILE);
        env.setProperty("MALL_PROFITSHARING_PROVIDER", "wechat");
        assertThatThrownBy(() -> charge("app")).isInstanceOf(Api.Error.class);
        env.setProperty("MALL_PROFITSHARING_PROVIDER", "disabled");
        env.setProperty("WECHATPAY_MODE", "partner");
        env.setProperty("WECHATPAY_SUB_MERCHANTS", "company:1000000001");
        assertThatThrownBy(() -> charge("app")).isInstanceOf(Api.Error.class);
        verify(gateway, never()).request(any(), any(), any());
        assertThat(saved).isNull();
    }

    @Test void appSignsTheRawPrepayIdAndOnlyExposesTheAppContract() {
        JsonNode body = json.valueToTree(charge("app"));
        String number = "A" + digest("o1|company|" + MERCHANT + "|" + MOBILE + "|").substring(0, 31);
        assertThat(saved.getExternalNo()).isEqualTo(number);
        verify(orders, times(2)).access(buyer, order, true);
        verify(attempts, never()).openid(any(), any());
        verify(gateway).request(eq("POST"), eq(APP_PATH), argThat(raw -> raw instanceof Map<?, ?> fields
                && MOBILE.equals(fields.get("appid")) && MERCHANT.equals(fields.get("mchid"))
                && number.equals(fields.get("out_trade_no"))
                && "https://shop.example/mall-api/payments/wechat/notify".equals(fields.get("notify_url"))
                && Map.of("total", 2719L, "currency", "CNY").equals(fields.get("amount"))
                && !fields.containsKey("payer") && !fields.containsKey("scene_info") && !fields.containsKey("settle_info")));
        assertThat(body.path("mode").textValue()).isEqualTo("app");
        assertThat(body.path("provider").textValue()).isEqualTo("wechatpay");
        assertThat(body.path("order_id").textValue()).isEqualTo("o1");
        assertThat(body.path("amount_cents").longValue()).isEqualTo(2719);
        assertThat(body.path("status").textValue()).isEqualTo("pending_payment");
        assertThat(body.has("h5_url") || body.has("code_url")).isFalse();
        JsonNode params = body.path("payment_params");
        String time = params.path("timeStamp").textValue(), nonce = params.path("nonceStr").textValue();
        assertThat(time).matches("[0-9]{10}");
        assertThat(nonce).matches("[a-zA-Z0-9_-]{32}");
        assertThat(params).isEqualTo(json.createObjectNode().put("appid", MOBILE).put("partnerid", MERCHANT)
                .put("prepayid", "wxPrepay0123").put("package", "Sign=WXPay")
                .put("timeStamp", time).put("nonceStr", nonce).put("sign", "fixture-signature"));
        verify(gateway).sign(MOBILE + "\n" + time + "\n" + nonce + "\nwxPrepay0123\n");
        verify(orders, never()).markPaid(any(), any(), any(), anyLong(), anyBoolean());
    }

    @Test void jsapiKeepsTheOriginalOrderNumberAndSignatureAndCannotSwitchToApp() {
        JsonNode body = json.valueToTree(charge("jsapi"));
        assertThat(saved.getExternalNo()).isEqualTo("P" + digest("o1|company|" + MERCHANT + "|" + MINI + "|").substring(0, 31));
        assertThat(body.has("amount_cents")).isFalse();
        JsonNode params = body.path("payment_params");
        assertThat(params.path("appId").textValue()).isEqualTo(MINI);
        assertThat(params.path("package").textValue()).isEqualTo("prepay_id=wxPrepay0123");
        assertThat(params.path("paySign").textValue()).isEqualTo("fixture-signature");
        verify(gateway).sign(MINI + "\n" + params.path("timeStamp").textValue() + "\n"
                + params.path("nonceStr").textValue() + "\nprepay_id=wxPrepay0123\n");
        assertThatThrownBy(() -> charge("app")).isInstanceOf(Api.Error.class);
        verify(gateway, never()).request(eq("POST"), eq(APP_PATH), any());
        ObjectNode reply = success();
        when(gateway.query(saved.getExternalNo())).thenReturn(reply);
        assertThatThrownBy(() -> payments.refresh(buyer, "o1")).isInstanceOf(Api.Error.class);
        reply.put("appid", MINI);
        assertThatThrownBy(() -> payments.refresh(buyer, "o1")).isInstanceOf(Api.Error.class);
        verify(orders, never()).markPaid(any(), any(), any(), anyLong(), anyBoolean());
    }

    @Test void failedAppPrepayKeepsOriginalApplicationAndTradeNumberOnRetry() {
        when(gateway.request(eq("POST"), eq(APP_PATH), any())).thenThrow(new Api.Error("PAYMENT_NETWORK", "timeout", 502))
                .thenReturn(json.createObjectNode(), json.createObjectNode().put("prepay_id", "bad\nid"), prepay);
        assertThatThrownBy(() -> charge("app")).isInstanceOf(Api.Error.class);
        String number = saved.getExternalNo();
        for (String mode : new String[]{"jsapi", "h5", "native"}) {
            assertThatThrownBy(() -> charge(mode)).isInstanceOf(Api.Error.class);
        }
        assertThatThrownBy(() -> charge("app")).isInstanceOf(Api.Error.class);
        assertThatThrownBy(() -> charge("app")).isInstanceOf(Api.Error.class);
        verify(gateway, never()).sign(any());
        assertThat(charge("app").status()).isEqualTo("pending_payment");
        verify(gateway, times(4)).request(eq("POST"), eq(APP_PATH),
                argThat(raw -> raw instanceof Map<?, ?> fields && number.equals(fields.get("out_trade_no"))));
        verify(orders, never()).markPaid(any(), any(), any(), anyLong(), anyBoolean());
    }

    @Test void queryHonorsBoundAppEvenWhenNewSalesAreDisabled() {
        charge("app");
        env.setProperty("WECHATPAY_CHANNELS", "jsapi");
        ObjectNode reply = success();
        when(gateway.query(saved.getExternalNo())).thenReturn(reply);
        reply.put("appid", MINI);
        assertThatThrownBy(() -> payments.refresh(buyer, "o1")).isInstanceOf(Api.Error.class);
        reply.put("appid", MOBILE).put("trade_type", "JSAPI");
        assertThatThrownBy(() -> payments.refresh(buyer, "o1")).isInstanceOf(Api.Error.class);
        reply.put("trade_type", "APP").put("mchid", "1000000001");
        assertThatThrownBy(() -> payments.refresh(buyer, "o1")).isInstanceOf(Api.Error.class);
        reply.put("mchid", MERCHANT).put("trade_state", "NOTPAY");
        payments.refresh(buyer, "o1");
        verify(orders, never()).markPaid(any(), any(), any(), anyLong(), anyBoolean());
        reply.put("trade_state", "SUCCESS");
        payments.refresh(buyer, "o1");
        verify(orders).markPaid("o1", "T1", "wechat", 2719L, false);
    }

    @Test void unpaidAppQueryCanOmitTradeTypeTransactionPayerAndAmount() {
        charge("app");
        ObjectNode reply = json.createObjectNode().put("appid", MOBILE).put("mchid", MERCHANT)
                .put("out_trade_no", saved.getExternalNo()).put("trade_state", "NOTPAY")
                .put("trade_state_desc", "未支付");
        when(gateway.query(saved.getExternalNo())).thenReturn(reply);
        payments.refresh(buyer, "o1");
        reply.putObject("amount").put("total", 2719);
        payments.refresh(buyer, "o1");
        verify(orders, times(2)).paymentView("o1", "NOTPAY");
        verify(orders, never()).markPaid(any(), any(), any(), anyLong(), anyBoolean());
    }

    @Test void unpaidAppQueryStillRejectsConflictingFieldsAndMissingIdentity() {
        charge("app");
        ObjectNode reply = success().put("trade_state", "NOTPAY").put("trade_type", "JSAPI");
        when(gateway.query(saved.getExternalNo())).thenReturn(reply);
        assertThatThrownBy(() -> payments.refresh(buyer, "o1")).isInstanceOf(Api.Error.class);
        reply.remove("trade_type");
        reply.remove("appid");
        assertThatThrownBy(() -> payments.refresh(buyer, "o1")).isInstanceOf(Api.Error.class);
        reply.put("appid", MOBILE).remove("mchid");
        assertThatThrownBy(() -> payments.refresh(buyer, "o1")).isInstanceOf(Api.Error.class);
        reply.put("mchid", MERCHANT).put("out_trade_no", "different");
        assertThatThrownBy(() -> payments.refresh(buyer, "o1")).isInstanceOf(Api.Error.class);
        reply.put("out_trade_no", saved.getExternalNo()).remove("trade_state");
        assertThatThrownBy(() -> payments.refresh(buyer, "o1")).isInstanceOf(Api.Error.class);
        reply.put("trade_state", "NOTPAY").putObject("amount").put("total", 1);
        assertThatThrownBy(() -> payments.refresh(buyer, "o1")).isInstanceOf(Api.Error.class);
        reply.putObject("amount").put("currency", "USD");
        assertThatThrownBy(() -> payments.refresh(buyer, "o1")).isInstanceOf(Api.Error.class);
        verify(orders, never()).paymentView(any(), any());
        verify(orders, never()).markPaid(any(), any(), any(), anyLong(), anyBoolean());
    }

    @Test void successfulAppQueryWithoutTradeTypeStillNeedsExactAmountAndTransaction() {
        charge("app");
        ObjectNode reply = success();
        reply.remove("trade_type");
        when(gateway.query(saved.getExternalNo())).thenReturn(reply);
        JsonNode amount = reply.remove("amount");
        assertThatThrownBy(() -> payments.refresh(buyer, "o1")).isInstanceOf(Api.Error.class);
        reply.set("amount", amount);
        reply.remove("transaction_id");
        assertThatThrownBy(() -> payments.refresh(buyer, "o1")).isInstanceOf(Api.Error.class);
        verify(orders, never()).markPaid(any(), any(), any(), anyLong(), anyBoolean());
        reply.put("transaction_id", "T1");
        payments.refresh(buyer, "o1");
        verify(orders).markPaid("o1", "T1", "wechat", 2719L, false);
    }

    private WechatPayGateway.MessageHeaders signedHeaders(PrivateKey key, byte[] body) throws Exception {
        String timestamp = Long.toString(now());
        Signature signature = Signature.getInstance("SHA256withRSA");
        signature.initSign(key);
        signature.update((timestamp + "\nfixture-nonce\n").getBytes(UTF_8));
        signature.update(body);
        signature.update((byte) '\n');
        return new WechatPayGateway.MessageHeaders(timestamp, "fixture-nonce",
                Base64.getEncoder().encodeToString(signature.sign()), "fixture");
    }

    @Test void onlySignedOrderNotExistOnAnAppLookupAllowsRetryWithTheSameTrade() throws Exception {
        when(gateway.request(eq("POST"), eq(APP_PATH), any()))
                .thenThrow(new Api.Error("PAYMENT_NETWORK", "timeout", 502)).thenReturn(prepay);
        assertThatThrownBy(() -> charge("app")).isInstanceOf(Api.Error.class);
        String trade = saved.getExternalNo();
        var keys = KeyPairGenerator.getInstance("RSA");
        keys.initialize(2048);
        var fixture = keys.generateKeyPair();
        var client = spy(new WechatPayGateway(json, channels));
        doReturn(fixture.getPublic()).when(client).platformKey("fixture");
        byte[] body = "{\"code\":\"ORDER_NOT_EXIST\",\"message\":\"订单不存在\"}".getBytes(UTF_8);
        var headers = signedHeaders(fixture.getPrivate(), body);
        assertThatThrownBy(() -> client.verifiedResponse(headers, 404, body, null)).isInstanceOf(Api.Error.class);
        assertThatThrownBy(() -> client.verifiedResponse(headers, 404, body, "P" + trade.substring(1))).isInstanceOf(Api.Error.class);
        assertThatThrownBy(() -> client.verifiedResponse(headers, 500, body, trade)).isInstanceOf(Api.Error.class);
        assertThatThrownBy(() -> client.verifiedResponse(headers, 404,
                "{\"code\":\"ORDER_NOT_EXIST\"}".getBytes(UTF_8), trade)).isInstanceOf(Api.Error.class);
        for (String error : new String[]{"{\"code\":\"MCH_NOT_EXISTS\"}",
                "{\"code\":\"ORDER_NOT_EXIST\",\"trade_state\":\"SUCCESS\"}",
                "{\"code\":\"OTHER\",\"code\":\"ORDER_NOT_EXIST\"}", "{\"code\":\"ORDER_NOT_EXIST\"} {}"}) {
            byte[] other = error.getBytes(UTF_8);
            var signed = signedHeaders(fixture.getPrivate(), other);
            assertThatThrownBy(() -> client.verifiedResponse(signed, 404, other, trade))
                    .isInstanceOfAny(Api.Error.class, IOException.class);
        }
        JsonNode missing = client.verifiedResponse(headers, 404, body, trade);
        assertThat(missing.isMissingNode()).isTrue();
        when(gateway.query(trade)).thenReturn(missing);
        payments.refresh(buyer, "o1");
        verify(orders).paymentView("o1", "NOT_FOUND");
        assertThatThrownBy(() -> charge("jsapi")).isInstanceOf(Api.Error.class);
        assertThat(charge("app").status()).isEqualTo("pending_payment");
        verify(gateway, times(2)).request(eq("POST"), eq(APP_PATH),
                argThat(raw -> raw instanceof Map<?, ?> fields && trade.equals(fields.get("out_trade_no"))));
        verify(orders, never()).markPaid(any(), any(), any(), anyLong(), anyBoolean());
    }

    @Test void normalQueryCannotClaimTheLocalNotFoundState() {
        charge("app");
        when(gateway.query(saved.getExternalNo())).thenReturn(success().put("trade_state", "NOT_FOUND"));
        assertThatThrownBy(() -> payments.refresh(buyer, "o1")).isInstanceOf(Api.Error.class);
        verify(orders, never()).paymentView(any(), any());
        verify(orders, never()).markPaid(any(), any(), any(), anyLong(), anyBoolean());
    }

    @Test void changedMobileRegistrationDisallowsRetryQueryAndRefund() {
        charge("app");
        env.setProperty("WECHATPAY_ANDROID_APP_ID", "wx3333333333333333");
        assertThatThrownBy(() -> charge("app")).isInstanceOf(Api.Error.class);
        assertThatThrownBy(() -> payments.refresh(buyer, "o1")).isInstanceOf(Api.Error.class);
        order.setPaidCents(2719L);
        order.setPaidReference("T1");
        order.setPaymentProvider("wechat");
        assertThatThrownBy(() -> payments.submitRefund(new Refund(), order, 100L, "R1")).isInstanceOf(Api.Error.class);
        verify(gateway, never()).query(any());
        verify(gateway, times(1)).request(any(), any(), any());
    }

    private void notifyPayment(ObjectNode reply) throws IOException {
        var event = json.createObjectNode().put("id", "ev1").put("event_type", "TRANSACTION.SUCCESS");
        event.putObject("resource");
        when(gateway.decrypt(any())).thenReturn(reply);
        payments.notify(new WechatPayGateway.MessageHeaders("time", "nonce", "signature", "serial"),
                new ByteArrayInputStream(json.writeValueAsBytes(event)), false);
    }

    @Test void notificationChecksApplicationTradeTypeAndAmountBeforeBookingPayment() throws IOException {
        charge("app");
        ObjectNode reply = success().put("appid", MINI);
        assertThatThrownBy(() -> notifyPayment(reply)).isInstanceOf(Api.Error.class);
        reply.put("appid", MOBILE).remove("trade_type");
        assertThatThrownBy(() -> notifyPayment(reply)).isInstanceOf(Api.Error.class);
        reply.put("trade_type", "JSAPI");
        assertThatThrownBy(() -> notifyPayment(reply)).isInstanceOf(Api.Error.class);
        reply.put("trade_type", "APP").putObject("amount").put("currency", "CNY").put("total", 1);
        assertThatThrownBy(() -> notifyPayment(reply)).isInstanceOf(Api.Error.class);
        verify(orders, never()).markPaid(any(), any(), any(), anyLong(), anyBoolean());
        notifyPayment(success());
        verify(gateway, times(5)).verify(any(), any());
        verify(orders).markPaid("o1", "T1", "wechat", 2719L, false);
    }
}
