package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.*;
import cn.jianyun.mall.model.*;
import cn.jianyun.mall.request.AdminAccountRequests;
import cn.jianyun.mall.request.AdminAccountRequests.Point;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.AdminAccountResponses.*;
import cn.jianyun.mall.vo.AdminRows.MerchantVo;
import cn.jianyun.mall.vo.AdminRows.StoreVo;
import cn.jianyun.mall.vo.AuthResponses.UserVo;
import com.baomidou.mybatisplus.core.conditions.update.LambdaUpdateWrapper;
import com.baomidou.mybatisplus.core.toolkit.Wrappers;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.TreeSet;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.*;

@Service
@RequiredArgsConstructor
public class AdminAccountService {
    private final DataStore db;
    private final Locations locations;
    private final SessionService sessions;
    private final ResponseMapper view;
    private final ObjectMapper json;
    private final UserMapper users;
    private final MerchantMapper merchants;
    private final StoreMapper stores;
    private final ProductMapper products;
    private final SessionMapper sessionsMapper;
    private final BuyoutMapper buyouts;
    private final MediaMapper media;

    public MerchantCreated createMerchant(String admin, AdminAccountRequests.Create body) {
        String name = body.name();
        String city = body.cityId(true);
        Credentials credentials = credentials(body);
        String status = body.status();
        return db.transaction(() -> {
            locations.check(city, null);
            Merchant row = new Merchant();
            row.setId(uid("mer_"));
            row.setName(name);
            row.setCityId(city);
            row.setSource(body.source());
            row.setStatus(status);
            merchants.insert(row);
            UserVo user = createUser(credentials, name, body.phone(), "merchant", city, row.getId(), null);
            db.audit(admin, "merchant.create", "merchant", row.getId(), map("user_id", user.id()));
            return new MerchantCreated(merchantView(merchants.selectById(row.getId())), user, credentials.temporary());
        });
    }

    public MerchantVo patchMerchant(String admin, String id, AdminAccountRequests.Patch body) {
        body.merchant();
        return db.transaction(() -> {
            Merchant row = merchants.selectById(id);
            require(row != null, "NOT_FOUND", "供应商不存在", 404);
            if (body.has("name")) row.setName(body.name(200));
            if (body.has("source")) row.setSource(body.source());
            if (body.has("city_id")) {
                String city = body.merchantCity();
                locations.check(city, null);
                require(!products.exists(Wrappers.<Product>lambdaQuery().eq(Product::getMerchantId, id).ne(Product::getCityId, city)),
                        "CITY_MIGRATION", "已有商品不能直接迁移城市，请先处理原城市商品", 409);
                users.update(null, Wrappers.<User>lambdaUpdate().eq(User::getMerchantId, id).set(User::getCityId, city));
                row.setCityId(city);
            }
            if (body.has("phone")) users.update(null, Wrappers.<User>lambdaUpdate()
                    .eq(User::getMerchantId, id).set(User::getPhone, body.merchantPhone()));
            if (body.has("status")) {
                row.setStatus(body.status());
                if (!"approved".equals(row.getStatus())) {
                    products.update(null, Wrappers.<Product>lambdaUpdate().eq(Product::getMerchantId, id)
                            .set(Product::getStatus, "offline").set(Product::getUpdatedAt, now()));
                    revoke(users.selectList(Wrappers.<User>lambdaQuery().select(User::getId).eq(User::getMerchantId, id)));
                }
            }
            merchants.updateById(row);
            db.audit(admin, "merchant.update", "merchant", id, map("fields", body.keys()));
            return merchantView(row);
        });
    }

    public StoreCreated createStore(String admin, AdminAccountRequests.Create body) {
        Credentials credentials = credentials(body);
        String name = body.name();
        String city = body.cityId(true);
        String community = body.communityId();
        Point point = body.point();
        String owner = body.ownerName(name);
        String phone = body.phone();
        return db.transaction(() -> {
            locations.check(city, community);
            Store row = new Store();
            row.setId(uid("st_"));
            row.setName(name);
            row.setCityId(city);
            row.setCommunityId(community);
            row.setLatitude(point.latitude());
            row.setLongitude(point.longitude());
            stores.insert(row);
            UserVo user = createUser(credentials, owner, phone, "store", city, null, row.getId());
            db.audit(admin, "store.create", "store", row.getId(), map("user_id", user.id(), "community_id", community));
            return new StoreCreated(storeView(stores.selectById(row.getId())), user, credentials.temporary());
        });
    }

