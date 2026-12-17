package cn.jianyun.mall.front;

import cn.jianyun.mall.request.AccountRequests.WechatLinkRequest;
import cn.jianyun.mall.request.AccountRequests.WechatLoginRequest;
import cn.jianyun.mall.request.AccountRequests.WechatRegistrationRequest;
import cn.jianyun.mall.vo.AuthResponses.WechatRegisterVo;
import cn.jianyun.mall.vo.AuthResponses.WechatLoginVo;
import cn.jianyun.mall.vo.ResponseFlags.LinkedVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.service.WechatService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/mall-api/auth/wechat")
public class WechatController {
    private final WechatService service;

    public WechatController(WechatService service) {
        this.service = service;
    }

    @PostMapping("/login")
    ApiResponse<WechatLoginVo> login(@RequestBody WechatLoginRequest body, HttpServletRequest request, HttpServletResponse response) {
        return service.login(body, request, response);
    }

    @PostMapping("/register")
    ApiResponse<WechatRegisterVo> register(@RequestBody WechatRegistrationRequest body, HttpServletRequest request, HttpServletResponse response) {
        return service.register(body, request, response);
    }

    @PostMapping("/link")
    ApiResponse<LinkedVo> link(@RequestBody WechatLinkRequest body, HttpServletRequest request, HttpServletResponse response) {
        return service.link(body, request, response);
    }
}
