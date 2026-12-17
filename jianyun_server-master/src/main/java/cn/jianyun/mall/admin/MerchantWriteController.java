package cn.jianyun.mall.admin;

import cn.jianyun.mall.request.MerchantWriteRequests.*;
import cn.jianyun.mall.service.MerchantWriteService;
import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.vo.AdminRows.MerchantVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.ProductVo;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import static cn.jianyun.mall.utils.Api.data;

@RestController
@RequestMapping("/mall-api/merchant")
@RequiredArgsConstructor
public class MerchantWriteController {
    private final SessionService auth;
    private final MerchantWriteService service;

    @PostMapping("/products")
    ApiResponse<ProductVo> create(@RequestBody SaveProduct body, HttpServletRequest request, HttpServletResponse response) {
        return data(service.save(auth.current(request, response), null, body));
    }

    @PatchMapping("/products/{id}")
    ApiResponse<ProductVo> update(@PathVariable String id, @RequestBody SaveProduct body,
                                  HttpServletRequest request, HttpServletResponse response) {
        return data(service.save(auth.current(request, response), id, body));
    }

    @PostMapping("/products/{id}/inventory")
    ApiResponse<ProductVo> inventory(@PathVariable String id, @RequestBody AdjustStock body,
                                     HttpServletRequest request, HttpServletResponse response) {
        return data(service.adjust(auth.current(request, response), id, body));
    }

    @PatchMapping("/profile")
    ApiResponse<MerchantVo> profile(@RequestBody Profile body, HttpServletRequest request, HttpServletResponse response) {
        return data(service.profile(auth.current(request, response), body));
    }
}