    public StoreVo patchStore(String admin, String id, AdminAccountRequests.Patch body) {
        body.store();
        return db.transaction(() -> {
            Store row = stores.selectById(id);
            require(row != null, "NOT_FOUND", "门店不存在", 404);
            String city = body.has("city_id") ? body.city() : row.getCityId();
            String community = body.has("community_id") ? body.community() : row.getCommunityId();
            require(city != null, "CITY", "城市不存在或未开通");
            locations.check(city, community);
            Point point = body.point(row.getLatitude(), row.getLongitude());
            boolean active = body.active(flag(row.getActive()));
            stores.update(null, Wrappers.<Store>lambdaUpdate().eq(Store::getId, id)
                    .set(Store::getName, body.has("name") ? body.name(200) : row.getName())
                    .set(Store::getCityId, city).set(Store::getCommunityId, community).set(Store::getActive, active ? 1 : 0)
                    .set(Store::getLatitude, point.latitude()).set(Store::getLongitude, point.longitude()));
            users.update(null, Wrappers.<User>lambdaUpdate().eq(User::getStoreId, id).set(User::getCityId, city));
            if (!active) revoke(users.selectList(Wrappers.<User>lambdaQuery().select(User::getId).eq(User::getStoreId, id)));
            db.audit(admin, "store.update", "store", id, map("fields", body.keys()));
            return storeView(stores.selectById(id));
        });
    }

    public UserCreated createAccount(String admin, AdminAccountRequests.Create body) {
        String role = body.role();
        Credentials credentials = credentials(body);
        String name = body.name();
        String city = body.cityId(false);
        String phone = body.phone();
        return db.transaction(() -> {
            if (city != null) locations.check(city, null);
            require(!"rider".equals(role) || city != null, "CITY", "配送员须绑定城市");
            UserVo user = createUser(credentials, name, phone, role, city, null, null);
            db.audit(admin, "user.create", "user", user.id(), map("role", role));
            return new UserCreated(user, credentials.temporary());
        });
    }

    public UserVo patchUser(String admin, String id, AdminAccountRequests.Patch body) {
        body.user();
        return db.transaction(() -> {
            User row = users.selectById(id);
            require(row != null, "NOT_FOUND", "用户不存在", 404);
            boolean subject = List.of("merchant", "store").contains(row.getRole());
            TreeSet<String> fields = new TreeSet<>(body.keys());
            LambdaUpdateWrapper<User> changes = Wrappers.<User>lambdaUpdate().eq(User::getId, id);
            if (body.has("sales_user_id")) {
                String seller = body.seller();
                if (seller != null) {
                    require(!seller.equals(id), "SALES_USER", "专属业务员无效");
                    require("user".equals(row.getRole()), "SALES_BIND_ROLE", "仅消费者账号可以绑定专属业务员");
                    require(users.exists(Wrappers.<User>lambdaQuery().eq(User::getId, seller).eq(User::getActive, 1).isNotNull(User::getTier)),
                            "SALES_USER", "专属业务员须为已加入营销体系的有效账号");
                }
                changes.set(User::getSalesUserId, seller).set(User::getSalesBoundAt, seller == null ? null : now());
                fields.add("sales_bound_at");
            }
            if (body.has("name")) changes.set(User::getName, body.name(100));
            if (body.has("phone")) changes.set(User::getPhone, body.userPhone());
            String city = row.getCityId();
            if (body.has("city_id")) {
                city = body.city();
                if (city != null) locations.check(city, null);
                require(!subject, "SUBJECT_CITY", "主体城市须通过对应主体管理修改");
                changes.set(User::getCityId, city);
            }
            String role = row.getRole();
            if (body.has("role")) {
                require(!subject, "ROLE", "不能脱离主体映射任意改变商家/门店角色");
                role = body.role();
                changes.set(User::getRole, role);
            }
            require(!"rider".equals(role) || city != null && !city.isEmpty(), "CITY", "配送员须绑定城市");
            boolean active = body.active(flag(row.getActive()));
            if (body.has("active")) changes.set(User::getActive, active ? 1 : 0);
            if ("admin".equals(row.getRole()) && (!"admin".equals(role) || !active)) {
                require(users.selectCount(Wrappers.<User>lambdaQuery().eq(User::getRole, "admin").eq(User::getActive, 1)) > 1,
                        "LAST_ADMIN", "不能停用或降级唯一有效管理员", 409);
            }
            require(!fields.isEmpty(), "EMPTY", "没有可修改字段");
            users.update(null, changes);
            revoke(id);
            db.audit(admin, "user.update", "user", id, map("fields", fields));
            return publicUser(users.selectById(id));
        });
    }

