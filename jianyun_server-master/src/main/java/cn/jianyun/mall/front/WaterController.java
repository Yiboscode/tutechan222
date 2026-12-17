package cn.jianyun.mall.front;

import cn.jianyun.mall.request.CommerceRequests.GiftRedemptionRequest;
import cn.jianyun.mall.request.CommerceRequests.LegacyTicketRedemptionRequest;
import cn.jianyun.mall.vo.TicketResponses.WaterVo;
import cn.jianyun.mall.vo.OrderVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.service.WaterService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/mall-api/water")
public class WaterController {
    private final WaterService service;

    public WaterController(WaterService service) {
        this.service = service;
    }

    @GetMapping
    ApiResponse<WaterVo> water(HttpServletRequest request, HttpServletResponse response) {
        return service.water(request, response);
    }

    @PostMapping("/redeem")
    ApiResponse<OrderVo> redeem(@RequestBody GiftRedemptionRequest body, HttpServletRequest request, HttpServletResponse response) {
        return service.redeem(body, request, response);
    }

    @GetMapping("/tickets/store")
    ApiResponse<Void> oldLookup(@RequestParam(defaultValue = "") String code, HttpServletRequest request, HttpServletResponse response) {
        return service.oldLookup(code, request, response);
    }

    @PostMapping("/tickets/redeem")
    ApiResponse<Void> oldRedemption(@RequestBody LegacyTicketRedemptionRequest body, HttpServletRequest request, HttpServletResponse response) {
        return service.oldRedemption(body, request, response);
    }
}
