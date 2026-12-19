package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.QrcodeCacheMapper;
import cn.jianyun.mall.mapper.WechatTokenMapper;
import cn.jianyun.mall.model.QrcodeCache;
import cn.jianyun.mall.model.WechatToken;
import cn.jianyun.mall.utils.Api;
import cn.jianyun.mall.utils.PublicOrigin;
import cn.jianyun.mall.utils.QrImage;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import javax.imageio.ImageIO;
import javax.imageio.ImageReader;
import javax.imageio.stream.MemoryCacheImageInputStream;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Base64;
import java.util.Iterator;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.require;

@Service
@RequiredArgsConstructor
public class PromotionCodes {
    private static final int MAX_BYTES = 1024 * 1024;
    private static final String API = "https://api.weixin.qq.com";
    private final SessionService sessions;
    private final DataStore db;
    private final QrcodeCacheMapper cache;
    private final WechatTokenMapper tokens;
    private final ObjectMapper json;
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10)).build();

    public enum Kind {
        COMPANY("c", "pages/liyun-shop/home", "公司推广码", "公司统一推广码。客户扫码进入商城，不绑定个人，不产生个人提成。"),
        REFERRAL("r", "pages/liyun-work/index", "推荐码（发展团队）", "新用户扫码后进入注册页并自动填入您的推荐码，注册成功即成为您的直属成员。"),
        CUSTOMER("s", "pages/liyun-work/index", "客户码（计业绩）", "客户扫码登录并确认后可绑定为您的客户。已绑定的客户保留原关系，消费按规则计业绩和提成。"),
        TICKET("w", "pages/liyun-work/index", "门店核销码（已停用）", "水票改为门店或送水员扫描客户出示的核销码。"),
        HOLDER("h", "pages/liyun-work/index", "水票核销码", "请向门店或送水员出示，由对方扫码核销。核销码几分钟后失效，可随时刷新。"),
        PAPER("t", "pages/liyun-work/index", "纸质水票", "送水时由送水员或门店用小程序扫码核销，一张票只能核销一次。");

        public final String prefix;
        public final String page;
        public final String title;
        public final String note;

        Kind(String prefix, String page, String title, String note) {
            this.prefix = prefix;
            this.page = page;
            this.title = title;
            this.note = note;
        }
    }

    public record CodeImage(String mime, byte[] data, String source) {
        public String dataUrl() { return "data:" + mime + ";base64," + Base64.getEncoder().encodeToString(data); }
    }

    public static boolean valid(String value) { return value != null && value.matches("[A-Za-z0-9_-]{4,40}"); }

    public String source() {
        String mode = env("MALL_QRCODE_MODE", "auto").toLowerCase(Locale.ROOT);
        if (Set.of("auto", "wxacode").contains(mode) && !env("WECHATPAY_APP_ID", "").isEmpty()
                && !env("WECHAT_MINIAPP_SECRET", "").isEmpty()) return "wxacode";
        if (Set.of("auto", "link").contains(mode) && !origin().isEmpty()) return "link";
        return null;
    }

    public String wxEnvironment() {
        String value = env("WECHAT_WXACODE_ENV", "release").toLowerCase(Locale.ROOT);
        return Set.of("release", "trial", "develop").contains(value) ? value : "release";
    }

    private String origin() { return PublicOrigin.configured(sessions.development()); }
    public String link(Kind kind, String code) { return origin() + "/mall-api/qr/" + kind.prefix + "/" + encode(code); }

    public CodeImage image(Kind kind, String code, boolean save) {
        String source = source();
        require(source != null, "QRCODE_NOT_CONFIGURED",
                "二维码服务尚未配置：请在服务端配置小程序 AppID/AppSecret，或配置 MALL_PUBLIC_BASE_URL 并安装 qrcode 组件", 503);
        String scene = kind.prefix + "=" + code;
        String profile = "link".equals(source) ? origin() : env("WECHATPAY_APP_ID", "") + "|" + wxEnvironment();
        String key = digest(String.join("|", source, profile, kind.page, scene));
        QrcodeCache stored = cache.selectById(key);
        if (stored != null && stored.getMime() != null && Set.of("image/png", "image/jpeg").contains(stored.getMime())
                && stored.getData().length > 0 && stored.getData().length <= MAX_BYTES) {
            return new CodeImage(stored.getMime(), stored.getData(), source);
        }
        CodeImage image = "link".equals(source) ? new CodeImage("image/png", QrImage.png(link(kind, code)), source)
                : fetch(scene, kind.page);
        if (save) db.transaction(() -> {
            QrcodeCache row = new QrcodeCache();
            row.setCacheKey(key);
            row.setMime(image.mime());
            row.setData(image.data());
            row.setSource(source);
            row.setCreatedAt(now());
            if (cache.selectById(key) == null) cache.insert(row);
            else cache.updateById(row);
            return null;
        });
        return image;
    }

    private CodeImage fetch(String scene, String page) {
        String env = wxEnvironment();
        Map<String, ?> params = Map.of("scene", scene, "page", page, "check_path", "release".equals(env), "env_version", env, "width", 430);
        for (int attempt = 0; attempt < 2; attempt++) {
            HttpResponse<InputStream> response = post("/wxa/getwxacodeunlimit?access_token=" + encode(token(attempt != 0)), params);
            try (InputStream input = response.body()) {
                require("identity".equalsIgnoreCase(response.headers().firstValue("Content-Encoding").orElse("identity")),
                        "WXACODE_FAILED", "微信小程序码响应编码无效", 502);
                byte[] bytes = input.readNBytes(MAX_BYTES + 1);
                require(bytes.length <= MAX_BYTES, "WXACODE_FAILED", "微信小程序码响应超过大小限制", 502);
                String mime = response.headers().firstValue("Content-Type").orElse("").split(";", 2)[0].strip().toLowerCase(Locale.ROOT);
                if (response.statusCode() == 200 && mime.startsWith("image/")) {
                    require(validImage(mime, bytes), "WXACODE_FAILED", "微信小程序码响应图片无效", 502);
                    return new CodeImage(mime, bytes, "wxacode");
                }
                int error = 0;
                try {
                    JsonNode payload = json.readTree(bytes);
                    if (payload != null && payload.path("errcode").isIntegralNumber()) error = payload.path("errcode").intValue();
                } catch (IOException ignored) {
                    // WeChat can return a non-JSON gateway error.
                }
                if (attempt == 0 && (error == 40001 || error == 42001)) continue;
                String hint = error == 41030 ? "页面尚未发布，测试阶段请设置 WECHAT_WXACODE_ENV=trial"
                        : "错误码 " + (error == 0 ? "None" : error);
                throw new Api.Error("WXACODE_FAILED", "微信小程序码生成失败（" + hint + "）", 502);
            } catch (IOException exception) {
                throw networkError();
            }
        }
        throw new Api.Error("WXACODE_FAILED", "微信小程序码生成失败", 502);
    }

    private static boolean validImage(String mime, byte[] data) {
        if (!Set.of("image/png", "image/jpeg").contains(mime)) return false;
        try (MemoryCacheImageInputStream stream = new MemoryCacheImageInputStream(new ByteArrayInputStream(data))) {
            Iterator<ImageReader> readers = ImageIO.getImageReaders(stream);
            if (!readers.hasNext()) return false;
            ImageReader reader = readers.next();
            try {
                reader.setInput(stream);
                String expected = "image/png".equals(mime) ? "png" : "JPEG";
                int width = reader.getWidth(0);
                int height = reader.getHeight(0);
                return expected.equalsIgnoreCase(reader.getFormatName()) && width > 0 && width <= 1024
                        && height > 0 && height <= 1024 && reader.read(0) != null;
            } finally {
                reader.dispose();
            }
        } catch (IOException | RuntimeException exception) {
            return false;
        }
    }

    private String token(boolean refresh) {
        String app = env("WECHATPAY_APP_ID", "");
        String secret = env("WECHAT_MINIAPP_SECRET", "");
        require(!app.isEmpty() && !secret.isEmpty(), "WECHAT_NOT_CONFIGURED", "小程序身份服务尚未配置", 503);
        if (!refresh) {
            WechatToken row = tokens.selectById(app);
            if (row != null && row.getExpiresAt() > now() + 300) return row.getToken();
        }
        HttpResponse<InputStream> response = post("/cgi-bin/stable_token", Map.of("grant_type", "client_credential",
                "appid", app, "secret", secret, "force_refresh", refresh));
        try (InputStream input = response.body()) {
            require(response.statusCode() == 200, "WECHAT_NETWORK", "暂时无法连接微信服务生成小程序码", 502);
            JsonNode payload = json.readTree(input.readNBytes(65537));
            require(payload != null && payload.isObject(), "WECHAT_TOKEN", "微信接口凭证获取失败，请检查小程序 AppSecret 配置", 502);
            String value = payload.path("access_token").textValue();
            JsonNode expires = payload.get("expires_in");
            int ttl = expires == null ? 7200 : expires.intValue();
            require(value != null && !value.isEmpty() && value.length() <= 4096 && payload.path("errcode").asInt() == 0
                            && (expires == null || expires.isIntegralNumber() && expires.canConvertToInt()) && ttl > 0 && ttl <= 86400,
                    "WECHAT_TOKEN", "微信接口凭证获取失败，请检查小程序 AppSecret 配置", 502);
            db.transaction(() -> tokens.saveToken(app, value, now() + ttl));
            return value;
        } catch (IOException exception) {
            throw networkError();
        }
    }

    private HttpResponse<InputStream> post(String path, Map<String, ?> body) {
        try {
            return http.send(HttpRequest.newBuilder(URI.create(API + path)).timeout(Duration.ofSeconds(15))
                    .header("Content-Type", "application/json").header("Accept-Encoding", "identity")
                    .POST(HttpRequest.BodyPublishers.ofString(db.encode(body))).build(), HttpResponse.BodyHandlers.ofInputStream());
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
            throw networkError();
        } catch (IOException exception) {
            throw networkError();
        }
    }

    private static Api.Error networkError() { return new Api.Error("WECHAT_NETWORK", "暂时无法连接微信服务生成小程序码", 502); }
    private static String encode(String value) { return URLEncoder.encode(value, StandardCharsets.UTF_8); }
    private static String env(String key, String fallback) { return System.getenv().getOrDefault(key, fallback).strip(); }
}
