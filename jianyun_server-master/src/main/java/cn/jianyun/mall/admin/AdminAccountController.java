package cn.jianyun.mall.admin;

import cn.jianyun.mall.request.AdminAccountRequests;
import cn.jianyun.mall.service.AdminAccountService;
import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.vo.AdminAccountResponses.*;
import cn.jianyun.mall.vo.AdminRows.MerchantVo;
import cn.jianyun.mall.vo.AdminRows.StoreVo;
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
public class AdminAccountController {
    private final AdminAccountService service;
    private final SessionService auth;

    @PostMapping("/merchants")
    ApiResponse<MerchantCreated> createMerchant(@RequestBody AdminAccountRequests.Create body, HttpServletRequest request, HttpServletResponse response) {
        return data(service.createMerchant(admin(request, response), body));
    }

    @PatchMapping("/merchants/{id}")
    ApiResponse<MerchantVo> patchMerchant(@PathVariable String id, @RequestBody AdminAccountRequests.Patch body,
                                           HttpServletRequest request, HttpServletResponse response) {
        return data(service.patchMerchant(admin(request, response), id, body));
    }

    @PostMapping("/stores")
    ApiResponse<StoreCreated> createStore(@RequestBody AdminAccountRequests.Create body, HttpServletRequest request, HttpServletResponse response) {
        return data(service.createStore(admin(request, response), body));
    }

    @PatchMapping("/stores/{id}")
    ApiResponse<StoreVo> patchStore(@PathVariable String id, @RequestBody AdminAccountRequests.Patch body,
                                      HttpServletRequest request, HttpServletResponse response) {
        return data(service.patchStore(admin(request, response), id, body));
    }

    @PostMapping("/stores/{id}/buyout")
    ApiResponse<Buyout> buyout(@PathVariable String id, @RequestBody AdminAccountRequests.Buyout body,
                                HttpServletRequest request, HttpServletResponse response) {
        return data(service.buyout(admin(request, response), id, body));
    }

    @PostMapping("/users")
    ApiResponse<UserCreated> createUser(@RequestBody AdminAccountRequests.Create body, HttpServletRequest request, HttpServletResponse response) {
        return data(service.createAccount(admin(request, response), body));
    }

    @PatchMapping("/users/{id}")
    ApiResponse<UserVo> patchUser(@PathVariable String id, @RequestBody AdminAccountRequests.Patch body,
                                   HttpServletRequest request, HttpServletResponse response) {
        return data(service.patchUser(admin(request, response), id, body));
    }

    @PostMapping("/users/{id}/reset-password")
    ApiResponse<Reset> reset(@PathVariable String id, @RequestBody AdminAccountRequests.Reset body,
                              HttpServletRequest request, HttpServletResponse response) {
        return data(service.reset(admin(request, response), id, body));
    }

    private String admin(HttpServletRequest request, HttpServletResponse response) {
        return (String) auth.admin(request, response).get("id");
    }
}
