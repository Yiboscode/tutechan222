package cn.jianyun.mall.front;

import cn.jianyun.mall.request.CommerceRequests.RefundRequest;
import cn.jianyun.mall.vo.RefundVo;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.service.RefundService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/mall-api")
public class RefundController {
    private final RefundService service;

    public RefundController(RefundService service) {
        this.service = service;
    }

    @PostMapping("/orders/{id}/refunds")
    ApiResponse<RefundVo> create(@PathVariable String id, @RequestBody RefundRequest body,
                  HttpServletRequest request, HttpServletResponse response) {
        return service.create(id, body, request, response);
    }

    @GetMapping("/refunds")
    ApiResponse<PageVo<RefundVo>> list(@RequestParam(defaultValue = "") String status, @RequestParam(defaultValue = "1") int page,
                @RequestParam(name = "page_size", defaultValue = "20") int size,
                HttpServletRequest request, HttpServletResponse response) {
        return service.list(status, page, size, request, response);
    }
}
