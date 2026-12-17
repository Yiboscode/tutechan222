package cn.jianyun.mall.admin;

import cn.jianyun.mall.request.ManagementRequests.PermissionsUpdateRequest;
import cn.jianyun.mall.request.ManagementRequests.SettingsUpdateRequest;
import cn.jianyun.mall.vo.SettingsVo;
import cn.jianyun.mall.vo.PermissionsVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.service.SettingsService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/mall-api/admin")
public class SettingsController {
    private final SettingsService service;

    public SettingsController(SettingsService service) {
        this.service = service;
    }

    @GetMapping("/settings")
    ApiResponse<SettingsVo> settings(HttpServletRequest request, HttpServletResponse response) {
        return service.settings(request, response);
    }

    @PatchMapping("/settings")
    ApiResponse<SettingsVo> updateSettings(@RequestBody SettingsUpdateRequest body, HttpServletRequest request, HttpServletResponse response) {
        return service.updateSettings(body, request, response);
    }

    @GetMapping("/permissions")
    ApiResponse<PermissionsVo> permissions(HttpServletRequest request, HttpServletResponse response) {
        return service.permissions(request, response);
    }

    @PatchMapping("/permissions")
    ApiResponse<PermissionsVo> updatePermissions(@RequestBody PermissionsUpdateRequest body, HttpServletRequest request, HttpServletResponse response) {
        return service.updatePermissions(body, request, response);
    }
}
