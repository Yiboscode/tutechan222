package cn.jianyun.mall.admin;

import cn.jianyun.mall.request.MarketingRequests;
import cn.jianyun.mall.service.MarketingService;
import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.vo.AdminRows.LicenseVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.AuthResponses.UserVo;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import static cn.jianyun.mall.utils.Api.data;

@RestController
@RequestMapping("/mall-api/admin")
@RequiredArgsConstructor
public class MarketingAdminController {
    private final MarketingService service;
    private final SessionService auth;

    @PostMapping("/licenses/{id}/review")
    ApiResponse<LicenseVo> review(@PathVariable String id, @RequestBody MarketingRequests.Review body,
                                  HttpServletRequest request, HttpServletResponse response) {
        return data(service.review((String) auth.admin(request, response).get("id"), id, body));
    }

    @PostMapping("/users/{id}/promotion")
    ApiResponse<UserVo> promote(@PathVariable String id, @RequestBody MarketingRequests.Promote body,
                                 HttpServletRequest request, HttpServletResponse response) {
        return data(service.promote((String) auth.admin(request, response).get("id"), id));
    }
}
