package cn.jianyun.mall.front;

import cn.jianyun.mall.service.ProfitSharingService;
import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.ProfitSharingResponses.Sharing;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import static cn.jianyun.mall.utils.Api.data;

@RestController
@RequestMapping("/mall-api")
@RequiredArgsConstructor
public class ProfitSharingController {
    private final ProfitSharingService service;
    private final SessionService auth;

    @GetMapping("/orders/{id}/profitsharing")
    ApiResponse<Sharing> sharing(@PathVariable String id, HttpServletRequest request, HttpServletResponse response) {
        return data(service.view(auth.current(request, response), id));
    }
}
