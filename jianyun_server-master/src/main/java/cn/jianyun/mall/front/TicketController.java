package cn.jianyun.mall.front;

import cn.jianyun.mall.request.TicketRedemptionRequest;
import cn.jianyun.mall.vo.TicketResponses.StaffRecordVo;
import cn.jianyun.mall.vo.TicketResponses.RedemptionVo;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.TicketResponses.LookupVo;
import cn.jianyun.mall.vo.TicketResponses.HolderCodeVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.service.TicketService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/mall-api")
public class TicketController {
    private final TicketService service;

    public TicketController(TicketService service) {
        this.service = service;
    }

    @GetMapping("/water/tickets/holder-code")
    ApiResponse<HolderCodeVo> issue(@RequestParam(defaultValue = "false") String refresh, HttpServletRequest request, HttpServletResponse response) {
        return service.issue(refresh, request, response);
    }

    @GetMapping("/staff/water-tickets/lookup")
    ApiResponse<LookupVo> lookup(@RequestParam(defaultValue = "") String code, HttpServletRequest request, HttpServletResponse response) {
        return service.lookup(code, request, response);
    }

    @PostMapping("/staff/water-tickets/redeem")
    ApiResponse<RedemptionVo> redeem(@RequestBody TicketRedemptionRequest body, HttpServletRequest request, HttpServletResponse response) {
        return service.redeem(body, request, response);
    }

    @GetMapping("/staff/water-tickets/records")
    ApiResponse<PageVo<StaffRecordVo>> records(@RequestParam(defaultValue = "1") int page, @RequestParam(name = "page_size", defaultValue = "20") int size,
                   HttpServletRequest request, HttpServletResponse response) {
        return service.records(page, size, request, response);
    }
}
