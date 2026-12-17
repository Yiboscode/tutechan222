package cn.jianyun.mall.front;

import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.service.TrackingService;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.TrackingResponses.TrackingVo;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import static cn.jianyun.mall.utils.Api.data;

@RestController
@RequestMapping("/mall-api")
@RequiredArgsConstructor
public class TrackingController {
    private final TrackingService service;
    private final SessionService sessions;

    @GetMapping("/orders/{orderId}/tracking")
    ApiResponse<TrackingVo> tracking(@PathVariable String orderId, HttpServletRequest request, HttpServletResponse response) {
        return data(service.tracking(sessions.current(request, response), orderId));
    }
}
