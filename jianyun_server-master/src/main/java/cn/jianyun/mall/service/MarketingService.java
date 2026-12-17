package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.*;
import cn.jianyun.mall.model.License;
import cn.jianyun.mall.model.Media;
import cn.jianyun.mall.model.Session;
import cn.jianyun.mall.model.User;
import cn.jianyun.mall.request.MarketingRequests;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.AdminRows.LicenseVo;
import cn.jianyun.mall.vo.AuthResponses.UserVo;
import cn.jianyun.mall.vo.MarketingResponses.*;
import cn.jianyun.mall.vo.PageVo;
import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.core.toolkit.Wrappers;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.require;

@Service
@RequiredArgsConstructor
public class MarketingService {
    private static final List<String> TIERS = List.of("业务员", "业务经理", "个体合伙人", "有限公司合伙人", "公司副总", "城市总");
    private final DataStore db;
    private final UserMapper users;
    private final SessionMapper sessions;
    private final SessionService auth;
    private final LicenseMapper licenses;
    private final MediaMapper media;
    private final Locations locations;
    private final WorkbenchService workbench;
    private final MarketingMapper marketing;
    private final ResponseMapper responses;

    public Me me(Map<String, Object> user) {
        UserVo value = responses.toView(user, UserVo.class);
        Long tier = value.tier();
        return new Me(value, tier, tier == null ? "未加入" : TIERS.get(Math.toIntExact(tier)),
                recruits(value.id(), tier == null ? 0 : tier, value.cityId()), value.referralCode(), value.permissions(),
                licenses.selectList(Wrappers.<License>lambdaQuery().eq(License::getUserId, value.id()).orderByDesc(License::getCreatedAt))
                        .stream().map(MarketingService::view).toList(), new Requirements(10, 2, 3));
    }

    public UserVo join(Map<String, Object> user, MarketingRequests.Join body) {
        require(Set.of("user", "merchant", "store").contains(user.get("role")), "FORBIDDEN", "当前角色无权执行此操作", 403);
        return db.transaction(() -> {
            String id = (String) user.get("id");
            User row = current(id);
            require(row != null, "UNAUTHENTICATED", "登录已过期或已撤销", 401);
            if (row.getTier() != null) return publicUser(row);
            String referral = row.getReferrerId();
            String requested = body.referral();
            if (requested != null) {
                String resolved = referrer(requested, id);
                require(referral == null || referral.equals(resolved), "REFERRAL_BOUND", "已有推荐关系不能更换", 409);
                referral = resolved;
            }
            String city = row.getCityId();
            if ("user".equals(row.getRole())) {
                String cityInput = body.city();
                if (cityInput != null) city = cityInput;
                if (city == null && referral != null) {
                    User parent = users.selectById(referral);
                    if (parent != null) city = parent.getCityId();
                }
            }
            require(city != null && !city.isEmpty(), "CITY", "加入前请选择已开通城市");
            locations.check(city, null);
            users.update(null, Wrappers.<User>lambdaUpdate().eq(User::getId, id)
                    .set(User::getTier, 0L).set(User::getCityId, city).set(User::getReferrerId, referral));
            db.audit(id, "marketing.join", "user", id, Map.of());
            return publicUser(users.selectById(id));
        });
    }

    public List<Member> team(Map<String, Object> user) {
        permission(user, "marketing.team");
        return users.selectList(Wrappers.<User>lambdaQuery().select(User::getId, User::getName, User::getTier, User::getCityId, User::getActive)
                        .eq(User::getReferrerId, user.get("id")).orderByAsc(User::getCreatedAt)).stream()
                .map(row -> new Member(row.getId(), row.getName(), row.getTier(), row.getCityId(), row.getActive())).toList();
    }

    public Report report(Map<String, Object> user, String city) {
        permission(user, "marketing.report");
        if (!city.isEmpty()) {
            permission(user, "marketing.city");
            boolean admin = "admin".equals(user.get("role"));
            require(admin || user.get("tier") instanceof Number tier && tier.longValue() >= 3,
                    "TIER", "当前资格不支持城市报表", 403);
            require(admin || city.equals(user.get("city_id")), "CITY_SCOPE", "无权访问其他城市数据", 403);
            return marketing.cityReport(city);
        }
        long count = users.selectCount(Wrappers.<User>lambdaQuery().eq(User::getReferrerId, user.get("id")).eq(User::getActive, 1));
        return new TeamReport(count, workbench.earnings(user));
    }

    public LicenseVo submit(String id, MarketingRequests.License body) {
        String kind = body.kind();
        String number = body.number();
        String mediaId = body.mediaId();
        return db.transaction(() -> {
            require(media.exists(Wrappers.<Media>lambdaQuery().eq(Media::getId, mediaId).eq(Media::getKind, "license").eq(Media::getUserId, id)),
                    "LICENSE_MEDIA", "须上传本人私有执照文件", 403);
            checkNumber(number, id);
            License row = new License();
            row.setId(uid("lic_"));
            row.setUserId(id);
            row.setKind(kind);
            row.setNumber(number);
            row.setMediaId(mediaId);
            row.setCreatedAt(now());
            licenses.insert(row);
            db.audit(id, "license.submit", "license", row.getId(), Map.of());
            return view(licenses.selectById(row.getId()));
        });
    }

