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
import org.junit.jupiter.api.*;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.springframework.context.annotation.AnnotationConfigApplicationContext;
import org.springframework.context.annotation.ComponentScan;
import org.springframework.context.annotation.FilterType;
import org.springframework.mock.env.MockEnvironment;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

import java.io.ByteArrayInputStream;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.*;
import java.util.*;
import java.util.function.Supplier;
import java.util.stream.Collectors;

import static cn.jianyun.mall.dao.DataStore.now;
import static org.assertj.core.api.Assertions.*;
import static org.mockito.Mockito.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;

class WebPaymentTest {
    private static final String ORIGIN = "https://mall.example";
    private static final String LIVE = "https://openapi.alipay.com/gateway.do";
    private static final String DEV = "https://openapi-sandbox.dl.alipaydev.com/gateway.do";
    private static KeyPair app, platform;
    private final ObjectMapper json = new ObjectMapper();
    private final MockEnvironment env = new MockEnvironment();
    private final DataStore db = mock(DataStore.class);
    private final PaymentDao dao = mock(PaymentDao.class);
    private final PaymentIntegrationMapper attempts = mock(PaymentIntegrationMapper.class);
    private final OrderService orders = mock(OrderService.class);
    private final Order order = new Order();
    private final AnnotationConfigApplicationContext context = new AnnotationConfigApplicationContext();
    private MockMvc api;
    private PaymentService payments;
    private AlipayGateway gateway;

    @ComponentScan(basePackageClasses = PaymentService.class, useDefaultFilters = false,
            includeFilters = @ComponentScan.Filter(type = FilterType.REGEX,
                    pattern = "cn\\.jianyun\\.mall\\.service\\.(AlipayGateway|PaymentService|PaymentChannels)"))
    static class Services {}

    @BeforeAll static void keys() throws Exception {
        var generator = KeyPairGenerator.getInstance("RSA");
        generator.initialize(2048);
        app = generator.generateKeyPair();
        platform = generator.generateKeyPair();
    }

    @BeforeEach void setup(@TempDir Path dir) throws Exception {
        Path signing = dir.resolve("app.test"), verification = dir.resolve("platform.test");
        Files.write(signing, Base64.getEncoder().encode(app.getPrivate().getEncoded()));
        Files.write(verification, Base64.getEncoder().encode(platform.getPublic().getEncoded()));
        env.setActiveProfiles("prod");
        env.withProperty("MALL_PUBLIC_BASE_URL", ORIGIN).withProperty("MALL_ENABLE_ALIPAY", "1")
            .withProperty("ALIPAY_GATEWAY", LIVE).withProperty("ALIPAY_APP_ID", "2026000000000000")
            .withProperty("ALIPAY_SELLER_ID", "2088000000000000").withProperty("ALIPAY_CHANNELS", "wap,page")
            .withProperty("MALL_DIRECT_MERCHANT_IDS", "m_home,m_water")
            .withProperty("ALIPAY_PRIVATE_KEY_FILE", signing.toString()).withProperty("ALIPAY_PUBLIC_KEY_FILE", verification.toString());
        order.setId("o_1"); order.setUserId("u1"); order.setNumber("LY001");
        order.setMerchantId("m_home"); order.setStatus("pending_payment");
        order.setTotalCents(1205L); order.setExpiresAt(now() + 900);
        var auth = mock(SessionService.class);
        when(auth.current(any(), any())).thenReturn(Map.of("id", "u1"));
        when(orders.requireOrder(eq("o_1"), anyBoolean())).thenReturn(order);
        when(db.settings()).thenReturn(Map.of("rules_confirmed", true));
        when(db.transaction(any())).thenAnswer(a -> ((Supplier<?>) a.getArgument(0)).get());
        context.setEnvironment(env);
        context.registerBean(ObjectMapper.class, () -> json);
        context.registerBean(SessionService.class, () -> auth);
        context.registerBean(WechatPayGateway.class, () -> mock(WechatPayGateway.class));
        context.registerBean(PaymentIntegrationMapper.class, () -> attempts);
        context.registerBean(OrderService.class, () -> orders);
        context.registerBean(DataStore.class, () -> db);
        context.registerBean(PaymentDao.class, () -> dao);
        context.register(Services.class, PaymentController.class);
        context.refresh();
        payments = context.getBean(PaymentService.class);
        gateway = context.getBean(AlipayGateway.class);
        api = MockMvcBuilders.standaloneSetup(context.getBean(PaymentController.class)).build();
    }

