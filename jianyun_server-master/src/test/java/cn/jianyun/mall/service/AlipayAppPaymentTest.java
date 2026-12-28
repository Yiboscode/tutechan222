package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.dao.PaymentDao;
import cn.jianyun.mall.front.PaymentController;
import cn.jianyun.mall.mapper.PaymentIntegrationMapper;
import cn.jianyun.mall.model.IntegrationAttempt;
import cn.jianyun.mall.model.Order;
import cn.jianyun.mall.model.PaymentTrade;
import cn.jianyun.mall.utils.Api;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.mock.env.MockEnvironment;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

import java.io.ByteArrayInputStream;
import java.net.URLDecoder;
import java.net.URLEncoder;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.Signature;
import java.time.LocalDateTime;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.function.Supplier;
import java.util.stream.Collectors;

import static cn.jianyun.mall.dao.DataStore.now;
import static java.nio.charset.StandardCharsets.UTF_8;
import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.Mockito.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;

/** No gateway requests. The test environment and both signing identities are local to this fixture. */
class AlipayAppPaymentTest {
    private static final String APP = "2026000000000000";
    private static final String SELLER = "2088000000000000";
    private static final Map<String, Object> BUYER = Map.of("id", "buyer");
    private static KeyPair app, platform;
    private final MockEnvironment env = new MockEnvironment();
    private final ObjectMapper json = new ObjectMapper();
    private final Order order = new Order();
    private final OrderService orders = mock(OrderService.class);
    private final SessionService sessions = mock(SessionService.class);
    private final PaymentDao dao = mock(PaymentDao.class);
    private final PaymentIntegrationMapper attempts = mock(PaymentIntegrationMapper.class);
    private final DataStore db = mock(DataStore.class);
    private PaymentService payments;
    private PaymentTrade stored;

    @BeforeAll static void generateIdentities() throws Exception {
        var generator = KeyPairGenerator.getInstance("RSA");
        generator.initialize(2048);
        app = generator.generateKeyPair();
        platform = generator.generateKeyPair();
    }

    @BeforeEach void setup(@TempDir Path dir) throws Exception {
        Path signing = dir.resolve("app.test"), verification = dir.resolve("platform.test");
        Files.write(signing, Base64.getEncoder().encode(app.getPrivate().getEncoded()));
        Files.write(verification, Base64.getEncoder().encode(platform.getPublic().getEncoded()));
        env.setActiveProfiles("test");
        env.withProperty("mall.sandbox-enabled", "true")
                .withProperty("MALL_PUBLIC_BASE_URL", "https://mall.example")
                .withProperty("MALL_ENABLE_ALIPAY", "1")
                .withProperty("ALIPAY_GATEWAY", "https://openapi-sandbox.dl.alipaydev.com/gateway.do")
                .withProperty("ALIPAY_APP_ID", APP).withProperty("ALIPAY_SELLER_ID", SELLER)
                .withProperty("ALIPAY_CHANNELS", "wap,page,app")
                .withProperty("MALL_DIRECT_MERCHANT_IDS", "home")
                .withProperty("ALIPAY_PRIVATE_KEY_FILE", signing.toString())
                .withProperty("ALIPAY_PUBLIC_KEY_FILE", verification.toString());
        var channels = new PaymentChannels(env);
        payments = new PaymentService(sessions, orders, db, dao, new AlipayGateway(json, channels),
                mock(WechatPayGateway.class), channels, attempts);
        order.setId("o_1");
        order.setUserId("buyer");
        order.setMerchantId("home");
        order.setNumber("LY001");
        order.setTotalCents(1L);
        order.setExpiresAt(now() + 900);
        order.setStatus("pending_payment");
        when(sessions.current(any(), any())).thenReturn(BUYER);
        when(sessions.development()).thenReturn(true);
        when(orders.requireOrder(eq(order.getId()), anyBoolean())).thenReturn(order);
        when(db.settings()).thenReturn(Map.of("rules_confirmed", true));
        when(db.transaction(any())).thenAnswer(a -> ((Supplier<?>) a.getArgument(0)).get());
        when(dao.latestAlipay(order.getId(), false)).thenAnswer(a -> stored);
        doAnswer(a -> { stored = a.getArgument(0); return null; }).when(dao).insert(any(PaymentTrade.class));
    }

    private void enableApp() {
        env.withProperty("MALL_ENABLE_ALIPAY_APP", "1").withProperty("MALL_ALIPAY_ANDROID_APP_ID", APP);
    }

    private List<String> alipayChannels() {
        return payments.methods(BUYER, order.getId()).methods().stream().filter(m -> "alipay".equals(m.id()))
                .findFirst().orElseThrow().channels();
    }

