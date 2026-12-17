package cn.jianyun.mall.common;

import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.vo.ErrorResponse;
import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;
import org.springframework.web.servlet.HandlerMapping;

import java.io.IOException;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.TimeUnit;

@Component
public class RequestHeaders extends OncePerRequestFilter {
    private static final Logger LOGGER = LoggerFactory.getLogger(RequestHeaders.class);
    private static final Set<String> WRITE_METHODS = Set.of("POST", "PUT", "PATCH", "DELETE");
    private static final Set<String> LOGGED_READS = Set.of("/mall-api/orders", "/mall-api/admin/finance",
            "/mall-api/admin/reports", "/mall-api/integrations/status");
    private final ObjectMapper json;
    private final Set<String> origins;

    public RequestHeaders(ObjectMapper json, SessionService sessions) {
        this.json = json;
        origins = new HashSet<>();
        Arrays.stream(System.getenv().getOrDefault("MALL_ALLOWED_ORIGINS", "").split(","))
                .map(String::strip).filter(value -> !value.isEmpty()).forEach(origins::add);
        if (sessions.development()) origins.addAll(List.of("http://127.0.0.1:5173", "http://localhost:5173",
                "http://127.0.0.1:8801", "http://localhost:8801"));
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        String method = request.getMethod();
        String path = request.getRequestURI();
        boolean api = path.startsWith(request.getContextPath() + "/mall-api/");
        boolean logRequest = api && (WRITE_METHODS.contains(method)
                || ("GET".equals(method) && LOGGED_READS.contains(path.substring(request.getContextPath().length()))));
        if (!logRequest) {
            applyHeaders(request, response, chain);
            return;
        }

        long start = System.nanoTime();
        boolean completed = false;
        try {
            applyHeaders(request, response, chain);
            completed = true;
        } finally {
            // URI 模板来自 MVC，只记录路由定义，避免将用户标识或票码写入日志。
            Object pattern = request.getAttribute(HandlerMapping.BEST_MATCHING_PATTERN_ATTRIBUTE);
            String route = pattern == null ? "unmatched" : pattern.toString();
            int status = completed ? response.getStatus() : HttpServletResponse.SC_INTERNAL_SERVER_ERROR;
            long duration = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - start);
            if (status >= 500) {
                LOGGER.warn("mall_api method={} route={} status={} duration_ms={}", method, route, status, duration);
            } else {
                LOGGER.info("mall_api method={} route={} status={} duration_ms={}", method, route, status, duration);
            }
        }
    }

    private void applyHeaders(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        String origin = request.getHeader("Origin");
        if (WRITE_METHODS.contains(request.getMethod())
                && origin != null && !origin.isEmpty() && !origins.contains(origin)) {
            response.setStatus(403);
            response.setContentType("application/json");
            json.writeValue(response.getOutputStream(), new ErrorResponse("ORIGIN", "请求来源未获允许"));
            return;
        }
        response.setHeader("X-Content-Type-Options", "nosniff");
        response.setHeader("Referrer-Policy", "same-origin");
        if (request.getRequestURI().startsWith("/mall-api")) response.setHeader("Cache-Control", "no-store");
        chain.doFilter(request, response);
    }
}
