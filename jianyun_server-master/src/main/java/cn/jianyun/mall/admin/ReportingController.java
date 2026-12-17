package cn.jianyun.mall.admin;

import cn.jianyun.mall.vo.ReportResponses.ReportVo;
import cn.jianyun.mall.vo.ReportResponses.OverviewVo;
import cn.jianyun.mall.vo.ReportResponses.FinanceVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.service.ReportingService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/mall-api/admin")
public class ReportingController {
    private final ReportingService service;

    public ReportingController(ReportingService service) {
        this.service = service;
    }

    @GetMapping("/reports")
    ApiResponse<ReportVo> reports(@RequestParam(defaultValue = "") String from, @RequestParam(defaultValue = "") String to,
                   @RequestParam(name = "city_id", defaultValue = "") String city,
                   HttpServletRequest request, HttpServletResponse response) {
        return service.reports(from, to, city, request, response);
    }

    @GetMapping("/overview")
    ApiResponse<OverviewVo> overview(HttpServletRequest request, HttpServletResponse response) {
        return service.overview(request, response);
    }

    @GetMapping("/finance")
    ApiResponse<FinanceVo> finance(HttpServletRequest request, HttpServletResponse response) {
        return service.finance(request, response);
    }
    @GetMapping("/export/{module}.csv")
    org.springframework.http.ResponseEntity<String> export(@org.springframework.web.bind.annotation.PathVariable String module,
            @RequestParam(defaultValue = "") String from, @RequestParam(defaultValue = "") String to,
            @RequestParam(name = "city_id", defaultValue = "") String city,
            @RequestParam(defaultValue = "") String q, @RequestParam(defaultValue = "") String status,
            HttpServletRequest request, HttpServletResponse response) {
        String csv = service.export(module, from, to, city, q, status, request, response);
        return org.springframework.http.ResponseEntity.ok()
                .contentType(org.springframework.http.MediaType.parseMediaType("text/csv;charset=UTF-8"))
                .header("Content-Disposition", "attachment; filename=\"" + module + ".csv\"")
                .header("Cache-Control", "no-store").body(csv);
    }
}
