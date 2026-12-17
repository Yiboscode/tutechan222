package cn.jianyun.mall.utils;

import java.net.URI;

public final class PublicOrigin {
    private PublicOrigin() {}

    public static String configured(boolean development) {
        return validate(System.getenv().getOrDefault("MALL_PUBLIC_BASE_URL", ""), development);
    }

    public static String validate(String value, boolean development) {
        String raw = value.strip().replaceFirst("/+$", "");
        try {
            URI uri = URI.create(raw);
            boolean allowed = "https".equals(uri.getScheme()) || development && "http".equals(uri.getScheme());
            if (allowed && uri.getHost() != null && uri.getUserInfo() == null && uri.getRawPath().isEmpty()
                    && uri.getRawQuery() == null && uri.getRawFragment() == null
                    && (uri.getPort() == -1 || uri.getPort() > 0 && uri.getPort() <= 65535)) {
                return raw;
            }
        } catch (IllegalArgumentException ignored) {
            // A missing or invalid origin disables features that need public URLs.
        }
        return "";
    }
}
