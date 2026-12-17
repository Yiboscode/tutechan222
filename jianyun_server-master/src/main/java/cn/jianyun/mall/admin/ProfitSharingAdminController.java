package cn.jianyun.mall.admin;

import cn.jianyun.mall.request.ProfitSharingReceiverRequest;
import cn.jianyun.mall.service.ProfitSharingService;
import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.ProfitSharingResponses.*;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import static cn.jianyun.mall.utils.Api.data;

@RestController
@RequestMapping("/mall-api/admin/profitsharing")
@RequiredArgsConstructor
public class ProfitSharingAdminController {
    private final ProfitSharingService service;
    private final SessionService auth;

    @PostMapping("/receivers")
    ApiResponse<Registered> register(@RequestBody ProfitSharingReceiverRequest body, HttpServletRequest request, HttpServletResponse response) {
        return data(service.register(admin(request, response), body));
    }

    @PostMapping("/orders/{id}/process")
    ApiResponse<Sharing> process(@PathVariable String id, HttpServletRequest request, HttpServletResponse response) {
        admin(request, response);
        return data(service.process(id));
    }

    @PostMapping("/process")
    ApiResponse<Batch> processPending(HttpServletRequest request, HttpServletResponse response) {
        admin(request, response);
        return data(service.processPending());
    }

    @PostMapping("/orders/{id}/returns/{type}/{owner}")
    ApiResponse<Sharing> refund(@PathVariable String id, @PathVariable String type, @PathVariable String owner,
                                 HttpServletRequest request, HttpServletResponse response) {
        return data(service.returnShare(admin(request, response), id, type, owner));
    }

    private String admin(HttpServletRequest request, HttpServletResponse response) {
        return (String) auth.admin(request, response).get("id");
    }
}