    public Reset reset(String admin, String id, AdminAccountRequests.Reset body) {
        String supplied = body.password();
        String password = supplied == null ? SessionService.random(18) : supplied;
        String hash = SessionService.passwordHash(password);
        return db.transaction(() -> {
            int changed = users.update(null, Wrappers.<User>lambdaUpdate().eq(User::getId, id)
                    .set(User::getPasswordHash, hash).set(User::getMustChangePassword, 1));
            require(changed == 1, "NOT_FOUND", "用户不存在", 404);
            revoke(id);
            db.audit(admin, "user.password_reset", "user", id, Map.of());
            return new Reset(id, password, true, true);
        });
    }

    public cn.jianyun.mall.vo.AdminAccountResponses.Buyout buyout(String admin, String storeId, AdminAccountRequests.Buyout body) {
        boolean confirm = body.confirm();
        String note = body.note();
        return db.transaction(() -> {
            require(stores.selectById(storeId) != null, "NOT_FOUND", "门店不存在", 404);
            cn.jianyun.mall.model.Buyout old = buyouts.selectOne(Wrappers.<cn.jianyun.mall.model.Buyout>lambdaQuery()
                    .eq(cn.jianyun.mall.model.Buyout::getStoreId, storeId));
            Object configured = db.settings().get("buyout_price_cents");
            Long amount = configured instanceof Integer || configured instanceof Long ? ((Number) configured).longValue() : null;
            String proof = body.proof();
            if (old != null && "confirmed_manual".equals(old.getStatus())) {
                require(confirm && Objects.equals(proof, old.getProofMediaId()), "BUYOUT_IMMUTABLE",
                        "已核验付款记录不可降级或改写；请保留原凭证和成交金额", 409);
                return buyoutView(old);
            }
            if (proof != null && !proof.isEmpty()) {
                require(media.exists(Wrappers.<Media>lambdaQuery().eq(Media::getId, proof)
                                .eq(Media::getUserId, admin).eq(Media::getKind, "license")),
                        "BUYOUT_PROOF", "须提供管理员本人上传的私有付款核验凭证(kind=license)", 409);
            }
            if (confirm) {
                require(amount != null && amount > 0, "BUYOUT_UNCONFIGURED", "经营权金额尚未配置，不能确认付款", 409);
                require(proof != null && !proof.isEmpty(), "BUYOUT_PROOF", "须提供已上传的管理员私有付款核验凭证", 409);
                require(!buyouts.exists(Wrappers.<cn.jianyun.mall.model.Buyout>lambdaQuery()
                                .eq(cn.jianyun.mall.model.Buyout::getProofMediaId, proof)
                                .ne(cn.jianyun.mall.model.Buyout::getStoreId, storeId)
                                .eq(cn.jianyun.mall.model.Buyout::getStatus, "confirmed_manual")),
                        "BUYOUT_PROOF_REUSED", "该核验凭证已用于另一门店的经营权付款", 409);
                require(!note.isEmpty(), "BUYOUT_NOTE", "须填写线下款项核对说明");
            }
            String status = confirm ? "confirmed_manual" : "registered";
            cn.jianyun.mall.model.Buyout row = old == null ? new cn.jianyun.mall.model.Buyout() : old;
            row.setAmountCents(amount);
            row.setStatus(status);
            row.setProofMediaId(proof);
            row.setNote(note);
            if (old == null) {
                row.setId(uid("buy_"));
                row.setStoreId(storeId);
                row.setCreatedAt(now());
                buyouts.insert(row);
            } else {
                buyouts.update(null, Wrappers.<cn.jianyun.mall.model.Buyout>lambdaUpdate()
                        .eq(cn.jianyun.mall.model.Buyout::getId, old.getId()).set(cn.jianyun.mall.model.Buyout::getAmountCents, amount)
                        .set(cn.jianyun.mall.model.Buyout::getStatus, status).set(cn.jianyun.mall.model.Buyout::getProofMediaId, proof)
                        .set(cn.jianyun.mall.model.Buyout::getNote, note));
            }
            stores.update(null, Wrappers.<Store>lambdaUpdate().eq(Store::getId, storeId).set(Store::getBuyoutStatus, status));
            db.audit(admin, "store.buyout", "store", storeId, map("confirm_manual", confirm, "amount_cents", amount, "proof_media_id", proof));
            return buyoutView(row);
        });
    }