    @AfterEach void stop() { context.close(); }

    private JsonNode checkout(String channel) throws Exception {
        var response = api.perform(post("/mall-api/orders/o_1/payment/alipay").contentType("application/json")
            .content("{\"channel\":\"" + channel + "\"}")).andReturn().getResponse();
        assertThat(response.getStatus()).isEqualTo(200);
        return json.readTree(response.getContentAsByteArray()).path("data");
    }

    private JsonNode methods() throws Exception {
        return json.readTree(api.perform(get("/mall-api/payments/methods").param("orderId", "o_1"))
                .andReturn().getResponse().getContentAsByteArray()).at("/data/methods");
    }

    @Test void offeredProductsDependOnApprovalAndOrderOwnerMerchant() throws Exception {
        assertThat(methods().at("/0/channels").toString()).isEqualTo("[\"wap\",\"page\"]");
        order.setMerchantId("unrelated");
        assertThat(methods().size()).isZero();
        assertThatThrownBy(() -> checkout("wap")).hasRootCauseInstanceOf(Api.Error.class);
        verify(dao, never()).insert(any(PaymentTrade.class));
    }

    @Test void independentMerchantNeverInheritsTheCompanyApplication() throws Exception {
        env.withProperty("ALIPAY_MERCHANT_ROUTES", "m_tea:TEA")
            .withProperty("ALIPAY_TEA_APP_ID", "2026000000000001")
            .withProperty("ALIPAY_TEA_SELLER_ID", "2088000000000001")
            .withProperty("ALIPAY_TEA_CHANNELS", "wap")
            .withProperty("ALIPAY_TEA_PUBLIC_KEY_FILE", env.getRequiredProperty("ALIPAY_PUBLIC_KEY_FILE"))
            .withProperty("ALIPAY_TEA_PRIVATE_KEY_FILE", env.getRequiredProperty("ALIPAY_PRIVATE_KEY_FILE"));
        order.setMerchantId("m_tea");
        assertThat(methods().at("/0/channels").toString()).isEqualTo("[\"wap\"]");
        assertThat(checkout("wap").at("/form/fields/app_id").asText()).isEqualTo("2026000000000001");
        env.setProperty("ALIPAY_TEA_APP_ID", "");
        assertThat(methods().size()).isZero();
        env.setProperty("ALIPAY_TEA_APP_ID", "2026000000000000");
        assertThat(methods().size()).isZero();
    }

    @Test void productOrRulesNotReadyCannotCreateTrade() throws Exception {
        env.setProperty("ALIPAY_CHANNELS", "jsapi");
        assertThat(methods().size()).isZero();
        assertThatThrownBy(() -> checkout("wap")).hasRootCauseInstanceOf(Api.Error.class);
        env.setProperty("ALIPAY_CHANNELS", "wap");
        assertThatThrownBy(() -> checkout("page")).hasRootCauseInstanceOf(Api.Error.class);
        when(db.settings()).thenReturn(Map.of("rules_confirmed", false));
        assertThat(methods().size()).isZero();
        assertThatThrownBy(() -> checkout("wap")).hasRootCauseInstanceOf(Api.Error.class);
        verify(dao, never()).insert(any(PaymentTrade.class));
    }

    @Test void existingWechatPaymentCannotOpenAnIndependentAlipayCashier() throws Exception {
        when(attempts.attempt("payment", "o_1")).thenReturn(new IntegrationAttempt());
        assertThat(methods().size()).isZero();
        assertThatThrownBy(() -> checkout("wap")).hasRootCauseInstanceOf(Api.Error.class);
        verify(dao, never()).insert(any(PaymentTrade.class));
    }

