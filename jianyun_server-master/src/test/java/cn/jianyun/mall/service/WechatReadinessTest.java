package cn.jianyun.mall.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.mock.env.MockEnvironment;

import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.util.Base64;

import static org.assertj.core.api.Assertions.assertThat;

class WechatReadinessTest {
    @TempDir Path dir;
    private final MockEnvironment env = new MockEnvironment();
    private final WechatPayGateway gateway = new WechatPayGateway(new ObjectMapper(), new PaymentChannels(env));
    private static final KeyPair merchant = pair(2048), platform = pair(2048);

    private static KeyPair pair(int bits) {
        try {
            var generator = KeyPairGenerator.getInstance("RSA");
            generator.initialize(bits);
            return generator.generateKeyPair();
        } catch (java.security.GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
    }

    private String save(String name, byte[] contents) throws Exception {
        return Files.writeString(dir.resolve(name), Base64.getEncoder().encodeToString(contents)).toString();
    }

    @BeforeEach void configure() throws Exception {
        env.setActiveProfiles("prod");
        env.withProperty("MALL_PUBLIC_BASE_URL", "https://checkout.example")
                .withProperty("MALL_ENABLE_WECHAT_PAY", "1")
                .withProperty("WECHATPAY_MCH_ID", "1000000001")
                .withProperty("WECHATPAY_APP_ID", "wxexample")
                .withProperty("WECHATPAY_MERCHANT_SERIAL", "1234ABCD")
                .withProperty("WECHATPAY_PRIVATE_KEY_FILE", save("merchant.pem", merchant.getPrivate().getEncoded()))
                .withProperty("WECHATPAY_API_V3_KEY", "x".repeat(32))
                .withProperty("WECHATPAY_PLATFORM_KEY_ID", "PUB_KEY_ID_fixture")
                .withProperty("WECHATPAY_PLATFORM_PUBLIC_KEY_FILE", save("platform.pem", platform.getPublic().getEncoded()));
    }

    @Test void validKeysWorkOnlyInAnEnabledProductionConfiguration() {
        assertThat(gateway.configured()).isTrue();
        assertThat(gateway.sign("synthetic-local-test")).isNotBlank();
        env.setProperty("liyun.preview.enabled", "true");
        assertThat(gateway.configured()).isFalse();
        env.setProperty("liyun.preview.enabled", "false");
        env.setActiveProfiles("test");
        assertThat(gateway.configured()).isFalse();
    }

    @Test void unusableMerchantKeyDoesNotAdvertiseWechat() throws Exception {
        Files.writeString(dir.resolve("merchant.pem"), "invalid");
        assertThat(gateway.configured()).isFalse();
    }

    @Test void missingOrWrongTypeOfPlatformMaterialIsRejected() throws Exception {
        Files.writeString(dir.resolve("platform.pem"), "");
        assertThat(gateway.configured()).isFalse();
        env.setProperty("WECHATPAY_PLATFORM_PUBLIC_KEY_FILE", "");
        env.setProperty("WECHATPAY_PLATFORM_KEY_ID", "");
        env.setProperty("WECHATPAY_PLATFORM_CERT_FILE", save("not-a-cert.pem", platform.getPublic().getEncoded()));
        assertThat(gateway.configured()).isFalse();
    }

    @Test void ownPublicKeyAndShortKeysCannotStandInForPlatformKey() throws Exception {
        save("platform.pem", merchant.getPublic().getEncoded());
        assertThat(gateway.configured()).isFalse();
        save("platform.pem", pair(1024).getPublic().getEncoded());
        assertThat(gateway.configured()).isFalse();
    }
}
