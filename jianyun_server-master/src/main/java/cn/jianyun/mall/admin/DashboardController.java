package cn.jianyun.mall.admin;

import cn.jianyun.mall.request.DashboardQuery;
import cn.jianyun.mall.service.DashboardService;
import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.DashboardVo;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.core.io.ClassPathResource;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.Map;

import static cn.jianyun.mall.utils.Api.*;

@RestController
@RequestMapping("/mall-api")
public class DashboardController {
    private static final Map<String, Asset> ASSETS = Map.of(
            "app.js", new Asset("app.js", "text/javascript; charset=utf-8"),
            "charts.js", new Asset("charts.js", "text/javascript; charset=utf-8"),
            "dashboard.css", new Asset("dashboard.css", "text/css; charset=utf-8"),
            "echarts.min.js", new Asset("vendor/echarts.min.js", "text/javascript; charset=utf-8"));
    private static final String CSP = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            + "img-src 'self' data: blob:; connect-src 'self'; font-src 'self'; "
            + "frame-ancestors 'none'; base-uri 'none'; form-action 'none'";
    private final DashboardService service;
    private final SessionService auth;

    public DashboardController(DashboardService service, SessionService auth) {
        this.service = service;
        this.auth = auth;
    }

    @GetMapping("/admin/dashboard")
    ApiResponse<DashboardVo> dashboard(@RequestParam(defaultValue = "") String from, @RequestParam(defaultValue = "") String to,
                                       @RequestParam(name = "city_id", defaultValue = "") String city,
                                       HttpServletRequest request, HttpServletResponse response) {
        auth.admin(request, response);
        return data(service.dashboard(DashboardQuery.from(from, to, city)));
    }

    @GetMapping("/console/dashboard")
    ResponseEntity<ClassPathResource> page(HttpServletResponse response) {
        response.setHeader("Content-Security-Policy", CSP);
        response.setHeader("X-Frame-Options", "DENY");
        return asset(new Asset("index.html", "text/html; charset=utf-8"), response);
    }

    @GetMapping("/console/dashboard/{asset}")
    ResponseEntity<ClassPathResource> asset(@PathVariable String asset, HttpServletResponse response) {
        Asset resource = ASSETS.get(asset);
        require(resource != null, "NOT_FOUND", "文件不存在", 404);
        return asset(resource, response);
    }

    private ResponseEntity<ClassPathResource> asset(Asset asset, HttpServletResponse response) {
        ClassPathResource resource = new ClassPathResource("mall-dashboard/" + asset.path());
        require(resource.exists(), "NOT_FOUND", "文件不存在", 404);
        response.setHeader(HttpHeaders.CACHE_CONTROL, "no-cache");
        return ResponseEntity.ok().contentType(MediaType.parseMediaType(asset.mime())).body(resource);
    }

    private record Asset(String path, String mime) {}
}