    private void rejectApp() {
        assertThatThrownBy(() -> payments.createAlipay(BUYER, order.getId(), "app")).isInstanceOf(Api.Error.class);
        verify(dao, never()).insert(any(PaymentTrade.class));
    }

    @Test void requiresExplicitSwitchExactAndroidAppAndChannelWithoutChangingWebProducts() {
        assertThat(alipayChannels()).containsExactly("wap", "page");
        rejectApp();
        env.withProperty("MALL_ALIPAY_ANDROID_APP_ID", APP);
        rejectApp();
        env.withProperty("MALL_ENABLE_ALIPAY_APP", "1").withProperty("MALL_ALIPAY_ANDROID_APP_ID", "2026000000000001");
        rejectApp();
        enableApp();
        assertThat(alipayChannels()).containsExactly("wap", "page", "app");
        env.withProperty("ALIPAY_CHANNELS", "wap,page");
        rejectApp();
        JsonNode web = json.valueToTree(payments.createAlipay(BUYER, order.getId(), "page"));
        assertThat(web.has("form")).isTrue();
        assertThat(web.has("order_info") || web.has("app_id")).isFalse();
        assertThat(web.path("channel").asText()).isEqualTo("page");
        assertThat(web.path("order_id").asText()).isEqualTo(order.getId());
    }

    @Test void independentMerchantMayUseWebButNotCompanyApp() {
        enableApp();
        env.withProperty("ALIPAY_MERCHANT_ROUTES", "tea:TEA")
                .withProperty("ALIPAY_TEA_APP_ID", "2026000000000001")
                .withProperty("ALIPAY_TEA_SELLER_ID", "2088000000000001")
                .withProperty("ALIPAY_TEA_CHANNELS", "wap,app")
                .withProperty("ALIPAY_TEA_PRIVATE_KEY_FILE", env.getRequiredProperty("ALIPAY_PRIVATE_KEY_FILE"))
                .withProperty("ALIPAY_TEA_PUBLIC_KEY_FILE", env.getRequiredProperty("ALIPAY_PUBLIC_KEY_FILE"));
        order.setMerchantId("tea");
        assertThat(alipayChannels()).containsExactly("wap");
        rejectApp();
    }

    @Test void invalidOrderAndPreviouslyStartedWechatNeverCreateAnAppTrade() {
        enableApp();
        order.setTotalCents(0L);
        rejectApp();
        order.setTotalCents(1L);
        order.setExpiresAt(now() - 1);
        rejectApp();
        order.setExpiresAt(now() + 900);
        order.setStatus("cancelled");
        rejectApp();
        order.setStatus("pending_payment");
        when(attempts.attempt("payment", order.getId())).thenReturn(new IntegrationAttempt());
        rejectApp();
    }

