package cn.jianyun.mall.front;

import cn.jianyun.mall.request.CommerceRequests.AddressWriteRequest;
import cn.jianyun.mall.request.CommerceRequests.CartAddRequest;
import cn.jianyun.mall.request.CommerceRequests.CartQuantityRequest;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.ResponseFlags.DeletedVo;
import cn.jianyun.mall.vo.CartVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.AddressVo;
import cn.jianyun.mall.service.CustomerService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/mall-api")
public class CustomerController {
    private final CustomerService service;

    public CustomerController(CustomerService service) {
        this.service = service;
    }

    @GetMapping("/addresses")
    ApiResponse<PageVo<AddressVo>> addresses(HttpServletRequest request, HttpServletResponse response) {
        return service.addresses(request, response);
    }

    @PostMapping("/addresses")
    ApiResponse<AddressVo> addAddress(@RequestBody AddressWriteRequest body, HttpServletRequest request, HttpServletResponse response) {
        return service.addAddress(body, request, response);
    }

    @PatchMapping("/addresses/{id}")
    ApiResponse<AddressVo> patchAddress(@PathVariable String id, @RequestBody AddressWriteRequest body,
                        HttpServletRequest request, HttpServletResponse response) {
        return service.patchAddress(id, body, request, response);
    }

    @DeleteMapping("/addresses/{id}")
    ApiResponse<DeletedVo> deleteAddress(@PathVariable String id, HttpServletRequest request, HttpServletResponse response) {
        return service.deleteAddress(id, request, response);
    }

    @GetMapping("/cart")
    ApiResponse<CartVo> cart(HttpServletRequest request, HttpServletResponse response) {
        return service.cart(request, response);
    }

    @PostMapping("/cart/items")
    ApiResponse<CartVo> addCart(@RequestBody CartAddRequest body, HttpServletRequest request, HttpServletResponse response) {
        return service.addCart(body, request, response);
    }

    @PatchMapping("/cart/items/{id}")
    ApiResponse<CartVo> patchCart(@PathVariable String id, @RequestBody CartQuantityRequest body,
                     HttpServletRequest request, HttpServletResponse response) {
        return service.patchCart(id, body, request, response);
    }

    @DeleteMapping("/cart/items/{id}")
    ApiResponse<CartVo> deleteCart(@PathVariable String id, HttpServletRequest request, HttpServletResponse response) {
        return service.deleteCart(id, request, response);
    }
}
