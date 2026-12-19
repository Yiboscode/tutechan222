package cn.jianyun.mall.front;

import cn.jianyun.mall.service.MerchantApplicationService;
import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.PageVo;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

import static cn.jianyun.mall.utils.Api.data;

@RestController
@RequiredArgsConstructor
@RequestMapping("/mall-api")
public class MerchantApplicationController {
    private final SessionService sessions;
    private final MerchantApplicationService applications;

    @PostMapping("/merchant-applications")
    public ApiResponse<Map<String,Object>> apply(@RequestBody Map<String,Object> input,
            HttpServletRequest request, HttpServletResponse response) {
        return data(applications.submit(sessions.current(request, response), input));
    }

    @GetMapping("/merchant-applications/mine")
    public ApiResponse<List<Map<String,Object>>> mine(HttpServletRequest request, HttpServletResponse response) {
        return data(applications.mine(sessions.current(request, response)));
    }

    @GetMapping("/merchant-applications/{id}")
    public ApiResponse<Map<String,Object>> detail(@PathVariable String id,
            HttpServletRequest request, HttpServletResponse response) {
        return data(applications.detail(sessions.current(request, response), id));
    }

    @PostMapping("/merchant-applications/{id}/resubmit")
    public ApiResponse<Map<String,Object>> resubmit(@PathVariable String id, @RequestBody Map<String,Object> input,
            HttpServletRequest request, HttpServletResponse response) {
        return data(applications.resubmit(sessions.current(request, response), id, input));
    }

    @GetMapping("/admin/merchant-applications")
    public ApiResponse<PageVo<Map<String,Object>>> queue(@RequestParam(defaultValue="") String status,
            @RequestParam(defaultValue="1") int page, @RequestParam(name="page_size",defaultValue="20") int size,
            HttpServletRequest request, HttpServletResponse response) {
        sessions.admin(request, response);
        return data(applications.queue(status, page, size));
    }

    @PostMapping("/admin/merchant-applications/{id}/decision")
    public ApiResponse<Map<String,Object>> decide(@PathVariable String id, @RequestBody Map<String,Object> input,
            HttpServletRequest request, HttpServletResponse response) {
        String admin = (String) sessions.admin(request, response).get("id");
        response.setHeader("Cache-Control","private, no-store");
        return data(applications.decide(admin, id, input));
    }
}
