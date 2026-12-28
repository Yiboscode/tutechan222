package cn.jianyun.mall.service;

import cn.jianyun.mall.model.Order;
import cn.jianyun.mall.utils.Api;
import cn.jianyun.mall.vo.PaymentResponses.CashierForm;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

import java.io.IOException;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.GeneralSecurityException;
import java.security.KeyFactory;
import java.security.PrivateKey;
import java.security.PublicKey;
import java.security.Signature;
import java.security.spec.PKCS8EncodedKeySpec;
import java.security.spec.X509EncodedKeySpec;
import java.time.Duration;
import java.time.LocalDateTime;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.Base64;
import java.util.Locale;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.stream.Collectors;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.utils.Api.require;

@Component
public class AlipayGateway {
    private static final String SANDBOX = "https://openapi-sandbox.dl.alipaydev.com/gateway.do";
    private static final String LIVE = "https://openapi.alipay.com/gateway.do";
    private static final DateTimeFormatter TIME = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss");
    private static final ZoneOffset CHINA = ZoneOffset.ofHours(8);
    private static final HttpClient HTTP = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(15)).build();
    private final ObjectMapper json;
    private final PaymentChannels channels;
    private final String prefix;

    @Autowired
    public AlipayGateway(ObjectMapper json, PaymentChannels channels) {
        this(json, channels, "ALIPAY_");
    }

    private AlipayGateway(ObjectMapper json, PaymentChannels channels, String prefix) {
        this.json = json;
        this.channels = channels;
        this.prefix = prefix;
    }

    private String env(String key) { return channels.value(prefix + key); }
    private String endpoint() { return channels.value("ALIPAY_GATEWAY"); }
    public String appId() { return env("APP_ID"); }
    private String seller() { return env("SELLER_ID"); }
    public boolean sandbox() { return SANDBOX.equals(endpoint()); }
    public List<String> products() {
        // Only the configured company app may be launched from the Android client.
        boolean app = "ALIPAY_".equals(prefix) && "1".equals(channels.value("MALL_ENABLE_ALIPAY_APP"))
                && appId().matches("[0-9]{16}") && appId().equals(channels.value("MALL_ALIPAY_ANDROID_APP_ID"))
                && channels.alipayRoutes().containsValue(prefix);
        return app ? channels.products(prefix + "CHANNELS", "wap", "page", "precreate", "app")
                   : channels.products(prefix + "CHANNELS", "wap", "page", "precreate");
    }

    AlipayGateway merchant(String merchant) {
        String route = merchant == null ? null : channels.alipayRoutes().get(merchant);
        return route == null ? null : new AlipayGateway(json, channels, route);
    }

    List<AlipayGateway> accounts() {
        return channels.alipayRoutes().values().stream().distinct()
                .map(route -> new AlipayGateway(json, channels, route)).toList();
    }

    public boolean configured() {
        if (!"1".equals(channels.value("MALL_ENABLE_ALIPAY"))
                || !(channels.live() && LIVE.equals(endpoint()) || channels.sandbox() && sandbox())
                || !appId().matches("[0-9]{16}") || !seller().matches("[0-9]{16}") || channels.origin().isEmpty()) return false;
        try {
            var pair = loadKeys();
            return ((java.security.interfaces.RSAKey) pair.app()).getModulus().bitLength() >= 2048
                    && ((java.security.interfaces.RSAKey) pair.alipay()).getModulus().bitLength() >= 2048
                    && !((java.security.interfaces.RSAKey) pair.app()).getModulus()
                    .equals(((java.security.interfaces.RSAKey) pair.alipay()).getModulus());
        } catch (GeneralSecurityException | IOException | IllegalArgumentException exception) {
            return false;
        }
    }

    public String tradeNumber(Order order) {
        return "A" + cn.jianyun.mall.dao.DataStore.digest(order.getId() + "|" + order.getMerchantId()
                + "|" + appId() + "|" + seller() + "|" + endpoint()).substring(0, 31);
    }

    public boolean matches(Order order, String trade) {
        return configured() && tradeNumber(order).equals(trade);
    }

    private byte[] keyBytes(String name) throws IOException {
        String pem = Files.readString(Path.of(env(name)));
        return Base64.getDecoder().decode(pem.replaceAll("-----[^\\r\\n]+-----", "").replaceAll("\\s+", ""));
    }

    private PrivateKey privateKey() throws GeneralSecurityException, IOException {
        byte[] der = keyBytes("PRIVATE_KEY_FILE");
        KeyFactory factory = KeyFactory.getInstance("RSA");
        try {
            return factory.generatePrivate(new PKCS8EncodedKeySpec(der));
        } catch (java.security.spec.InvalidKeySpecException exception) {
            // Wrap the traditional PKCS#1 RSA key in a PKCS#8 PrivateKeyInfo.
            byte[] prefix = java.util.HexFormat.of().parseHex("020100300d06092a864886f70d0101010500");
            byte[] wrapped = der(4, der);
            byte[] value = new byte[prefix.length + wrapped.length];
            System.arraycopy(prefix, 0, value, 0, prefix.length);
            System.arraycopy(wrapped, 0, value, prefix.length, wrapped.length);
            return factory.generatePrivate(new PKCS8EncodedKeySpec(der(48, value)));
        }
    }

    private static byte[] der(int tag, byte[] value) {
        byte[] length = java.math.BigInteger.valueOf(value.length).toByteArray();
        int offset = length.length > 1 && length[0] == 0 ? 1 : 0;
        boolean shortLength = value.length < 128;
        int header = shortLength ? 2 : 2 + length.length - offset;
        byte[] encoded = new byte[header + value.length];
        encoded[0] = (byte) tag;
        encoded[1] = shortLength ? (byte) value.length : (byte) (0x80 | (length.length - offset));
        if (!shortLength) System.arraycopy(length, offset, encoded, 2, length.length - offset);
        System.arraycopy(value, 0, encoded, header, value.length);
        return encoded;
    }

    private record Keys(PrivateKey app, PublicKey alipay) {}

    private Keys loadKeys() throws GeneralSecurityException, IOException {
        return new Keys(privateKey(), KeyFactory.getInstance("RSA")
                .generatePublic(new X509EncodedKeySpec(keyBytes("PUBLIC_KEY_FILE"))));
    }

    private Keys keys() {
        require(configured(), "ALIPAY_NOT_CONFIGURED", "支付宝尚未配置", 503);
        try {
            return loadKeys();
        } catch (GeneralSecurityException | IOException | IllegalArgumentException exception) {
            throw new Api.Error("ALIPAY_CONFIGURATION", "支付宝密钥无法加载，请检查服务端配置", 503);
        }
    }

    private static String signatureContent(Map<String, String> parameters, boolean notification) {
        return new TreeMap<>(parameters).entrySet().stream()
                .filter(entry -> !entry.getKey().equals("sign") && (!notification || !entry.getKey().equals("sign_type"))
                        && entry.getValue() != null && !entry.getValue().isEmpty())
                .map(entry -> entry.getKey() + "=" + entry.getValue()).collect(Collectors.joining("&"));
    }

    private static boolean verify(PublicKey key, String content, String encoded) {
        try {
            Signature signature = Signature.getInstance("SHA256withRSA");
            signature.initVerify(key);
            signature.update(content.getBytes(StandardCharsets.UTF_8));
            return signature.verify(Base64.getDecoder().decode(encoded));
        } catch (GeneralSecurityException | IllegalArgumentException exception) {
            return false;
        }
    }

    public boolean verifyNotification(Map<String, String> params) {
        Keys keys = keys();

        return "RSA2".equals(params.get("sign_type")) && appId().equals(params.get("app_id"))
                && seller().equals(params.get("seller_id"))
                && verify(keys.alipay(), signatureContent(params, true), params.getOrDefault("sign", ""));
    }

    public CashierForm web(Order order, String trade, String channel) {
        require(("wap".equals(channel) || "page".equals(channel)) && products().contains(channel)
                        && prefix.equals(channels.alipayRoutes().get(order.getMerchantId()))
                        && tradeNumber(order).equals(trade),
                "ALIPAY_PRODUCT", "此商户未开通对应的支付宝网站支付产品", 409);
        require(order.getExpiresAt() != null && order.getExpiresAt() > now(), "ORDER_EXPIRED", "订单已过期", 409);
        boolean wap = "wap".equals(channel);
        // The return page uses this ID to check the buyer's order. Neither redirect confirms payment.
        String back = channels.origin() + "/pages/liyun-work/customer?tab=orders&orderId=" + encode(order.getId());
        var business = new TreeMap<>(Map.of("out_trade_no", trade, "total_amount", yuan(order.getTotalCents()),
                "subject", "澧沄臻品商城订单 " + order.getNumber(),
                "time_expire", LocalDateTime.ofEpochSecond(order.getExpiresAt(), 0, CHINA).format(TIME),
                "product_code", wap ? "QUICK_WAP_WAY" : "FAST_INSTANT_TRADE_PAY"));
        if (wap) {
            business.put("quit_url", back);
            business.put("seller_id", seller());
        }
        return new CashierForm(endpoint(), signed(keys(), wap ? "alipay.trade.wap.pay" : "alipay.trade.page.pay",
                business, true, back));
    }

    record AppOrder(String appId, String orderInfo) {}

    AppOrder app(Order order, String trade) {
        require(products().contains("app") && prefix.equals(channels.alipayRoutes().get(order.getMerchantId()))
                        && tradeNumber(order).equals(trade),
                "ALIPAY_PRODUCT", "当前商户或应用未开通支付宝 App 支付", 409);
        require(order.getExpiresAt() != null && order.getExpiresAt() > now(), "ORDER_EXPIRED", "订单已过期", 409);
        var business = new TreeMap<>(Map.of("out_trade_no", trade, "total_amount", yuan(order.getTotalCents()),
                "subject", "澧沄臻品商城订单 " + order.getNumber(), "seller_id", seller(),
                "time_expire", LocalDateTime.ofEpochSecond(order.getExpiresAt(), 0, CHINA).format(TIME),
                "product_code", "QUICK_MSECURITY_PAY"));
        var fields = signed(keys(), "alipay.trade.app.pay", business, true, null);
        // Sign the original values first. Android passes this once-encoded string to the SDK unchanged.
        return new AppOrder(fields.get("app_id"), encodedParams(fields));
    }

    public String precreate(Order order, String trade) {
        require(products().contains("precreate"), "ALIPAY_PRODUCT", "此商户未开通当面付", 409);
        JsonNode response = call("alipay.trade.precreate", Map.of("out_trade_no", trade,
                "total_amount", yuan(order.getTotalCents()), "subject", "澧沄臻品商城订单 " + order.getNumber(),
                "timeout_express", Math.max(1, (order.getExpiresAt() - now()) / 60) + "m"), true);
        String qr = response.path("qr_code").asText("");
        require(success(response) && !qr.isEmpty(), "ALIPAY_PRECREATE", "支付宝下单失败：" + message(response), 502);
        return qr;
    }

    public Notice query(String trade) {
        JsonNode response = call("alipay.trade.query", Map.of("out_trade_no", trade), false);
        if (!success(response)) {
            return new Notice(null, null, null,
                    "ACQ.TRADE_NOT_EXIST".equals(response.path("sub_code").asText()) ? "NOT_FOUND" : "UNKNOWN");
        }
        require(trade.equals(string(response, "out_trade_no"))
                        && (!response.hasNonNull("seller_id") || seller().equals(string(response, "seller_id"))),
                "ALIPAY_SUBJECT", "支付宝查单收款主体或订单不一致", 502);
        return new Notice(string(response, "out_trade_no"), string(response, "trade_no"),
                string(response, "total_amount"), string(response, "trade_status"));
    }

    public String refund(String trade, String originalReference, long amount, String requestNumber, String reason) {
        return submitRefund(trade, originalReference, amount, requestNumber, reason,
                (method, body) -> call(method, body, false));
    }

    static String submitRefund(String trade, String originalReference, long amount, String requestNumber, String reason,
                               java.util.function.BiFunction<String, Map<String, String>, JsonNode> invoke) {
        require(trade != null && !trade.isBlank() && originalReference != null && !originalReference.isBlank()
                && requestNumber != null && !requestNumber.isBlank() && amount > 0,
                "ALIPAY_REFUND", "原支付信息、退款请求号或金额无效", 409);
        String limitedReason = reason.substring(0, reason.offsetByCodePoints(0, Math.min(80, reason.codePointCount(0, reason.length()))));
        JsonNode response = invoke.apply("alipay.trade.refund", Map.of("out_trade_no", trade, "refund_amount", yuan(amount),
                "out_request_no", requestNumber, "refund_reason", limitedReason));
        require(success(response), "ALIPAY_REFUND", "支付宝退款未成功：" + message(response), 502);
        require(trade.equals(string(response, "out_trade_no")) && originalReference.equals(string(response, "trade_no"))
                && (!response.has("out_request_no") || requestNumber.equals(string(response, "out_request_no"))),
                "ALIPAY_REFUND", "支付宝退款响应订单号或退款请求号不一致", 502);

        String change = string(response, "fund_change");
        if ("Y".equals(change)) {
            // refund_fee is cumulative. Only the query identifies an individual partial refund.
            long cumulative = refundCents(response, "refund_fee");
            require(cumulative >= amount, "ALIPAY_REFUND", "支付宝累计退款金额不足", 502);
            if (cumulative == amount) return originalReference + ":" + requestNumber;
        } else {
            require(!response.hasNonNull("fund_change") || "N".equals(change) || "".equals(change),
                    "ALIPAY_REFUND", "支付宝退款资金状态未知", 502);
        }
        // An inconclusive or premature query throws. The outbox retains the original number and amount for retry.
        JsonNode result = invoke.apply("alipay.trade.fastpay.refund.query",
                Map.of("out_trade_no", trade, "out_request_no", requestNumber));
        require(success(result) && "REFUND_SUCCESS".equals(string(result, "refund_status"))
                        && trade.equals(string(result, "out_trade_no")) && originalReference.equals(string(result, "trade_no"))
                        && requestNumber.equals(string(result, "out_request_no")) && refundCents(result, "refund_amount") == amount,
                "ALIPAY_REFUND", "支付宝未确认本次退款的交易、请求号与金额", 502);
        return originalReference + ":" + requestNumber;
    }

    private static long refundCents(JsonNode response, String field) {
        String value = string(response, field);
        require(value != null && value.matches("[0-9]{1,14}(\\.[0-9]{1,2})?"),
                "ALIPAY_REFUND", "支付宝退款金额缺失或格式错误", 502);
        return new java.math.BigDecimal(value).movePointRight(2).longValueExact();
    }

    public record Notice(String orderNumber, String reference, String amount, String state) {
        public boolean paid() { return "TRADE_SUCCESS".equals(state) || "TRADE_FINISHED".equals(state); }
    }

    private static String string(JsonNode node, String key) { return node.path(key).textValue(); }
    private static boolean success(JsonNode node) { return "10000".equals(string(node, "code")); }
    private static String message(JsonNode node) {
        String detail = node.path("sub_msg").asText("");
        return detail.isEmpty() ? node.path("msg").asText("") : detail;
    }

    private static String yuan(long amount) {
        return String.format(Locale.ROOT, "%d.%02d", amount / 100, amount % 100);
    }

    private Map<String,String> signed(Keys keys, String method, Map<String,String> business,
                                      boolean notify, String returnUrl) {
        try {
            Map<String, String> params = new TreeMap<>(Map.of("app_id", appId(), "method", method, "format", "JSON",
                    "charset", "utf-8", "sign_type", "RSA2", "version", "1.0", "biz_content", json.writeValueAsString(business),
                    "timestamp", LocalDateTime.now(CHINA).format(TIME)));
            if (notify) params.put("notify_url", channels.origin() + "/mall-api/payments/alipay/notify");
            if (returnUrl != null) params.put("return_url", returnUrl);
            Signature signature = Signature.getInstance("SHA256withRSA");
            signature.initSign(keys.app());
            signature.update(signatureContent(params, false).getBytes(StandardCharsets.UTF_8));
            params.put("sign", Base64.getEncoder().encodeToString(signature.sign()));
            return params;
        } catch (IOException | GeneralSecurityException exception) {
            throw new Api.Error("ALIPAY_SIGN", "无法完成支付宝交易签名", 503);
        }
    }

    private JsonNode call(String method, Map<String, String> business, boolean notify) {
        Keys keys = keys();
        String content;
        try {
            Map<String,String> params = signed(keys, method, business, notify, null);
            String form = encodedParams(params);
            HttpResponse<String> response = HTTP.send(HttpRequest.newBuilder(URI.create(endpoint())).timeout(Duration.ofSeconds(15))
                    .header("Content-Type", "application/x-www-form-urlencoded;charset=utf-8")
                    .POST(HttpRequest.BodyPublishers.ofString(form)).build(), HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
            require(response.statusCode() >= 200 && response.statusCode() < 300,
                    "ALIPAY_NETWORK", "暂时无法连接支付宝，订单状态未改变", 502);
            content = response.body();
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
            throw new Api.Error("ALIPAY_NETWORK", "暂时无法连接支付宝，订单状态未改变", 502);
        } catch (IOException exception) {
            throw new Api.Error("ALIPAY_NETWORK", "暂时无法连接支付宝，订单状态未改变", 502);
        }
        String node = method.replace('.', '_') + "_response";
        try (com.fasterxml.jackson.core.JsonParser parser = json.createParser(content)) {
            require(parser.nextToken() == com.fasterxml.jackson.core.JsonToken.START_OBJECT,
                    "ALIPAY_RESPONSE", "支付宝响应格式无效", 502);
            JsonNode responseNode = null;
            String signedContent = null;
            String signedHash = "";
            while (parser.nextToken() == com.fasterxml.jackson.core.JsonToken.FIELD_NAME) {
                String key = parser.currentName();
                parser.nextToken();
                int start = Math.toIntExact(parser.currentTokenLocation().getCharOffset());
                if (node.equals(key)) {
                    responseNode = json.readTree(parser);
                    signedContent = content.substring(start, Math.toIntExact(parser.currentLocation().getCharOffset()));
                } else if ("sign".equals(key)) {
                    signedHash = parser.getValueAsString("");
                } else {
                    parser.skipChildren();
                }
            }
            require(responseNode != null && responseNode.isObject(), "ALIPAY_RESPONSE", "支付宝响应缺少业务节点", 502);
            require(verify(keys.alipay(), signedContent, signedHash), "ALIPAY_SIGNATURE", "支付宝响应验签失败", 502);
            return responseNode;
        } catch (IOException exception) {
            throw new Api.Error("ALIPAY_RESPONSE", "支付宝响应无法解析", 502);
        }
    }

    private static String encodedParams(Map<String, String> fields) {
        return new TreeMap<>(fields).entrySet().stream()
                .map(entry -> encode(entry.getKey()) + "=" + encode(entry.getValue())).collect(Collectors.joining("&"));
    }

    private static String encode(String value) { return URLEncoder.encode(value, StandardCharsets.UTF_8); }
}
