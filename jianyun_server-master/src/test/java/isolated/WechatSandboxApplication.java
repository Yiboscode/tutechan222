package isolated;

import cn.jianyun.mall.MallApplication;
import cn.jianyun.mall.service.PaymentChannels;
import cn.jianyun.mall.service.WechatPayGateway;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.boot.SpringApplication;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Primary;

import java.nio.file.Path;

/** Only on the Maven test classpath. Never in service.jar. No upstream network client is called. */
@Configuration(proxyBeanMethods = false)
public class WechatSandboxApplication {
    public static void main(String[] args) {
        if (args.length != 0 || !"test".equals(System.getenv("SPRING_PROFILES_ACTIVE"))
                || !"127.0.0.1".equals(System.getenv("MALL_MYSQL_HOST"))
                || !"mall_test".equals(System.getenv("MALL_MYSQL_DATABASE"))
                || !"https://wx.example".equals(System.getenv("MALL_PUBLIC_BASE_URL"))
                || !"127.0.0.1".equals(System.getenv("SERVER_ADDRESS"))
                || !Path.of("").toAbsolutePath().getFileName().toString().startsWith("liyun-isolated-")) {
            throw new IllegalStateException("This fixture requires verification/application.py");
        }
        new SpringApplication(MallApplication.class, WechatSandboxApplication.class).run();
    }

    @Bean @Primary
    WechatPayGateway localWechat(ObjectMapper json, PaymentChannels channels) {
        return new WechatPayGateway(json, channels) {
            @Override public boolean configured() { return true; }
            @Override public JsonNode request(String method, String path, Object body) {
                JsonNode value = json.valueToTree(body);
                if ("POST".equals(method) && path.equals("/v3/pay/partner/transactions/jsapi")
                        && value.path("sp_mchid").asText().equals("1000000001")
                        && value.path("sub_mchid").asText().equals("1000000002")
                        && value.path("sp_appid").asText().equals("wxLocalFixture")
                        && value.path("payer").path("sp_openid").asText().equals("local-buyer")
                        && value.path("notify_url").asText().equals("https://wx.example/mall-api/payments/wechat/notify")
                        && value.path("amount").path("total").asLong()==6800
                        && value.path("amount").path("currency").asText().equals("CNY")
                        && value.path("out_trade_no").asText().matches("P[0-9a-f]{31}")) {
                    return json.createObjectNode().put("prepay_id","fixture-"+value.path("out_trade_no").asText());
                }
                throw new IllegalArgumentException("Unexpected operation in offline WeChat fixture");
            }
        };
    }
}