    @ParameterizedTest @CsvSource({"wap,alipay.trade.wap.pay,QUICK_WAP_WAY", "page,alipay.trade.page.pay,FAST_INSTANT_TRADE_PAY"})
    void emitsSignedPostParametersFromStoredOrder(String channel, String method, String product) throws Exception {
        var trade = checkout(channel);
        assertThat(trade.path("mode").asText()).isEqualTo("gateway");
        assertThat(trade.path("channel").asText()).isEqualTo(channel);
        assertThat(trade.path("order_id").asText()).isEqualTo(order.getId());
        assertThat(trade.path("sandbox").asBoolean(true)).isFalse();
        assertThat(trade.at("/form/action").asText()).isEqualTo(LIVE);
        var params = trade.at("/form/fields");
        assertThat(params.path("method").asText()).isEqualTo(method);
        assertThat(params.path("return_url").asText()).isEqualTo(ORIGIN + "/pages/liyun-work/customer?tab=orders&orderId=o_1");
        assertThat(params.path("notify_url").asText()).isEqualTo(ORIGIN + "/mall-api/payments/alipay/notify");
        var biz = json.readTree(params.path("biz_content").asText());
        assertThat(biz.path("product_code").asText()).isEqualTo(product);
        assertThat(biz.path("total_amount").asText()).isEqualTo("12.05");
        assertThat(biz.path("out_trade_no").asText()).isEqualTo(trade.path("trade_no").asText());
        assertThat(biz.path("time_expire").asText()).isNotBlank();
        if ("wap".equals(channel)) {
            assertThat(biz.path("quit_url").asText()).isEqualTo(params.path("return_url").asText());
            assertThat(biz.path("seller_id").asText()).isEqualTo(env.getProperty("ALIPAY_SELLER_ID"));
        }
        var fields = new TreeMap<String, String>();
        params.fields().forEachRemaining(e -> fields.put(e.getKey(), e.getValue().asText()));
        var signature = Base64.getDecoder().decode(fields.remove("sign"));
        var verifier = Signature.getInstance("SHA256withRSA");
        verifier.initVerify(app.getPublic());
        verifier.update(content(fields));
        assertThat(verifier.verify(signature)).isTrue();
        assertThat(checkout(channel).path("trade_no").asText()).isEqualTo(trade.path("trade_no").asText());
    }

    @ParameterizedTest @CsvSource({"m_water", "m_home"})
    void oneCentWapUsesOnlyStoredOrderAndRejectsSimulatedConfirmation(String merchant) throws Exception {
        env.setProperty("ALIPAY_CHANNELS", "wap");
        order.setMerchantId(merchant);
        order.setTotalCents(1L);
        assertThat(methods().at("/0/channels").toString()).isEqualTo("[\"wap\"]");
        var receipt = checkout("wap");
        var biz = json.readTree(receipt.at("/form/fields/biz_content").asText());
        assertThat(biz.path("total_amount").asText()).isEqualTo("0.01");
        assertThat(receipt.path("amount_cents").asLong()).isOne();
        assertThat(biz.path("out_trade_no").asText()).isEqualTo(gateway.tradeNumber(order));
        assertThatThrownBy(() -> api.perform(post("/mall-api/orders/o_1/payment/alipay/confirm")
                .contentType("application/json").content(json.createObjectNode()
                        .put("trade_no", receipt.get("trade_no").asText()).toString())))
                .hasRootCauseInstanceOf(Api.Error.class);
        verify(orders, never()).markPaid(any(), any(), any(), anyLong(), anyBoolean());
    }

    @Test void webCashierRejectsMismatchedOrderOrMerchantBeforeSigning() {
        String number = gateway.tradeNumber(order);
        assertThatThrownBy(() -> gateway.web(order, number + "0", "wap")).isInstanceOf(Api.Error.class);
        order.setMerchantId("unrelated");
        assertThatThrownBy(() -> gateway.web(order, gateway.tradeNumber(order), "wap")).isInstanceOf(Api.Error.class);
    }

