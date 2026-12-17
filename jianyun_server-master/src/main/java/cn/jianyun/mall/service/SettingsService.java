package cn.jianyun.mall.service;

import java.util.List;
import cn.jianyun.mall.request.ManagementRequests.PermissionsUpdateRequest;
import cn.jianyun.mall.request.ManagementRequests.SettingsUpdateRequest;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.SettingsVo;
import cn.jianyun.mall.vo.PermissionsVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.dao.DataStore;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Service;

import java.util.Map;
import java.util.Set;

import static cn.jianyun.mall.utils.Api.*;

@Service
public class SettingsService {
    private static final Set<String> PERMISSIONS = Set.of("marketing.self", "marketing.team", "marketing.report", "marketing.city");
    private final DataStore db;
    private final ResponseMapper responseMapper;
    private final SessionService auth;

    public SettingsService(DataStore db, SessionService auth, ResponseMapper responseMapper) {
        this.db = db;
        this.responseMapper = responseMapper;
        this.auth = auth;
    }

    public ApiResponse<SettingsVo> settings(HttpServletRequest request, HttpServletResponse response) {
        auth.admin(request, response);
        return data(responseMapper.toView(db.settings(), SettingsVo.class));
    }

    public ApiResponse<SettingsVo> updateSettings(SettingsUpdateRequest body, HttpServletRequest request, HttpServletResponse response) {
        Object actor = auth.admin(request, response).get("id");
        Map<String, Object> changes = body.changes();
        return db.transaction(() -> {
            Map<String, Object> config = db.settings();
            config.putAll(changes);
            long merchant = integer(config, "merchant_bps", 0, 10000);
            long platform = integer(config, "platform_bps", 0, 10000);
            long referral = integer(config, "referral_bps", 0, 10000);
            long store = integer(config, "store_bps", 0, 10000);
            require(merchant + platform + referral + store == 10000, "RULES", "分账比例须合计10000基点");
            require(merchant == 8000 && platform == 500 && referral + store == 1500,
                    "PHASE_ONE_RULES", "一期固定商家80%、公司5%、渠道15%；只能调整渠道内部比例");
            long water = integer(config, "water_gift_every", 1, 1000);
            integer(config, "counterfeit_multiplier", 1, 10000);
            integer(config, "session_seconds", 300, 86400);
            integer(config, "payment_expiry_seconds", 60, 86400);
            long minimum = integer(config, "video_min_seconds", 1, 120);
            long maximum = integer(config, "video_max_seconds", 1, 120);
            require(minimum <= maximum, "RULES", "视频时长区间无效");
            require(water == 10, "PHASE_ONE_RULES", "一期赠水规则固定为已付完成10桶赠1桶");
            bool(config, "rules_confirmed", false);
            if (config.get("buyout_price_cents") != null) integer(config, "buyout_price_cents", 1, 100000000000L);
            changes.forEach(db::updateSetting);
            db.audit(actor, "settings.update", "settings", null, map("changed", changes));
            return data(responseMapper.toView(config, SettingsVo.class));
        });
    }

    public ApiResponse<PermissionsVo> permissions(HttpServletRequest request, HttpServletResponse response) {
        auth.admin(request, response);
        return data(responseMapper.permissions(db.settings().get("permissions")));
    }

    public ApiResponse<PermissionsVo> updatePermissions(PermissionsUpdateRequest body, HttpServletRequest request, HttpServletResponse response) {
        Object actor = auth.admin(request, response).get("id");
        Map<String, List<String>> changes = body.changes(PERMISSIONS);
        return db.transaction(() -> {
            Map<String, Object> matrix = db.object(db.encode(db.settings().get("permissions")));
            matrix.putAll(changes);
            db.updateSetting("permissions", matrix);
            db.audit(actor, "permissions.update", "settings", null, changes);
            return data(responseMapper.permissions(matrix));
        });
    }
}