    private record Credentials(String username, String hash, String temporary) {}

    private Credentials credentials(AdminAccountRequests.Create body) {
        String username = body.username();
        String supplied = body.password();
        String password = supplied == null ? SessionService.random(18) : supplied;
        return new Credentials(username, SessionService.passwordHash(password), supplied == null ? password : null);
    }

    private UserVo createUser(Credentials credentials, String name, String phone, String role, String city, String merchant, String store) {
        require(!users.exists(Wrappers.<User>lambdaQuery().eq(User::getUsernameFold, SessionService.fold(credentials.username()))),
                "USERNAME_EXISTS", "账号已存在", 409);
        User row = new User();
        row.setId(uid("u_"));
        row.setUsername(credentials.username());
        row.setPasswordHash(credentials.hash());
        row.setMustChangePassword(credentials.temporary() == null ? 0 : 1);
        row.setName(name);
        row.setPhone(phone);
        row.setRole(role);
        row.setCityId(city);
        row.setMerchantId(merchant);
        row.setStoreId(store);
        row.setReferralCode(SessionService.random(9));
        row.setCreatedAt(now());
        users.insert(row);
        return publicUser(users.selectById(row.getId()));
    }

    private void revoke(List<User> list) {
        if (!list.isEmpty()) sessionsMapper.delete(Wrappers.<Session>lambdaQuery().in(Session::getUserId, list.stream().map(User::getId).toList()));
    }

    private void revoke(String id) {
        sessionsMapper.delete(Wrappers.<Session>lambdaQuery().eq(Session::getUserId, id));
    }

    private UserVo publicUser(User row) { return view.toView(sessions.publicUser(view.toDatabaseFields(row), db.settings()), UserVo.class); }

    private MerchantVo merchantView(Merchant row) {
        return new MerchantVo(row.getId(), row.getName(), row.getCityId(), row.getSource(), row.getStatus(), profile(row.getProfile(),
                "id", "name", "city_id", "source", "status"));
    }

    private StoreVo storeView(Store row) {
        return new StoreVo(row.getId(), row.getName(), row.getCityId(), row.getCommunityId(), row.getActive(), row.getLatitude(),
                row.getLongitude(), row.getCoordSystem(), row.getBuyoutStatus(), row.getTicketCode(), profile(row.getProfile(), "id",
                "name", "city_id", "community_id", "active", "latitude", "longitude", "coord_system", "buyout_status", "ticket_code"));
    }

    private Map<String, JsonNode> profile(String encoded, String... reserved) {
        Map<String, JsonNode> result = new LinkedHashMap<>();
        if (encoded != null) db.object(encoded).forEach((key, value) -> result.put(key, json.valueToTree(value)));
        for (String key : reserved) result.remove(key);
        return result;
    }

    private static cn.jianyun.mall.vo.AdminAccountResponses.Buyout buyoutView(cn.jianyun.mall.model.Buyout row) {
        return new cn.jianyun.mall.vo.AdminAccountResponses.Buyout(row.getId(), row.getStoreId(), row.getAmountCents(), row.getStatus(),
                row.getProofMediaId(), row.getNote(), row.getCreatedAt());
    }
}
