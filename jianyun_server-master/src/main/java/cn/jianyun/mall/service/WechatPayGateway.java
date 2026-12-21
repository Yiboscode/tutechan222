package cn.jianyun.mall.service;

import cn.jianyun.mall.utils.Api;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.MissingNode;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;

import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;
import java.io.IOException;
import java.io.InputStream;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.GeneralSecurityException;
import java.security.KeyFactory;
import java.security.PublicKey;
import java.security.interfaces.RSAPrivateKey;
import java.security.interfaces.RSAPublicKey;
import java.security.Signature;
import java.security.cert.CertificateException;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.security.spec.PKCS8EncodedKeySpec;
import java.security.spec.X509EncodedKeySpec;
import java.time.Duration;
import java.util.Base64;
import java.util.List;
import java.util.Locale;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.utils.Api.require;

@Component
@RequiredArgsConstructor
public class WechatPayGateway {
    private static final String API = "https://api.mch.weixin.qq.com";
    private final ObjectMapper json;
    private final PaymentChannels channels;
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(15)).build();

    public String merchantId() { return env("WECHATPAY_MCH_ID"); }
    public String appId() { return env("WECHATPAY_APP_ID"); }
    public String androidAppId() { return env("WECHATPAY_ANDROID_APP_ID"); }
    public String origin() { return channels.origin(); }

    public boolean configured() {
        if (!channels.live() || !"1".equals(env("MALL_ENABLE_WECHAT_PAY")) || !merchantId().matches("[0-9]{6,32}")
                || appId().isEmpty() || env("WECHATPAY_MERCHANT_SERIAL").isEmpty()
                || bytes(env("WECHATPAY_API_V3_KEY")).length != 32 || origin().isEmpty()) return false;
        // Validate the files before reserving the order for this provider. Read fresh on key rotation.
        try {
            var merchant = merchantKey();
            if (merchant.getModulus().bitLength() < 2048) return false;
            String file = env("WECHATPAY_PLATFORM_PUBLIC_KEY_FILE");
            if (!file.isEmpty() || !env("WECHATPAY_PLATFORM_KEY_ID").isEmpty()) {
                return !file.isEmpty() && !env("WECHATPAY_PLATFORM_KEY_ID").isEmpty()
                        && usablePlatformKey(merchant, publicKey(file));
            }
            for (String certFile : certificates()) {
                if (certFile.isEmpty()) continue;
                try {
                    X509Certificate cert = certificate(certFile);
                    cert.checkValidity();
                    if (usablePlatformKey(merchant, cert.getPublicKey())) return true;
                } catch (CertificateException | IOException | IllegalArgumentException ignored) {
                    // During certificate rotation there may be an expired predecessor.
                }
            }
        } catch (GeneralSecurityException | IOException | IllegalArgumentException ignored) {
            return false;
        }
        return false;
    }

    private RSAPrivateKey merchantKey() throws IOException, GeneralSecurityException {
        return (RSAPrivateKey) KeyFactory.getInstance("RSA")
                .generatePrivate(new PKCS8EncodedKeySpec(pem(env("WECHATPAY_PRIVATE_KEY_FILE"))));
    }

    private static PublicKey publicKey(String file) throws IOException, GeneralSecurityException {
        return KeyFactory.getInstance("RSA").generatePublic(new X509EncodedKeySpec(pem(file)));
    }

    private static X509Certificate certificate(String file) throws IOException, CertificateException {
        try (InputStream input = Files.newInputStream(Path.of(file))) {
            return (X509Certificate) CertificateFactory.getInstance("X.509").generateCertificate(input);
        }
    }

    private static boolean usablePlatformKey(RSAPrivateKey merchant, PublicKey platform) {
        return platform instanceof RSAPublicKey rsa && rsa.getModulus().bitLength() >= 2048
                && !rsa.getModulus().equals(merchant.getModulus());
    }

    public void requireConfigured() {
        require(configured(), "PAYMENT_NOT_CONFIGURED", "微信支付商户资料或平台验签密钥尚未配置", 503);
    }

    public record MessageHeaders(String timestamp, String nonce, String signature, String serial) {}

    public String sign(String content) {
        requireConfigured();
        try {
            Signature signer = Signature.getInstance("SHA256withRSA");
            signer.initSign(merchantKey());
            signer.update(bytes(content));
            return Base64.getEncoder().encodeToString(signer.sign());
        } catch (GeneralSecurityException | IOException | IllegalArgumentException exception) {
            throw new Api.Error("PAYMENT_CONFIGURATION", "商户签名私钥无法加载，请检查服务端配置", 503);
        }
    }

    public void verify(MessageHeaders head, byte[] body) {
        try {
            String ts = head.timestamp();
            require(ts != null && ts.matches("[0-9]{1,18}") && Math.abs(now() - Long.parseLong(ts)) <= 300,
                    "SIGNATURE_TIMESTAMP", "支付消息时间戳无效", 502);
            require(head.nonce() != null && head.nonce().length() >= 1 && head.nonce().length() <= 128
                            && head.serial() != null && !head.serial().isEmpty(), "SIGNATURE_HEADERS", "支付签名头不完整", 502);
            Signature verifier = Signature.getInstance("SHA256withRSA");
            verifier.initVerify(platformKey(head.serial()));
            verifier.update(bytes(ts + "\n" + head.nonce() + "\n"));
            verifier.update(body);
            verifier.update((byte) '\n');
            require(head.signature() != null && verifier.verify(Base64.getDecoder().decode(head.signature())),
                    "SIGNATURE_INVALID", "支付消息签名验证失败", 502);
        } catch (GeneralSecurityException | IllegalArgumentException exception) {
            throw new Api.Error("SIGNATURE_INVALID", "支付消息签名验证失败", 502);
        }
    }

    PublicKey platformKey(String serial) {
        String keyFile = env("WECHATPAY_PLATFORM_PUBLIC_KEY_FILE");
        if (!keyFile.isEmpty() && serial.equals(env("WECHATPAY_PLATFORM_KEY_ID"))) {
            try {
                return publicKey(keyFile);
            } catch (GeneralSecurityException | IOException | IllegalArgumentException e) {
                throw new Api.Error("PAYMENT_CONFIGURATION", "微信平台公钥无法加载", 503);
            }
        }
        for (String file : certificates()) {
            if (file.isEmpty()) continue;
            try {
                X509Certificate cert = certificate(file);
                if (!cert.getSerialNumber().toString(16).equalsIgnoreCase(serial.replaceFirst("^0+", ""))) continue;
                try {
                    cert.checkValidity();
                } catch (CertificateException exception) {
                    throw new Api.Error("PLATFORM_CERT_EXPIRED", "平台验签证书已过期或尚未生效", 502);
                }
                return cert.getPublicKey();
            } catch (CertificateException | IOException | IllegalArgumentException ignored) {
                // Allow multiple files during platform certificate rotations.
            }
        }
        throw new Api.Error("SIGNATURE_CERTIFICATE", "未知的平台签名证书，请更新服务端证书配置", 502);
    }

    public JsonNode decrypt(JsonNode resource) {
        require("AEAD_AES_256_GCM".equals(resource.path("algorithm").textValue()), "RESOURCE_ALGORITHM", "不支持的支付通知加密算法");
        try {
            String nonce = resource.path("nonce").textValue();
            String encrypted = resource.path("ciphertext").textValue();
            require(nonce != null && encrypted != null, "RESOURCE_INVALID", "支付通知解密失败");
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.DECRYPT_MODE, new SecretKeySpec(bytes(env("WECHATPAY_API_V3_KEY")), "AES"),
                    new GCMParameterSpec(128, bytes(nonce)));
            cipher.updateAAD(bytes(resource.path("associated_data").asText("")));
            return json.readTree(cipher.doFinal(Base64.getDecoder().decode(encrypted)));
        } catch (GeneralSecurityException | IOException | IllegalArgumentException exception) {
            throw new Api.Error("RESOURCE_INVALID", "支付通知解密失败", 400);
        }
    }

    public JsonNode query(String trade) {
        return request("GET", "/v3/pay/transactions/out-trade-no/" + encode(trade) + "?mchid=" + encode(merchantId()),
                null, trade);
    }

    public JsonNode request(String method, String path, Object body) {
        return request(method, path, body, null);
    }

    private JsonNode request(String method, String path, Object body, String queriedTrade) {
        requireConfigured();
        try {
            String payload = body == null ? "" : json.writeValueAsString(body);
            long timestamp = now();
            String nonce = SessionService.random(24);
            String signature = sign(method + "\n" + path + "\n" + timestamp + "\n" + nonce + "\n" + payload + "\n");
            String auth = "WECHATPAY2-SHA256-RSA2048 mchid=\"%s\",nonce_str=\"%s\",timestamp=\"%d\",serial_no=\"%s\",signature=\"%s\""
                    .formatted(merchantId(), nonce, timestamp, env("WECHATPAY_MERCHANT_SERIAL"), signature);
            HttpRequest.Builder request = HttpRequest.newBuilder(URI.create(API + path)).timeout(Duration.ofSeconds(15))
                    .header("Authorization", auth).header("Accept", "application/json").header("Content-Type", "application/json")
                    .header("User-Agent", "ZhangjiajieMall/1.0")
                    .method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofString(payload));
            if (!env("WECHATPAY_PLATFORM_PUBLIC_KEY_FILE").isEmpty() && !env("WECHATPAY_PLATFORM_KEY_ID").isEmpty()) {
                request.header("Wechatpay-Serial", env("WECHATPAY_PLATFORM_KEY_ID"));
            }
            HttpResponse<byte[]> response = http.send(request.build(), HttpResponse.BodyHandlers.ofByteArray());
            HttpHeaders hdr = response.headers();
            return verifiedResponse(new MessageHeaders(header(hdr, "Wechatpay-Timestamp"), header(hdr, "Wechatpay-Nonce"),
                    header(hdr, "Wechatpay-Signature"), header(hdr, "Wechatpay-Serial")),
                    response.statusCode(), response.body(), queriedTrade);
        } catch (com.fasterxml.jackson.core.JsonProcessingException exception) {
            throw new Api.Error("PAYMENT_PROVIDER", "支付服务返回了无法验证的数据", 502);
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
            throw new Api.Error("PAYMENT_NETWORK", "支付服务连接失败，订单状态尚未改变", 502);
        } catch (IOException exception) {
            throw new Api.Error("PAYMENT_NETWORK", "支付服务连接失败，订单状态尚未改变", 502);
        }
    }

    JsonNode verifiedResponse(MessageHeaders headers, int status, byte[] body, String queriedTrade) throws IOException {
        verify(headers, body);
        // Only a direct APP order-number lookup can report an absent order. A missing node
        // cannot be supplied by a normal JSON response, which must be an object below.
        if (status == 404 && queriedTrade != null && queriedTrade.matches("A[0-9a-f]{31}")) {
            JsonNode error = json.reader().with(DeserializationFeature.FAIL_ON_TRAILING_TOKENS)
                    .with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY).readTree(body);
            if (error != null && "ORDER_NOT_EXIST".equals(error.path("code").textValue())) {
                var fields = error.fieldNames();
                while (fields.hasNext()) {
                    require(List.of("code", "message", "detail").contains(fields.next()), "PAYMENT_PROVIDER",
                            "支付查询返回了无法验证的数据", 502);
                }
                return MissingNode.getInstance();
            }
        }
        require(status >= 200 && status < 300, "PAYMENT_PROVIDER", "支付服务暂未完成请求，请查询订单或稍后重试", 502);
        JsonNode value = body.length == 0 ? json.createObjectNode() : json.readTree(body);
        require(value != null && value.isObject(), "PAYMENT_PROVIDER", "支付服务返回了无法验证的数据", 502);
        return value;
    }

    static String encode(String value) { return URLEncoder.encode(value, StandardCharsets.UTF_8); }
    private static String header(HttpHeaders headers, String name) { return headers.firstValue(name).orElse(null); }
    private static byte[] bytes(String value) { return value.getBytes(StandardCharsets.UTF_8); }
    private String env(String key) { return channels.value(key); }
    private List<String> certificates() { return List.of(env("WECHATPAY_PLATFORM_CERT_FILE").split(java.io.File.pathSeparator, -1)); }

    private static byte[] pem(String value) throws IOException {
        String encoded = Files.readString(Path.of(value)).replaceAll("-----[^\\r\\n]+-----", "").replaceAll("\\s+", "");
        return Base64.getDecoder().decode(encoded);
    }
}
