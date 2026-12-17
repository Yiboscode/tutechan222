package cn.jianyun.mall.admin;

import cn.jianyun.mall.request.RefundDecisionRequest;
import cn.jianyun.mall.service.RefundDecisionService;
import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.service.RefundOutboxService;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.RefundDecisionVo;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import static cn.jianyun.mall.utils.Api.data;

@RestController
@RequestMapping("/mall-api")
@RequiredArgsConstructor
public class RefundDecisionController {
    private final SessionService auth;
    private final RefundDecisionService refunds;
    private final RefundOutboxService outbox;

    @PostMapping("/refunds/{id}/decision")
    ApiResponse<RefundDecisionVo> decide(@PathVariable String id, @RequestBody RefundDecisionRequest body,
                                         HttpServletRequest request, HttpServletResponse response) {
        RefundDecisionVo result = refunds.decide((String) auth.admin(request, response).get("id"), id, body);
        String provider = result.order().paymentProvider();
        if ("approved".equals(result.refund().status()) && ("wechat".equals(provider) || "alipay".equals(provider))) {
            try {
                outbox.process(5);
            } catch (RuntimeException ignored) {
                // Keep the already committed refund and process it on the next retry.
            }
            return data(refunds.find(id));
        }
        return data(result);
    }
}
