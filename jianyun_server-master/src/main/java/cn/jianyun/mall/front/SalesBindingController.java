package cn.jianyun.mall.front;

import cn.jianyun.mall.request.AccountRequests.SalesBindingRequest;
import cn.jianyun.mall.vo.AuthResponses.SalesBindingVo;
import cn.jianyun.mall.vo.AuthResponses.CurrentSalesBindingVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.service.SalesBindingService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/mall-api/marketing")
public class SalesBindingController {
    private final SalesBindingService service;

    public SalesBindingController(SalesBindingService service) {
        this.service = service;
    }

    @PostMapping("/bind")
    ApiResponse<SalesBindingVo> bind(@RequestBody SalesBindingRequest body, HttpServletRequest request, HttpServletResponse response) {
        return service.bind(body, request, response);
    }

    @GetMapping("/sales-binding")
    ApiResponse<CurrentSalesBindingVo> binding(HttpServletRequest request, HttpServletResponse response) {
        return service.binding(request, response);
    }
}
