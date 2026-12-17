package cn.jianyun.mall.front;

import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.OrderVo;
import cn.jianyun.mall.vo.OrderVo.DeliveryStatsVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.service.DeliveryService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/mall-api/delivery")
public class DeliveryController {
    private final DeliveryService service;

    public DeliveryController(DeliveryService service) {
        this.service = service;
    }

    @GetMapping("/tasks")
    ApiResponse<PageVo<OrderVo>> tasks(@RequestParam(defaultValue = "") String status, HttpServletRequest request, HttpServletResponse response) {
        return service.tasks(status, request, response);
    }

    @PostMapping("/tasks/{id}/accept")
    ApiResponse<OrderVo> accept(@PathVariable String id, HttpServletRequest request, HttpServletResponse response) {
        return service.accept(id, request, response);
    }

    @PostMapping("/tasks/{id}/complete")
    ApiResponse<OrderVo> complete(@PathVariable String id, HttpServletRequest request, HttpServletResponse response) {
        return service.complete(id, request, response);
    }

    @GetMapping("/stats")
    ApiResponse<DeliveryStatsVo> stats(HttpServletRequest request, HttpServletResponse response) {
        return service.stats(request, response);
    }

    @GetMapping("/records")
    ApiResponse<PageVo<OrderVo>> records(HttpServletRequest request, HttpServletResponse response) {
        return service.records(request, response);
    }
}
