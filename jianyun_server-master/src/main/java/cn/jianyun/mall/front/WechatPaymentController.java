package cn.jianyun.mall.front;

import cn.jianyun.mall.request.WechatPaymentRequest;
import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.service.WechatPayGateway;
import cn.jianyun.mall.service.WechatPaymentService;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.OrderVo;
import cn.jianyun.mall.vo.WechatPaymentResponses.*;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import java.io.IOException;

import static cn.jianyun.mall.utils.Api.data;

@RestController
@RequestMapping("/mall-api")
@RequiredArgsConstructor
public class WechatPaymentController {
    private final WechatPaymentService payments;
    private final SessionService auth;

    @PostMapping("/orders/{id}/payment")
    ApiResponse<Prepay> create(@PathVariable String id, @RequestBody(required = false) WechatPaymentRequest body,
                               HttpServletRequest request, HttpServletResponse response) {
        response.setHeader("Cache-Control", "no-store");
        return data(payments.create(auth.current(request, response), id, body, request.getRemoteAddr()));
    }

    @PostMapping("/orders/{id}/payment/refresh")
    ApiResponse<OrderVo> refresh(@PathVariable String id, HttpServletRequest request, HttpServletResponse response) {
        return data(payments.refresh(auth.current(request, response), id));
    }

    @PostMapping("/payments/wechat/notify")
    Acknowledgement payment(HttpServletRequest request) throws IOException {
        return payments.notify(headers(request), request.getInputStream(), false);
    }

    @PostMapping("/refunds/wechat/notify")
    Acknowledgement refund(HttpServletRequest request) throws IOException {
        return payments.notify(headers(request), request.getInputStream(), true);
    }

    private static WechatPayGateway.MessageHeaders headers(HttpServletRequest request) {
        return new WechatPayGateway.MessageHeaders(request.getHeader("Wechatpay-Timestamp"), request.getHeader("Wechatpay-Nonce"),
                request.getHeader("Wechatpay-Signature"), request.getHeader("Wechatpay-Serial"));
    }
}
