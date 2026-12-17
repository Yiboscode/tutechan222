package cn.jianyun.mall.front;

import cn.jianyun.mall.request.PaperTicketRequests.Redeem;
import cn.jianyun.mall.service.PaperTicketService;
import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.PaperTicketResponses.Lookup;
import cn.jianyun.mall.vo.PaperTicketResponses.Redemption;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import static cn.jianyun.mall.utils.Api.data;

@RestController
@RequestMapping("/mall-api")
@RequiredArgsConstructor
public class PaperTicketController {
    private final PaperTicketService service;
    private final SessionService auth;

    @GetMapping("/paper-tickets/lookup")
    ApiResponse<Lookup> lookup(@RequestParam(defaultValue = "") String code, HttpServletRequest request, HttpServletResponse response) {
        return data(service.lookup(auth.current(request, response), code));
    }

    @PostMapping("/paper-tickets/redeem")
    ApiResponse<Redemption> redeem(@RequestBody Redeem body, HttpServletRequest request, HttpServletResponse response) {
        return data(service.redeem(auth.current(request, response), body));
    }
}
