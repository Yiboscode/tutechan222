package cn.jianyun.mall.service;

import cn.jianyun.mall.utils.PublicOrigin;
import lombok.RequiredArgsConstructor;
import org.springframework.core.env.Environment;
import org.springframework.core.env.Profiles;
import org.springframework.stereotype.Component;

import java.util.*;
import java.util.stream.Collectors;

/** Merchant IDs come from server-side orders, never from the checkout request. No default payee. */
@Component
@RequiredArgsConstructor
public class PaymentChannels {
    private final Environment environment;

    String value(String name) { return environment.getProperty(name, "").strip(); }
    private boolean preview() { return environment.getProperty("liyun.preview.enabled", Boolean.class, false); }
    boolean sandbox() {
        return !preview() && environment.acceptsProfiles(Profiles.of("test & !prod"))
                && environment.getProperty("mall.sandbox-enabled", Boolean.class, false);
    }
    boolean live() {
        return !preview() && environment.acceptsProfiles(Profiles.of("prod & !test"))
                && !environment.getProperty("mall.sandbox-enabled", Boolean.class, false)
                && !"1".equals(value("MALL_SIMULATED_PAYMENTS"))
                && !"mock".equals(value("MALL_PROFITSHARING_PROVIDER"));
    }

    String origin() { return PublicOrigin.validate(value("MALL_PUBLIC_BASE_URL"), false); }

    private List<String> csv(String name) {
        return Arrays.stream(value(name).split(",", -1)).map(String::strip)
                .filter(s -> !s.isEmpty()).distinct().toList();
    }

    List<String> products(String key, String... supported) {
        var requested = csv(key);
        return Arrays.stream(supported).filter(requested::contains).toList();
    }

    private List<String> company() { return csv("MALL_DIRECT_MERCHANT_IDS"); }

    private Map<String,String> mappings(String name, String pattern) {
        Map<String,String> entries = new LinkedHashMap<>();
        Set<String> recipients = new HashSet<>();
        for (String item : csv(name)) {
            String[] pair = item.split(":", -1);
            if (pair.length != 2 || !pair[0].matches("[a-zA-Z0-9_-]{1,96}") || !pair[1].matches(pattern)
                    || entries.putIfAbsent(pair[0], pair[1]) != null || !recipients.add(pair[1])) return Map.of();
        }
        return entries;
    }

    // Each independent direct-signing merchant has its own authorized app and payee.
    Map<String,String> alipayRoutes() {
        var aliases = mappings("ALIPAY_MERCHANT_ROUTES", "[A-Z][A-Z0-9_]{0,31}");
        if ((!value("ALIPAY_MERCHANT_ROUTES").isEmpty() && aliases.isEmpty())
                || !Collections.disjoint(aliases.keySet(), company())) return Map.of();
        Map<String,String> result = new LinkedHashMap<>();
        company().forEach(id -> result.put(id, "ALIPAY_"));
        aliases.forEach((id, alias) -> result.put(id, "ALIPAY_" + alias + "_"));
        Set<String> apps = new HashSet<>(), sellers = new HashSet<>();
        for (String prefix : new LinkedHashSet<>(result.values())) {
            String app = value(prefix + "APP_ID"), seller = value(prefix + "SELLER_ID");
            if ((!app.isBlank() && !apps.add(app)) || (!seller.isBlank() && !sellers.add(seller))) return Map.of();
        }
        return result;
    }

    boolean partner() { return "partner".equals(value("WECHATPAY_MODE")); }
    Map<String,String> wechatRoutes() {
        if (partner()) return mappings("WECHATPAY_SUB_MERCHANTS", "[0-9]{6,32}");
        if (!"direct".equals(value("WECHATPAY_MODE")) || !value("WECHATPAY_SUB_MERCHANTS").isEmpty()) return Map.of();
        return company().stream().collect(Collectors.toMap(id -> id, id -> ""));
    }
    List<String> wechatProducts() {
        // 暂停微信 H5 新支付。既有订单仍可接收通知、查单及退款。
        return products("WECHATPAY_CHANNELS", "jsapi", /* "h5", */ "native", "app").stream()
                .filter(s -> !"app".equals(s) || androidWechatReady())
                .filter(s -> !"jsapi".equals(s) || !value("WECHAT_MINIAPP_SECRET").isBlank()).toList();
    }

    // The Android app has its own registration. Existing profit-sharing policies are
    // bound to the original app identifier and cannot be reused for a mobile app.
    private boolean androidWechatReady() {
        String mobile = value("WECHATPAY_ANDROID_APP_ID");
        return "direct".equals(value("WECHATPAY_MODE"))
                && value("WECHATPAY_SUB_MERCHANTS").isEmpty()
                && "disabled".equals(OrderService.profitsharingMode())
                && Set.of("", "disabled").contains(value("MALL_PROFITSHARING_PROVIDER"))
                && mobile.matches("wx[A-Za-z0-9]{16}")
                && !mobile.equals(value("WECHATPAY_APP_ID"))
                && !mobile.equals(value("WECHAT_MINIAPP_APP_ID"));
    }
}
