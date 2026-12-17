package cn.jianyun.mall.front;

import cn.jianyun.mall.request.MarketingRequests;
import cn.jianyun.mall.service.MarketingService;
import cn.jianyun.mall.service.PromotionService;
import cn.jianyun.mall.vo.AdminRows.LicenseVo;
import cn.jianyun.mall.vo.AuthResponses.UserVo;
import cn.jianyun.mall.vo.MarketingResponses.*;
import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.utils.Api;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.PromotionResponses.*;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import static cn.jianyun.mall.utils.Api.data;

@RestController
@RequestMapping("/mall-api")
@RequiredArgsConstructor
public class PromotionController {
    private final SessionService auth;
    private final PromotionService service;
    private final MarketingService marketing;

    @GetMapping("/marketing/qrcode")
    ApiResponse<Qr> qrcode(@RequestParam(defaultValue = "customer") String type, HttpServletRequest request, HttpServletResponse response) {
        return data(service.qrcode(auth.current(request, response), type));
    }

    @GetMapping("/marketing/performance")
    ApiResponse<Performance> performance(HttpServletRequest request, HttpServletResponse response) {
        return data(service.performance(auth.current(request, response)));
    }

    @GetMapping("/marketing/customers")
    ApiResponse<PageVo<Customer>> customers(@RequestParam(defaultValue = "1") int page, @RequestParam(name = "page_size", defaultValue = "20") int size,
                                           HttpServletRequest request, HttpServletResponse response) {
        return data(service.customers(auth.current(request, response), page, size));
    }

    @GetMapping("/store/ticket-qrcode")
    ApiResponse<Void> retiredStoreCode(HttpServletRequest request, HttpServletResponse response) {
        service.requireStore(auth.current(request, response));
        throw new Api.Error("TICKET_FLOW_CHANGED", "水票改为门店扫描客户出示的核销码，门店不再展示核销码", 410);
    }

    @GetMapping("/store/ticket-redemptions")
    ApiResponse<Redemptions> redemptions(@RequestParam(defaultValue = "1") int page, @RequestParam(name = "page_size", defaultValue = "20") int size,
                                        HttpServletRequest request, HttpServletResponse response) {
        return data(service.redemptions(auth.current(request, response), page, size));
    }
    @GetMapping("/marketing/me")
    ApiResponse<Me> me(HttpServletRequest request, HttpServletResponse response) {
        return data(marketing.me(auth.current(request, response)));
    }

    @PostMapping("/marketing/join")
    ApiResponse<UserVo> join(@RequestBody MarketingRequests.Join body, HttpServletRequest request, HttpServletResponse response) {
        return data(marketing.join(auth.current(request, response), body));
    }

    @GetMapping("/marketing/team")
    ApiResponse<PageVo<Member>> team(HttpServletRequest request, HttpServletResponse response) {
        return Api.page(marketing.team(auth.current(request, response)));
    }

    @GetMapping("/marketing/report")
    ApiResponse<Report> report(@RequestParam(name = "city_id", defaultValue = "") String city,
                               HttpServletRequest request, HttpServletResponse response) {
        return data(marketing.report(auth.current(request, response), city));
    }

    @PostMapping("/marketing/licenses")
    ApiResponse<LicenseVo> license(@RequestBody MarketingRequests.License body, HttpServletRequest request, HttpServletResponse response) {
        return data(marketing.submit((String) auth.current(request, response).get("id"), body));
    }
}
