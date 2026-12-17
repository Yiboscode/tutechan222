package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.WechatTokenMapper;
import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.utils.Api;
import org.springframework.stereotype.Service;

import java.io.IOException;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Map;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.utils.Api.*;

@Service
public class WechatIdentity {
    private static final String HOST = "https://api.weixin.qq.com";
    private static final Duration TIMEOUT = Duration.ofSeconds(10);
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(TIMEOUT).followRedirects(HttpClient.Redirect.NEVER).build();
    private final WechatTokenMapper mapper;
    private final DataStore db;

    WechatIdentity(WechatTokenMapper mapper, DataStore db) {
        this.db = db;
        this.mapper = mapper;
    }

    public record Identity(String appId, Object openId) {}

    public static boolean configured() {
        return !env("WECHATPAY_APP_ID").isEmpty() && !env("WECHAT_MINIAPP_SECRET").isEmpty();
    }

    public Identity identity(String code) {
        require(configured(), "WECHAT_NOT_CONFIGURED", "小程序身份服务尚未配置", 503);
        require(SessionService.length(code) >= 1 && SessionService.length(code) <= 512, "WECHAT_CODE", "微信登录凭证无效");
        String app = env("WECHATPAY_APP_ID");
        Map<String, Object> value = send("/sns/jscode2session?appid=" + encode(app) + "&secret=" + encode(env("WECHAT_MINIAPP_SECRET"))
                + "&js_code=" + encode(code) + "&grant_type=authorization_code", null, "暂时无法完成微信身份验证");
        Object openId = value.get("openid");
        require(openId instanceof String id && !id.isEmpty() && !flag(value.get("errcode")),
                "WECHAT_CODE", "微信身份校验未通过，请重新授权");
        return new Identity(app, openId);
    }

    public String phone(Object phoneCode) {
        require(phoneCode instanceof String code && SessionService.length(code) >= 1 && SessionService.length(code) <= 512,
                "PHONE_CODE", "手机号授权凭证无效");
        Map<String, Object> value = send("/wxa/business/getuserphonenumber?access_token=" + encode(token()), map("code", phoneCode),
                "暂时无法获取微信手机号，请手动填写");
        Object info = value.get("phone_info");
        Object phone = !flag(value.get("errcode")) && info instanceof Map<?, ?> data ? data.get("purePhoneNumber") : null;
        require(phone instanceof String number && SessionService.length(number) >= 5 && SessionService.length(number) <= 20,
                "PHONE_CODE", "未能获取微信手机号，请手动填写");
        return (String) phone;
    }

    private String token() {
        String app = env("WECHATPAY_APP_ID").strip();
        String secret = env("WECHAT_MINIAPP_SECRET").strip();
        require(!app.isEmpty() && !secret.isEmpty(), "WECHAT_NOT_CONFIGURED", "小程序身份服务尚未配置", 503);
        Map<String, Object> existing = mapper.findToken(app);
        if (existing != null && number(existing.get("expires_at")) > now() + 300) return (String) existing.get("token");
        Map<String, Object> value = send("/cgi-bin/stable_token",
                map("grant_type", "client_credential", "appid", app, "secret", secret, "force_refresh", false),
                "暂时无法连接微信服务生成小程序码");
        Object token = value.get("access_token");
        Object expires = value.getOrDefault("expires_in", 7200);
        require(token instanceof String s && !s.isEmpty() && s.length() <= 4096 && !flag(value.get("errcode"))
                        && expires instanceof Integer i && i > 0 && i <= 86400,
                "WECHAT_TOKEN", "微信接口凭证获取失败，请检查小程序 AppSecret 配置", 502);
        long expiry = now() + number(expires);
        db.transaction(() -> mapper.saveToken(app, token, expiry));
        return (String) token;
    }

    private Map<String, Object> send(String path, Map<String, Object> body, String error) {
        try {
            HttpRequest.Builder builder = HttpRequest.newBuilder(URI.create(HOST + path)).timeout(TIMEOUT);
            if (body != null) builder.header("Content-Type", "application/json").POST(HttpRequest.BodyPublishers.ofString(db.encode(body)));
            HttpResponse<String> response = http.send(builder.build(), HttpResponse.BodyHandlers.ofString());
            if (response.statusCode() / 100 != 2) throw new Api.Error("WECHAT_NETWORK", error, 502);
            Object payload = db.decode(response.body());
            return payload instanceof Map<?, ?> ? db.object(response.body()) : Map.of();
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new Api.Error("WECHAT_NETWORK", error, 502);
        } catch (IOException | IllegalArgumentException e) {
            throw new Api.Error("WECHAT_NETWORK", error, 502);
        }
    }

    private static String env(String key) { return System.getenv().getOrDefault(key, ""); }
    private static String encode(String value) { return URLEncoder.encode(value, StandardCharsets.UTF_8); }
}
