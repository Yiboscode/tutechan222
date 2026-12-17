package cn.jianyun.mall.front;

import cn.jianyun.mall.request.CommerceRequests.GoodsCheckoutRequest;
import cn.jianyun.mall.request.CommerceRequests.ReviewRequest;
import cn.jianyun.mall.request.CommerceRequests.TicketOrderRequest;
import cn.jianyun.mall.request.CommerceRequests.WaterOrderRequest;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.OrderVo;
import cn.jianyun.mall.vo.OrderVo.CheckoutVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.service.OrderEndpointService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.web.bind.annotation.*;
import java.util.Map;

@RestController
@RequestMapping("/mall-api")
public class OrderController {
    private final OrderEndpointService service;

    public OrderController(OrderEndpointService service) {
        this.service = service;
    }

    @GetMapping("/orders")
    ApiResponse<PageVo<OrderVo>> list(@RequestParam(defaultValue = "") String status, @RequestParam(defaultValue = "") String kind,
                @RequestParam(defaultValue = "1") int page, @RequestParam(name = "page_size", defaultValue = "20") int size,
                HttpServletRequest request, HttpServletResponse response) {
        return service.list(status, kind, page, size, request, response);
    }

    @GetMapping("/orders/{id}")
    ApiResponse<OrderVo> detail(@PathVariable String id, HttpServletRequest request, HttpServletResponse response) {
        return service.detail(id, request, response);
    }

    @PostMapping("/orders/settlement")
    ApiResponse<Map<String,Object>> settlement(@RequestParam String kind, @RequestBody Map<String,Object> body,
                                               HttpServletRequest request, HttpServletResponse response) {
        return service.settlement(kind, body, request, response);
    }

    @PostMapping("/orders")
    ApiResponse<CheckoutVo> create(@RequestBody GoodsCheckoutRequest body, HttpServletRequest request, HttpServletResponse response) {
        return service.create(body, request, response);
    }

    @PostMapping({"/water/orders", "/store/water-orders"})
    ApiResponse<CheckoutVo> water(@RequestBody WaterOrderRequest body, HttpServletRequest request, HttpServletResponse response) {
        return service.water(body, request, response);
    }

    @PostMapping("/water/tickets")
    ApiResponse<CheckoutVo> tickets(@RequestBody TicketOrderRequest body, HttpServletRequest request, HttpServletResponse response) {
        return service.tickets(body, request, response);
    }

    @PostMapping("/orders/{id}/cancel")
    ApiResponse<OrderVo> cancel(@PathVariable String id, HttpServletRequest request, HttpServletResponse response) {
        return service.cancel(id, request, response);
    }

    @PostMapping("/orders/{id}/sandbox-pay")
    ApiResponse<OrderVo> sandbox(@PathVariable String id, HttpServletRequest request, HttpServletResponse response) {
        return service.sandbox(id, request, response);
    }

    @PostMapping("/orders/{id}/receive")
    ApiResponse<OrderVo> receive(@PathVariable String id, HttpServletRequest request, HttpServletResponse response) {
        return service.receive(id, request, response);
    }

    @PostMapping("/orders/{id}/review")
    ApiResponse<OrderVo> review(@PathVariable String id, @RequestBody ReviewRequest body,
                  HttpServletRequest request, HttpServletResponse response) {
        return service.review(id, body, request, response);
    }
}