    @Test void cashierCallbackRoutesCannotBeChosenByTheBrowser() {
        assertThatThrownBy(() -> api.perform(post("/mall-api/orders/o_1/payment/alipay")
                .contentType("application/json").content("{\"channel\":\"wap\",\"return_url\":\"https://other.example\"}")))
                .hasRootCauseInstanceOf(Api.Error.class);
        verify(dao, never()).insert(any(PaymentTrade.class));
    }

    @Test void anInvalidSignerMustNotLeaveAnOrderLockedToThatProvider() throws Exception {
        Files.writeString(Path.of(env.getRequiredProperty("ALIPAY_PRIVATE_KEY_FILE")), "bad fixture");
        assertThat(methods().size()).isZero();
        assertThatThrownBy(() -> checkout("wap")).hasRootCauseInstanceOf(Api.Error.class);
        verify(dao, never()).insert(any(PaymentTrade.class));
    }

    @Test void realAndSandboxCredentialsDoNotCrossProfiles() {
        assertThat(gateway.configured()).isTrue();
        env.setProperty("liyun.preview.enabled", "true");
        assertThat(gateway.configured()).isFalse();
        env.setProperty("liyun.preview.enabled", "false");
        env.setProperty("ALIPAY_SELLER_ID", "");
        assertThat(gateway.configured()).isFalse();
        env.setProperty("ALIPAY_SELLER_ID", "2088000000000000");
        env.setProperty("ALIPAY_GATEWAY", "https://unrelated.example/gateway.do");
        assertThat(gateway.configured()).isFalse();
        env.setProperty("ALIPAY_GATEWAY", DEV);
        assertThat(gateway.configured()).isFalse();
        env.setActiveProfiles("test");
        env.setProperty("mall.sandbox-enabled", "true");
        assertThat(gateway.configured()).isTrue();
        env.setProperty("ALIPAY_GATEWAY", LIVE);
        assertThat(gateway.configured()).isFalse();
    }

    private static byte[] content(Map<String, String> fields) {
        return fields.entrySet().stream().map(e -> e.getKey() + "=" + e.getValue())
                .collect(Collectors.joining("&")).getBytes(StandardCharsets.UTF_8);
    }

    private String notification(String seller, String amount) throws Exception {
        var fields = new TreeMap<>(Map.of("trade_status","TRADE_SUCCESS","out_trade_no",gateway.tradeNumber(order),"trade_no","T01",
                "seller_id",seller,"app_id","2026000000000000","total_amount",amount));
        var signature = Signature.getInstance("SHA256withRSA");
        signature.initSign(platform.getPrivate());
        signature.update(content(fields));
        return new String(content(fields), StandardCharsets.UTF_8) + "&sign_type=RSA2&sign=" +
                URLEncoder.encode(Base64.getEncoder().encodeToString(signature.sign()), StandardCharsets.UTF_8);
    }
    private boolean receive(String body) throws Exception {
        return payments.notifyAlipay(new ByteArrayInputStream(body.getBytes(StandardCharsets.UTF_8)));
    }

    @Test void authenticNotificationsSettleOnceAndCheckEveryRetry() throws Exception {
        var trade = new PaymentTrade();
        trade.setOrderId("o_1"); trade.setAmountCents(1205L); trade.setOutTradeNo(gateway.tradeNumber(order)); trade.setStatus("created");
        when(dao.trade(gateway.tradeNumber(order), null, "alipay", true)).thenReturn(trade);
        when(orders.markPaid("o_1", "T01", "alipay", 1205L, false)).thenReturn(order);
        String ok = notification("2088000000000000", "12.05");
        assertThat(receive(notification("2088000000000001", "12.05"))).isFalse();
        assertThat(receive(ok.replace("12.05","99.00"))).isFalse();
        assertThat(receive(ok + "&total_amount=12.05")).isFalse();
        assertThat(receive(ok)).isTrue();
        trade.setStatus("paid"); trade.setProviderReference("T01");
        assertThat(receive(ok)).isTrue();
        assertThat(receive(notification("2088000000000000", "12.06"))).isFalse();
        verify(orders, times(1)).markPaid("o_1", "T01", "alipay", 1205L, false);
    }
}
