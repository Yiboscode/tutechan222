package cn.jianyun.mall.admin;

import cn.jianyun.mall.request.StoreManagementRequests;
import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.service.StoreManagementService;
import cn.jianyun.mall.vo.AdminRows.StoreVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.StoreManagementResponses.*;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import static cn.jianyun.mall.utils.Api.data;

@RestController
@RequestMapping("/mall-api/store")
@RequiredArgsConstructor
public class StoreManagementController {
    private final StoreManagementService service;
    private final SessionService auth;

    @GetMapping("/profile")
    ApiResponse<StoreVo> profile(HttpServletRequest request, HttpServletResponse response) {
        return data(service.profile(auth.current(request, response)));
    }

    @PatchMapping("/profile")
    ApiResponse<StoreVo> patch(@RequestBody StoreManagementRequests.Profile body, HttpServletRequest request, HttpServletResponse response) {
        return data(service.patch(auth.current(request, response), body));
    }

    @GetMapping("/overview")
    ApiResponse<Overview> overview(HttpServletRequest request, HttpServletResponse response) {
        return data(service.overview(auth.current(request, response)));
    }

    @GetMapping("/customers")
    ApiResponse<PageVo<Customer>> customers(HttpServletRequest request, HttpServletResponse response) {
        return service.customers(auth.current(request, response));
    }

    @PostMapping("/orders/{id}/followups")
    ApiResponse<Followup> followup(@PathVariable String id, @RequestBody StoreManagementRequests.Followup body,
                                    HttpServletRequest request, HttpServletResponse response) {
        return data(service.followup(auth.current(request, response), id, body));
    }
}
