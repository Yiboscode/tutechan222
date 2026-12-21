package cn.jianyun.mall.service;

import org.junit.jupiter.api.Test;
import org.springframework.mock.env.MockEnvironment;

import static org.assertj.core.api.Assertions.assertThat;

class AndroidChannelsTest {
    private static final String MINI = "wx0000000000000001";
    private static final String MOBILE = "wx0000000000000002";
    private final MockEnvironment env = new MockEnvironment()
            .withProperty("WECHATPAY_MODE", "direct")
            .withProperty("WECHATPAY_APP_ID", MINI)
            .withProperty("WECHATPAY_CHANNELS", "native,app");
    private final PaymentChannels channels = new PaymentChannels(env);

    @Test void mobileRequiresSeparateRegistrationAndExplicitProduct() {
        for (String id : new String[]{"", MINI, "wx123"}) {
            env.setProperty("WECHATPAY_ANDROID_APP_ID", id);
            assertThat(channels.wechatProducts()).containsExactly("native");
        }
        env.setProperty("WECHATPAY_ANDROID_APP_ID", MOBILE);
        assertThat(channels.wechatProducts()).containsExactly("native", "app");
        env.setProperty("WECHATPAY_CHANNELS", "native");
        assertThat(channels.wechatProducts()).containsExactly("native");
    }

    @Test void partnerOrSharingConfigurationNeverEnablesDirectAppCheckout() {
        env.setProperty("WECHATPAY_ANDROID_APP_ID", MOBILE);
        env.setProperty("WECHATPAY_MODE", "partner");
        assertThat(channels.wechatProducts()).containsExactly("native");
        env.setProperty("WECHATPAY_MODE", "direct");
        env.setProperty("MALL_PROFITSHARING_PROVIDER", "wechat");
        assertThat(channels.wechatProducts()).containsExactly("native");
    }
}