    @Test void signedOrderUsesOnlyPersistedFieldsAndCanBePassedDirectlyToTheSdk() throws Exception {
        enableApp();
        var api = MockMvcBuilders.standaloneSetup(new PaymentController(payments, sessions)).build();
        var response = api.perform(post("/mall-api/orders/o_1/payment/alipay").contentType("application/json")
                .content("{\"channel\":\"app\"}")).andReturn().getResponse();
        assertThat(response.getStatus()).isEqualTo(200);
        assertThat(response.getHeader("Cache-Control")).isEqualTo("no-store");
        verify(orders).access(BUYER, order, true);
        var data = json.readTree(response.getContentAsByteArray()).path("data");
        assertThat(data.path("method").asText()).isEqualTo("alipay");
        assertThat(data.path("mode").asText()).isEqualTo("gateway");
        assertThat(data.path("channel").asText()).isEqualTo("app");
        assertThat(data.path("order_id").asText()).isEqualTo("o_1");
        assertThat(data.path("app_id").asText()).isEqualTo(APP);
        assertThat(data.path("sandbox").asBoolean()).isTrue();
        assertThat(data.path("amount_cents").asLong()).isEqualTo(1);
        assertThat(data.has("form") || data.has("qr_code")).isFalse();
        String orderInfo = data.path("order_info").asText();
        assertThat(orderInfo).startsWith("app_id=").doesNotContain(" ", "?", "return_url", "quit_url");
        Map<String, String> params = new LinkedHashMap<>();
        for (String pair : orderInfo.split("&")) {
            String[] field = pair.split("=", 2);
            assertThat(params.put(field[0], URLDecoder.decode(field[1], UTF_8))).isNull();
        }
        assertThat(params.keySet()).containsExactly("app_id", "biz_content", "charset", "format", "method",
                "notify_url", "sign", "sign_type", "timestamp", "version");
        assertThat(params).containsEntry("method", "alipay.trade.app.pay").containsEntry("app_id", APP)
                .containsEntry("sign_type", "RSA2").containsEntry("charset", "utf-8")
                .containsEntry("notify_url", "https://mall.example/mall-api/payments/alipay/notify");
        var business = json.readTree(params.get("biz_content"));
        assertThat(business.path("subject").asText()).isEqualTo("澧沄臻品商城订单 LY001");
        assertThat(business.path("out_trade_no").asText()).isEqualTo(stored.getOutTradeNo());
        assertThat(business.path("total_amount").textValue()).isEqualTo("0.01");
        assertThat(business.path("seller_id").asText()).isEqualTo(SELLER);
        assertThat(business.path("product_code").asText()).isEqualTo("QUICK_MSECURITY_PAY");
        assertThat(business.path("time_expire").asText()).isEqualTo(
                LocalDateTime.ofEpochSecond(order.getExpiresAt(), 0, ZoneOffset.ofHours(8))
                        .format(DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss")));
        byte[] signed = Base64.getDecoder().decode(params.remove("sign"));
        Signature verifier = Signature.getInstance("SHA256withRSA");
        verifier.initVerify(app.getPublic());
        verifier.update(content(params));
        assertThat(verifier.verify(signed)).isTrue();
        assertThat(data.path("trade_no").asText()).isEqualTo(stored.getOutTradeNo());
        assertThat(payments.createAlipay(BUYER, order.getId(), "app").tradeNo()).isEqualTo(stored.getOutTradeNo());
        assertThat(payments.createAlipay(BUYER, order.getId(), "wap").tradeNo()).isEqualTo(stored.getOutTradeNo());
        verify(dao, times(1)).insert(any(PaymentTrade.class));
        verify(orders, never()).markPaid(any(), any(), any(), anyLong(), anyBoolean());
    }

    private static byte[] content(Map<String, String> fields) {
        return fields.entrySet().stream().map(e -> e.getKey() + "=" + e.getValue())
                .collect(Collectors.joining("&")).getBytes(UTF_8);
    }

    @Test void changedOrderAmountOrPayeeCannotReuseOrReplaceAStartedTrade() {
        enableApp();
        payments.createAlipay(BUYER, order.getId(), "app");
        order.setTotalCents(2L);
        assertThatThrownBy(() -> payments.createAlipay(BUYER, order.getId(), "app")).isInstanceOf(Api.Error.class);
        order.setTotalCents(1L);
        env.withProperty("ALIPAY_SELLER_ID", "2088000000000001");
        assertThatThrownBy(() -> payments.createAlipay(BUYER, order.getId(), "app")).isInstanceOf(Api.Error.class);
        verify(dao, times(1)).insert(any(PaymentTrade.class));
    }

    private boolean callback(String trade, String appId, String sellerId, String amount) throws Exception {
        var fields = new TreeMap<>(Map.of("app_id", appId, "seller_id", sellerId, "trade_status", "TRADE_SUCCESS",
                "trade_no", "T01", "out_trade_no", trade, "total_amount", amount));
        Signature signer = Signature.getInstance("SHA256withRSA");
        signer.initSign(platform.getPrivate());
        signer.update(content(fields));
        fields.put("sign", Base64.getEncoder().encodeToString(signer.sign()));
        fields.put("sign_type", "RSA2");
        byte[] payload = fields.entrySet().stream().map(e -> e.getKey() + "=" + URLEncoder.encode(e.getValue(), UTF_8))
                .collect(Collectors.joining("&")).getBytes(UTF_8);
        return payments.notifyAlipay(new ByteArrayInputStream(payload));
    }

    @Test void signedNotificationsMustAlsoMatchAppSellerAndAmount() throws Exception {
        enableApp();
        String trade = payments.createAlipay(BUYER, order.getId(), "app").tradeNo();
        when(dao.trade(trade, null, "alipay", true)).thenReturn(stored);
        assertThat(callback(trade, "2026000000000001", SELLER, "0.01")).isFalse();
        assertThat(callback(trade, APP, "2088000000000001", "0.01")).isFalse();
        assertThat(callback(trade, APP, SELLER, "0.02")).isFalse();
        verify(orders, never()).markPaid(any(), any(), any(), anyLong(), anyBoolean());
    }

    @Test void disablingNewAppOrdersDoesNotBlockAnExistingVerifiedCallback() throws Exception {
        enableApp();
        String trade = payments.createAlipay(BUYER, order.getId(), "app").tradeNo();
        env.withProperty("MALL_ENABLE_ALIPAY_APP", "0");
        when(dao.trade(trade, null, "alipay", true)).thenReturn(stored);
        assertThat(callback(trade, APP, SELLER, "0.01")).isTrue();
        stored.setStatus("paid");
        stored.setProviderReference("T01");
        assertThat(callback(trade, APP, SELLER, "0.01")).isTrue();
        verify(orders, times(1)).markPaid(order.getId(), "T01", "alipay", 1L, false);
    }
}
