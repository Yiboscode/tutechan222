package cn.jianyun.mall.front;

import cn.jianyun.mall.request.AccountRequests.LoginRequest;
import cn.jianyun.mall.request.AccountRequests.PasswordChangeRequest;
import cn.jianyun.mall.request.AccountRequests.RegistrationRequest;
import cn.jianyun.mall.vo.AuthResponses.SessionVo;
import cn.jianyun.mall.vo.AuthResponses.RegisterVo;
import cn.jianyun.mall.vo.ResponseFlags.PasswordVo;
import cn.jianyun.mall.vo.ResponseFlags.LogoutVo;
import cn.jianyun.mall.vo.AuthResponses.LoginVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.service.AuthService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/mall-api/auth")
public class AuthController {
    private final AuthService service;

    public AuthController(AuthService service) {
        this.service = service;
    }

    @PostMapping("/register")
    ApiResponse<RegisterVo> register(@RequestBody RegistrationRequest body, HttpServletRequest request) {
        return service.register(body, request);
    }

    @PostMapping("/login")
    ApiResponse<LoginVo> login(@RequestBody LoginRequest body, HttpServletRequest request, HttpServletResponse response) {
        return service.login(body, request, response);
    }

    @GetMapping("/me")
    ApiResponse<SessionVo> me(HttpServletRequest request, HttpServletResponse response) {
        return service.me(request, response);
    }

    @PostMapping("/logout")
    ApiResponse<LogoutVo> logout(HttpServletRequest request, HttpServletResponse response) {
        return service.logout(request, response);
    }

    @PostMapping("/password")
    ApiResponse<PasswordVo> password(@RequestBody PasswordChangeRequest body, HttpServletRequest request, HttpServletResponse response) {
        return service.password(body, request, response);
    }
}
