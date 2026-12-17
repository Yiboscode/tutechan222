package cn.jianyun.mall.admin;

import cn.jianyun.mall.request.ManagementRequests.CityWriteRequest;
import cn.jianyun.mall.request.ManagementRequests.CommunityWriteRequest;
import cn.jianyun.mall.request.ManagementRequests.ProductReviewRequest;
import cn.jianyun.mall.request.ManagementRequests.ProductStatusRequest;
import cn.jianyun.mall.vo.ProductVo;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.CommunityVo;
import cn.jianyun.mall.vo.CityVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.AdminRowVo;
import cn.jianyun.mall.service.AdminCatalogService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/mall-api/admin")
public class AdminCatalogController {
    private final AdminCatalogService service;

    public AdminCatalogController(AdminCatalogService service) {
        this.service = service;
    }

    @GetMapping("/{module}")
    ApiResponse<PageVo<AdminRowVo>> list(@PathVariable String module, @RequestParam(defaultValue = "") String q,
                @RequestParam(defaultValue = "") String status, @RequestParam(name = "city_id", defaultValue = "") String city,
                @RequestParam(defaultValue = "") String tier, @RequestParam(defaultValue = "1") int page,
                @RequestParam(name = "page_size", defaultValue = "50") int size,
                HttpServletRequest request, HttpServletResponse response) {
        return service.list(module, q, status, city, tier, page, size, request, response);
    }

    @PostMapping("/cities")
    ApiResponse<CityVo> createCity(@RequestBody CityWriteRequest body, HttpServletRequest request, HttpServletResponse response) {
        return service.createCity(body, request, response);
    }

    @PatchMapping("/cities/{id}")
    ApiResponse<CityVo> patchCity(@PathVariable String id, @RequestBody CityWriteRequest body,
                     HttpServletRequest request, HttpServletResponse response) {
        return service.patchCity(id, body, request, response);
    }

    @PostMapping("/communities")
    ApiResponse<CommunityVo> createCommunity(@RequestBody CommunityWriteRequest body, HttpServletRequest request, HttpServletResponse response) {
        return service.createCommunity(body, request, response);
    }

    @PatchMapping("/communities/{id}")
    ApiResponse<CommunityVo> patchCommunity(@PathVariable String id, @RequestBody CommunityWriteRequest body,
                          HttpServletRequest request, HttpServletResponse response) {
        return service.patchCommunity(id, body, request, response);
    }

    @PostMapping("/products/{id}/review")
    ApiResponse<ProductVo> review(@PathVariable String id, @RequestBody ProductReviewRequest body,
                  HttpServletRequest request, HttpServletResponse response) {
        return service.review(id, body, request, response);
    }

    @PostMapping("/products/{id}/status")
    ApiResponse<ProductVo> status(@PathVariable String id, @RequestBody ProductStatusRequest body,
                  HttpServletRequest request, HttpServletResponse response) {
        return service.status(id, body, request, response);
    }
}
