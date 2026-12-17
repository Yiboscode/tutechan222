package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.TrackingCacheMapper;
import cn.jianyun.mall.model.Order;
import cn.jianyun.mall.model.TrackingCache;
import cn.jianyun.mall.utils.Api;
import cn.jianyun.mall.vo.OrderAddressVo;
import cn.jianyun.mall.vo.OrderVo;
import cn.jianyun.mall.vo.TrackingResponses.*;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.io.IOException;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Duration;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.utils.Api.require;

@Service
@RequiredArgsConstructor
public class TrackingService {
    private static final Map<String, String> ERRORS = Map.of(
            "400", "承运商编码或单号格式不被物流服务接受，请核对承运商及单号",
            "500", "物流服务暂未查到该单号轨迹（单号较新或有误），请稍后再查",
            "503", "物流查询服务配置异常，请联系平台处理",
            "601", "物流查询服务额度已用完，请联系平台处理");
    private final OrderService orders;
    private final SessionService sessions;
    private final TrackingCacheMapper cache;
    private final DataStore db;
    private final ObjectMapper json;
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10)).build();

    private static String provider() { return System.getenv().getOrDefault("MALL_LOGISTICS_PROVIDER", "kuaidi100"); }
    private static String env(String key) { return System.getenv().getOrDefault(key, ""); }

    public String mode() {
        if ("mock".equals(provider())) return sessions.development() ? "mock" : "disabled";
        return "kuaidi100".equals(provider()) && configured() ? "kuaidi100" : "unconfigured";
    }

    public TrackingVo tracking(Map<String, Object> user, String id) {
        Order order = orders.requireOrder(id, false);
        orders.access(user, order, false);
        OrderVo view = orders.view(order);
        if ("community".equals(view.carrierCode()) || List.of("water", "gift").contains(view.kind())) {
            return new Community("community_delivery", view.logisticsEvents(), view.status(), view.riderId());
        }
        if ("mock".equals(provider())) {
            require(sessions.development(), "MOCK_DISABLED", "生产环境禁止模拟物流", 403);
            return new Mock("sandbox/mock", true, "开发环境模拟物流：仅展示本订单系统履约事件，不代表承运商揽收或签收。",
                    view.trackingNo(), view.carrierCode(), view.status(), view.logisticsEvents(), now());
        }
        require("kuaidi100".equals(provider()), "LOGISTICS_NOT_CONFIGURED", "物流渠道未配置", 503);
        return cachedTracking(view);
    }

    private Express cachedTracking(OrderVo order) {
        String value = env("MALL_TRACKING_CACHE_SECONDS").strip();
        long ttl = value.matches("[0-9]+") && value.replaceFirst("^0+(?!$)", "").length() <= 5
                ? Long.parseLong(value.replaceFirst("^0+(?!$)", "")) : 0;
        if (ttl == 0 || ttl > 86400) return query(order);
        TrackingCache existing = cache.selectById(order.id());
        if (existing != null && Objects.equals(existing.getCarrierCode(), order.carrierCode())
                && Objects.equals(existing.getTrackingNo(), order.trackingNo()) && existing.getFetchedAt() > now() - ttl) {
            try {
                return json.readValue(existing.getResponse(), Express.class).cacheHit();
            } catch (IOException invalidCache) {
                // Refresh unusable cached provider data.
            }
        }
        Express result = query(order);
        db.transaction(() -> {
            TrackingCache row = new TrackingCache();
            row.setOrderId(order.id());
            row.setCarrierCode(order.carrierCode());
            row.setTrackingNo(order.trackingNo());
            row.setResponse(db.encode(result));
            row.setFetchedAt(now());
            if (cache.selectById(row.getOrderId()) == null) cache.insert(row);
            else cache.updateById(row);
            return null;
        });
        return result;
    }

    private boolean configured() { return !env("KUAIDI100_KEY").isEmpty() && !env("KUAIDI100_CUSTOMER").isEmpty(); }

    private Express query(OrderVo order) {
        require(order.trackingNo() != null && !order.trackingNo().isEmpty()
                        && order.carrierCode() != null && !order.carrierCode().isEmpty(),
                "TRACKING_PENDING", "商家尚未录入快递单号", 409);
        require(configured(), "LOGISTICS_NOT_CONFIGURED", "实时物流查询服务尚未配置；目前仅能查看履约记录", 503);
        Map<String, String> params = new LinkedHashMap<>();
        params.put("com", order.carrierCode());
        params.put("num", order.trackingNo());
        params.put("resultv2", "4");
        if (order.address() instanceof OrderAddressVo.Full address && address.phone() != null && !address.phone().isEmpty()) {
            String phone = address.phone();
            params.put("phone", phone.substring(Math.max(0, phone.length() - 4)));
        }
        String payload = db.encode(params);
        String customer = env("KUAIDI100_CUSTOMER");
        String form = "customer=" + encode(customer) + "&sign=" + md5(payload + env("KUAIDI100_KEY") + customer)
                + "&param=" + encode(payload);
        try {
            HttpResponse<String> response = http.send(HttpRequest.newBuilder(URI.create("https://poll.kuaidi100.com/poll/query.do"))
                    .timeout(Duration.ofSeconds(10)).header("Content-Type", "application/x-www-form-urlencoded")
                    .POST(HttpRequest.BodyPublishers.ofString(form)).build(), HttpResponse.BodyHandlers.ofString());
            require(response.statusCode() >= 200 && response.statusCode() < 300,
                    "LOGISTICS_NETWORK", "物流查询暂不可用，未生成模拟轨迹", 502);
            JsonNode provider = json.readTree(response.body());
            String status = provider.path("status").asText("");
            require("200".equals(status), "LOGISTICS_PROVIDER",
                    ERRORS.getOrDefault(provider.path("returnCode").asText(status), "物流服务暂未返回轨迹，请核对承运商及单号"), 502);
            List<ExpressEvent> events = new ArrayList<>();
            for (JsonNode event : provider.path("data")) events.add(json.treeToValue(event, ExpressEvent.class));
            return new Express("kuaidi100", false, order.trackingNo(), order.carrierCode(),
                    provider.path("state").asText(null), events, now(), null);
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
            throw new Api.Error("LOGISTICS_NETWORK", "物流查询暂不可用，未生成模拟轨迹", 502);
        } catch (IOException exception) {
            throw new Api.Error("LOGISTICS_NETWORK", "物流查询暂不可用，未生成模拟轨迹", 502);
        }
    }

    private static String encode(String value) { return URLEncoder.encode(value, StandardCharsets.UTF_8); }

    private static String md5(String value) {
        try {
            return HexFormat.of().withUpperCase().formatHex(MessageDigest.getInstance("MD5").digest(value.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException exception) {
            throw new IllegalStateException(exception);
        }
    }
}
