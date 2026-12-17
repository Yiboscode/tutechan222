package cn.jianyun.mall.front;

import cn.jianyun.mall.request.PaymentRequests.*;
import cn.jianyun.mall.service.PaymentService;
import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.OrderVo;
import cn.jianyun.mall.vo.PaymentResponses.*;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.io.IOException;

import static cn.jianyun.mall.service.PaymentService.userId;
import static cn.jianyun.mall.utils.Api.data;

@RestController
@RequestMapping("/mall-api")
@RequiredArgsConstructor
public class PaymentController {
    private final PaymentService payments;
    private final SessionService sessions;

    @GetMapping("/payments/methods")
    ApiResponse<MethodsVo> methods(@RequestParam(required = false) String orderId,
                                   HttpServletRequest request, HttpServletResponse response) {
        response.setHeader("Cache-Control", "no-store");
        return data(payments.methods(sessions.current(request, response), orderId));
    }

    @PostMapping("/orders/{orderId}/payment/alipay")
    ApiResponse<AlipayTradeVo> createAlipay(@PathVariable String orderId, @RequestBody(required = false) StartAlipay body,
                                             HttpServletRequest request, HttpServletResponse response) {
        response.setHeader("Cache-Control", "no-store");
        return data(payments.createAlipay(sessions.current(request, response), orderId, body == null ? null : body.channel()));
    }

    @PostMapping("/orders/{orderId}/payment/alipay/confirm")
    ApiResponse<OrderVo> confirmAlipay(@PathVariable String orderId, @RequestBody ConfirmAlipay body,
                                       HttpServletRequest request, HttpServletResponse response) {
        return data(payments.confirmAlipay(sessions.current(request, response), orderId, body));
    }

    @PostMapping("/orders/{orderId}/payment/alipay/refresh")
    ApiResponse<OrderVo> refreshAlipay(@PathVariable String orderId, HttpServletRequest request, HttpServletResponse response) {
        return data(payments.refreshAlipay(sessions.current(request, response), orderId));
    }

    @PostMapping(value = "/payments/alipay/notify", produces = MediaType.TEXT_PLAIN_VALUE)
    ResponseEntity<String> notifyAlipay(HttpServletRequest request) throws IOException {
        boolean accepted = payments.notifyAlipay(request.getInputStream());
        return ResponseEntity.status(accepted ? 200 : 400).body(accepted ? "success" : "failure");
    }

    @GetMapping("/payment/bank-cards")
    ApiResponse<CardsVo> cards(HttpServletRequest request, HttpServletResponse response) {
        return data(payments.cards(userId(sessions.current(request, response))));
    }

    @PostMapping("/payment/bank-cards")
    ApiResponse<BindCardVo> bind(@RequestBody BindCard body, HttpServletRequest request, HttpServletResponse response) {
        return data(payments.bind(userId(sessions.current(request, response)), body));
    }

    @PostMapping("/payment/bank-cards/{cardId}/verify")
    ApiResponse<CardVo> verify(@PathVariable String cardId, @RequestBody VerifyCode body,
                               HttpServletRequest request, HttpServletResponse response) {
        return data(payments.verify(userId(sessions.current(request, response)), cardId, body));
    }

    @DeleteMapping("/payment/bank-cards/{cardId}")
    ApiResponse<RemovedVo> remove(@PathVariable String cardId, HttpServletRequest request, HttpServletResponse response) {
        return data(payments.remove(userId(sessions.current(request, response)), cardId));
    }

    @PostMapping("/orders/{orderId}/payment/bankcard")
    ApiResponse<BankPaymentVo> createBankcard(@PathVariable String orderId, @RequestBody SelectCard body,
                                             HttpServletRequest request, HttpServletResponse response) {
        return data(payments.createBankcard(sessions.current(request, response), orderId, body));
    }

    @PostMapping("/orders/{orderId}/payment/bankcard/confirm")
    ApiResponse<OrderVo> confirmBankcard(@PathVariable String orderId, @RequestBody ConfirmBankcard body,
                                         HttpServletRequest request, HttpServletResponse response) {
        return data(payments.confirmBankcard(sessions.current(request, response), orderId, body));
    }
}
