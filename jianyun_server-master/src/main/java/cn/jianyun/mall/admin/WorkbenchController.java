package cn.jianyun.mall.admin;

import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.service.WorkbenchService;
import cn.jianyun.mall.vo.AdminRows;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.ProductVo;
import cn.jianyun.mall.vo.WorkbenchVo;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.web.bind.annotation.*;
import java.util.List;

import static cn.jianyun.mall.utils.Api.data;

@RestController
@RequestMapping("/mall-api")
public class WorkbenchController {
    private final SessionService auth;
    private final WorkbenchService service;

    public WorkbenchController(SessionService auth, WorkbenchService service) {
        this.auth = auth;
        this.service = service;
    }

    @GetMapping("/merchant/products")
    ApiResponse<PageVo<ProductVo>> products(@RequestParam(defaultValue = "") String q, @RequestParam(defaultValue = "") String status,
                                           @RequestParam(defaultValue = "1") int page,
                                           @RequestParam(name = "page_size", defaultValue = "50") int size,
                                           HttpServletRequest request, HttpServletResponse response) {
        return service.products(auth.current(request, response), q, status, page, size);
    }

    @GetMapping("/merchant/inventory")
    ApiResponse<PageVo<WorkbenchVo.Inventory>> inventory(HttpServletRequest request, HttpServletResponse response) {
        return service.inventory(auth.current(request, response));
    }

    @GetMapping("/merchant/profile")
    ApiResponse<AdminRows.MerchantVo> profile(HttpServletRequest request, HttpServletResponse response) {
        return data(service.profile(auth.current(request, response)));
    }

    @GetMapping("/merchant/reviews")
    ApiResponse<PageVo<WorkbenchVo.Review>> reviews(HttpServletRequest request, HttpServletResponse response) {
        return service.reviews(auth.current(request, response));
    }

    @GetMapping("/merchant/overview")
    ApiResponse<WorkbenchVo.Overview> overview(HttpServletRequest request, HttpServletResponse response) {
        return data(service.overview(auth.current(request, response)));
    }

    @GetMapping({"/finance/summary", "/merchant/earnings", "/store/earnings"})
    ApiResponse<WorkbenchVo.Earnings> earnings(HttpServletRequest request, HttpServletResponse response) {
        return data(service.earnings(auth.current(request, response)));
    }

    @GetMapping("/finance/ledgers")
    ApiResponse<PageVo<WorkbenchVo.Ledger>> ledgers(HttpServletRequest request, HttpServletResponse response) {
        return service.ledgers(auth.current(request, response));
    }

    @GetMapping("/finance/withdrawals")
    ApiResponse<List<AdminRows.WithdrawalVo>> withdrawals(HttpServletRequest request, HttpServletResponse response) {
        return data(service.withdrawals(auth.current(request, response)));
    }

    @GetMapping("/admin/compensations")
    ApiResponse<PageVo<WorkbenchVo.Compensation>> compensations(HttpServletRequest request, HttpServletResponse response) {
        auth.admin(request, response);
        return service.compensations();
    }
}
