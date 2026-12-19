package cn.jianyun.mall.service;

import cn.jianyun.mall.utils.Api;
import cn.jianyun.mall.vo.OrderAddressVo;
import cn.jianyun.mall.vo.OrderVo;
import cn.jianyun.mall.vo.TrackingResponses.Express;
import cn.jianyun.mall.vo.TrackingResponses.ExpressEvent;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.core.env.Environment;
import org.springframework.stereotype.Component;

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
import java.util.Locale;
import java.util.Map;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.utils.Api.require;

/** This adapter is the only code that sends waybills to the provider. No automatic retries on paid calls. */
@Component
public class Kuaidi100Client {
    private static final URI ENDPOINT = URI.create("https://poll.kuaidi100.com/poll/query.do");
    private static final Map<String, String> ERRORS = Map.of(
            "400", "请核对承运商和运单号",
            "500", "暂未查到物流轨迹，请稍后再查",
            "503", "物流服务配置异常，请联系平台处理",
            "601", "物流查询额度已用完，请联系平台处理");
    private final Environment env;
    private final ObjectMapper json;
    private final HttpClient http;

    @Autowired
    public Kuaidi100Client(Environment env, ObjectMapper json) {
        this(env, json, HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).build());
    }

    Kuaidi100Client(Environment env, ObjectMapper json, HttpClient http) {
        this.env = env;
        this.json = json;
        this.http = http;
    }

    boolean configured() {
        return !env.getProperty("KUAIDI100_KEY", "").isBlank()
                && !env.getProperty("KUAIDI100_CUSTOMER", "").isBlank();
    }

    Express query(OrderVo order) {
        require(configured(), "LOGISTICS_NOT_CONFIGURED", "实时物流未配置，目前仅能查看履约记录", 503);
        Map<String, String> params = new LinkedHashMap<>();
        params.put("com", order.carrierCode().toLowerCase(Locale.ROOT));
        params.put("num", order.trackingNo());
        params.put("resultv2", "4");
        if (order.address() instanceof OrderAddressVo.Full address && address.phone() != null
                && address.phone().matches("[0-9]{4,20}")) {
            params.put("phone", address.phone().substring(address.phone().length() - 4));
        }
        try {
            String payload = json.writeValueAsString(params);
            String customer = env.getRequiredProperty("KUAIDI100_CUSTOMER").strip();
            String form = "customer=" + encode(customer)
                    + "&sign=" + md5(payload + env.getRequiredProperty("KUAIDI100_KEY").strip() + customer)
                    + "&param=" + encode(payload);
            HttpRequest request = HttpRequest.newBuilder(ENDPOINT).timeout(Duration.ofSeconds(5))
                    .header("Content-Type", "application/x-www-form-urlencoded")
                    .POST(HttpRequest.BodyPublishers.ofString(form)).build();
            HttpResponse<String> response = http.send(request, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
            require(response.statusCode() == 200, "LOGISTICS_NETWORK", "物流服务暂不可用，请稍后再查", 502);
            JsonNode body = json.readTree(response.body());
            String status = body.path("status").asText("");
            require("200".equals(status), "LOGISTICS_PROVIDER",
                    ERRORS.getOrDefault(body.path("returnCode").asText(status), "暂未返回物流轨迹，请核对承运商和运单号"), 502);
            require(order.trackingNo().equalsIgnoreCase(body.path("nu").asText(""))
                            && order.carrierCode().equalsIgnoreCase(body.path("com").asText("")),
                    "LOGISTICS_MISMATCH", "返回的运单与本订单不符，请联系商家", 502);
            require(body.path("data").isArray() && !body.path("data").isEmpty(),
                    "TRACKING_PENDING", "承运商尚未返回物流轨迹", 409);
            List<ExpressEvent> events = new ArrayList<>();
            for (JsonNode event : body.path("data")) {
                require(event.isObject() && !event.path("context").asText("").isBlank(),
                        "LOGISTICS_PROVIDER", "物流轨迹格式异常，请稍后再查", 502);
                events.add(json.treeToValue(event, ExpressEvent.class));
            }
            return new Express("kuaidi100", false, order.trackingNo(), order.carrierCode(),
                    body.path("state").asText(null), List.copyOf(events), now(), null);
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
            throw new Api.Error("LOGISTICS_NETWORK", "物流查询已中断，请稍后再查", 502);
        } catch (IOException exception) {
            throw new Api.Error("LOGISTICS_NETWORK", "物流服务暂不可用，请稍后再查", 502);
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
