package cn.jianyun.mall.admin;

import cn.jianyun.mall.request.FinanceWriteRequests.*;
import cn.jianyun.mall.service.FinanceWriteService;
import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.vo.AdminRows.WithdrawalVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.FinanceWriteResponses.*;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import static cn.jianyun.mall.utils.Api.data;

@RestController
@RequestMapping("/mall-api")
@RequiredArgsConstructor
public class FinanceWriteController {
    private final FinanceWriteService service;
    private final SessionService auth;

    @PostMapping("/finance/withdrawals")
    ApiResponse<WithdrawalVo> withdraw(@RequestBody Withdraw body, HttpServletRequest request, HttpServletResponse response) {
        return data(service.submit(auth.current(request, response), body));
    }

    @PostMapping("/admin/withdrawals/{id}/decision")
    ApiResponse<WithdrawalVo> decide(@PathVariable String id, @RequestBody Decision body,
                                     HttpServletRequest request, HttpServletResponse response) {
        return data(service.decide(admin(request, response), id, body));
    }

    @PostMapping("/admin/withdrawals/{id}/manual-payment")
    ApiResponse<WithdrawalPaymentVo> withdrawal(@PathVariable String id, @RequestBody Manual body,
                                                HttpServletRequest request, HttpServletResponse response) {
        return data(service.withdrawalPayment(admin(request, response), id, body));
    }

    @PostMapping("/admin/compensations/{id}/manual-payment")
    ApiResponse<CompensationPaymentVo> compensation(@PathVariable String id, @RequestBody Manual body,
                                                    HttpServletRequest request, HttpServletResponse response) {
        return data(service.compensationPayment(admin(request, response), id, body));
    }

    private String admin(HttpServletRequest request, HttpServletResponse response) {
        return (String) auth.admin(request, response).get("id");
    }
}