    public LicenseVo review(String admin, String id, MarketingRequests.Review body) {
        return db.transaction(() -> {
            License row = licenses.selectById(id);
            require(row != null, "NOT_FOUND", "执照申请不存在", 404);
            boolean approve = body.approve();
            User user = users.selectById(row.getUserId());
            if (approve) checkNumber(row.getNumber(), row.getUserId());
            row.setStatus(approve ? "approved" : "rejected");
            row.setNote(body.note());
            row.setReviewedAt(now());
            licenses.updateById(row);
            if (!approve && user != null && user.getTier() != null && user.getTier() >= 2) {
                String kind = user.getTier() == 2 ? "individual" : "company";
                if (!approved(row.getUserId(), kind, id)) {
                    users.update(null, Wrappers.<User>lambdaUpdate().eq(User::getId, row.getUserId()).set(User::getTier, 1L));
                    sessions.delete(Wrappers.<Session>lambdaQuery().eq(Session::getUserId, row.getUserId()));
                }
            }
            db.audit(admin, approve ? "license.approve" : "license.reject", "license", id, Map.of());
            return view(row);
        });
    }

    public UserVo promote(String admin, String id) {
        return db.transaction(() -> {
            User row = current(id);
            require(row != null && row.getTier() != null, "TIER", "用户尚未加入营销体系");
            long tier = row.getTier();
            long target = tier + 1;
            require(target <= 5, "TIER_MAX", "已达到最高等级", 409);
            require(recruits(id, tier, row.getCityId()) >= 10, "PROMOTION_RECRUITS", "需10名有效且达到前一级的同城直属下级", 409);
            if (target >= 2) {
                require(approved(id, target == 2 ? "individual" : "company", null),
                        "PROMOTION_LICENSE", "对应营业执照尚未审核通过", 409);
            }
            users.update(null, Wrappers.<User>lambdaUpdate().eq(User::getId, id).set(User::getTier, target));
            db.audit(admin, "marketing.promote", "user", id, Map.of("before", tier, "after", target));
            return publicUser(users.selectById(id));
        });
    }

    private User current(String id) {
        return users.selectOne(Wrappers.<User>lambdaQuery().eq(User::getId, id).eq(User::getActive, 1).last("FOR UPDATE"));
    }

    private String referrer(String code, String id) {
        User row = users.selectOne(Wrappers.<User>lambdaQuery().eq(User::getReferralCode, code).eq(User::getActive, 1).isNotNull(User::getTier));
        require(row != null, "REFERRAL", "推荐码不存在或推荐人尚未加入营销体系");
        require(!id.equals(row.getId()), "REFERRAL_CYCLE", "不能推荐自己");
        User cursor = row;
        Set<String> visited = new HashSet<>();
        while (cursor != null && cursor.getReferrerId() != null && !cursor.getReferrerId().isEmpty()) {
            require(visited.add(cursor.getId()) && !id.equals(cursor.getReferrerId()), "REFERRAL_CYCLE", "推荐关系不能形成循环");
            cursor = users.selectById(cursor.getReferrerId());
        }
        return row.getId();
    }

    private long recruits(String id, long tier, String city) {
        LambdaQueryWrapper<User> query = Wrappers.<User>lambdaQuery().eq(User::getReferrerId, id).eq(User::getActive, 1).ge(User::getTier, tier);
        if (city == null) query.isNull(User::getCityId);
        else query.eq(User::getCityId, city);
        return users.selectCount(query);
    }

    private boolean approved(String id, String kind, String exclude) {
        return licenses.exists(Wrappers.<License>lambdaQuery().eq(License::getUserId, id).eq(License::getKind, kind)
                .eq(License::getStatus, "approved").ne(exclude != null, License::getId, exclude));
    }

    private void checkNumber(String number, String user) {
        require(!licenses.exists(Wrappers.<License>lambdaQuery().eq(License::getNumber, number).ne(License::getUserId, user)
                        .in(License::getStatus, "pending", "approved")),
                "LICENSE_DUPLICATE", "该执照已用于其他账户", 409);
    }

    private UserVo publicUser(User row) { return responses.toView(auth.publicUser(responses.toDatabaseFields(row), db.settings()), UserVo.class); }
    private static LicenseVo view(License row) {
        return new LicenseVo(row.getId(), row.getUserId(), row.getKind(), row.getMediaId(), row.getNumber(),
                row.getStatus(), row.getNote(), row.getCreatedAt(), row.getReviewedAt());
    }

    private static void permission(Map<String, Object> user, String permission) {
        require("admin".equals(user.get("role")) || user.get("permissions") instanceof List<?> names && names.contains(permission),
                "PERMISSION", "当前等级尚无此权限", 403);
    }
}
