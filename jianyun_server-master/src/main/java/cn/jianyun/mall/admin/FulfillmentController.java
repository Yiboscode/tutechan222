package cn.jianyun.mall.admin;

import cn.jianyun.mall.request.CommerceRequests.ShipmentRequest;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.OrderVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.service.FulfillmentService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/mall-api")
public class FulfillmentController {
    private final FulfillmentService service;

    public FulfillmentController(FulfillmentService service) {
        this.service = service;
    }

    @GetMapping("/merchant/orders")
    ApiResponse<PageVo<OrderVo>> merchantOrders(@RequestParam(defaultValue = "") String status, @RequestParam(defaultValue = "1") int page,
                          @RequestParam(name = "fulfillment_only", defaultValue = "false") boolean fulfillmentOnly,
                          @RequestParam(name = "page_size", defaultValue = "50") int size,
                          HttpServletRequest request, HttpServletResponse response) {
        return service.merchantOrders(status, page, size, fulfillmentOnly, request, response);
    }

    @PostMapping("/merchant/orders/{id}/ship")
    ApiResponse<OrderVo> ship(@PathVariable String id, @RequestBody ShipmentRequest body,
                HttpServletRequest request, HttpServletResponse response) {
        return service.ship(id, body, request, response);
    }

    @GetMapping("/store/orders")
    ApiResponse<PageVo<OrderVo>> storeOrders(@RequestParam(defaultValue = "") String status, @RequestParam(defaultValue = "1") int page,
                       @RequestParam(name = "fulfillment_only", defaultValue = "false") boolean fulfillmentOnly,
                       @RequestParam(name = "page_size", defaultValue = "50") int size,
                       HttpServletRequest request, HttpServletResponse response) {
        return service.storeOrders(status, page, size, fulfillmentOnly, request, response);
    }

    @PostMapping("/store/orders/{id}/dispatch")
    ApiResponse<OrderVo> dispatch(@PathVariable String id, HttpServletRequest request, HttpServletResponse response) {
        return service.dispatch(id, request, response);
    }
}
