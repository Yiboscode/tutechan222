package cn.jianyun.mall.service;

import cn.jianyun.mall.request.ManagementRequests.CityWriteRequest;
import cn.jianyun.mall.request.ManagementRequests.CommunityWriteRequest;
import cn.jianyun.mall.request.ManagementRequests.ProductReviewRequest;
import cn.jianyun.mall.request.ManagementRequests.ProductStatusRequest;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.AdminRows;
import cn.jianyun.mall.vo.OrderVo;
import cn.jianyun.mall.vo.AuthResponses.UserVo;
import cn.jianyun.mall.vo.ProductVo;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.AdminRowVo;
import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.dao.LocationDao;
import cn.jianyun.mall.mapper.AdminModuleMapper;
import cn.jianyun.mall.model.City;
import cn.jianyun.mall.model.Community;
import cn.jianyun.mall.request.AdminModuleQuery;
import cn.jianyun.mall.vo.CityVo;
import cn.jianyun.mall.vo.CommunityVo;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Service;

import java.util.*;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.*;

@Service
public class AdminCatalogService {
    private static final Set<String> MODULES = Set.of("merchants", "stores", "users", "cities", "communities",
            "products", "orders", "licenses", "settlements", "withdrawals", "audit", "outbox", "refunds", "ledgers", "ticket_redemptions");
    private final DataStore db;
    private final ResponseMapper responseMapper;
    private final SessionService auth;
    private final Locations locations;
    private final LocationDao locationDao;
    private final AdminModuleMapper moduleMapper;
    private final ProductViews products;
    private final OrderService orders;

    public AdminCatalogService(DataStore db, SessionService auth, Locations locations, ProductViews products, OrderService orders,
                               LocationDao locationDao, AdminModuleMapper moduleMapper, ResponseMapper responseMapper) {
        this.db = db;
        this.responseMapper = responseMapper;
        this.auth = auth;
        this.locations = locations;
        this.locationDao = locationDao;
        this.moduleMapper = moduleMapper;
        this.products = products;
        this.orders = orders;
    }

    public ApiResponse<PageVo<AdminRowVo>> list(String module, String q,
                String status, String city,
                String tier, int page,
                int size,
                HttpServletRequest request, HttpServletResponse response) {
        AdminModuleQuery params = new AdminModuleQuery(module, q, status, city, tier, page, size);
        auth.admin(request, response);
        require(MODULES.contains(module), "NOT_FOUND", "模块不存在", 404);
        List<String> columns = moduleMapper.columns(module);
        long total = moduleMapper.count(params, columns, params.term());
        List<Map<String, Object>> rows = moduleMapper.list(params, columns, params.term(), params.offset());
        List<AdminRowVo> views = switch (module) {
            case "products" -> products.views(rows).stream()
                    .<AdminRowVo>map(row -> responseMapper.toView(row, ProductVo.class)).toList();
            case "users" -> {
                Map<String, Object> config = db.settings();
                yield rows.stream().<AdminRowVo>map(row -> responseMapper.toView(auth.publicUser(row, config), UserVo.class)).toList();
            }
            case "orders" -> orders.detailsForPage(rows, false).stream()
                    .<AdminRowVo>map(row -> responseMapper.toView(row, OrderVo.class)).toList();
            default -> rows.stream().map(row -> toAdminRow(module, entity(module, row))).toList();
        };
        return page(views, total, page, size);
    }

    private AdminRowVo toAdminRow(String module, Map<String, Object> row) {
        return switch (module) {
            case "merchants" -> responseMapper.merchant(row);
            case "stores" -> responseMapper.store(row);
            case "cities" -> responseMapper.toView(row, CityVo.class);
            case "communities" -> responseMapper.toView(row, CommunityVo.class);
            case "licenses" -> responseMapper.toView(row, AdminRows.LicenseVo.class);
            case "settlements" -> responseMapper.toView(row, AdminRows.SettlementVo.class);
            case "withdrawals" -> responseMapper.toView(row, AdminRows.WithdrawalVo.class);
            case "audit" -> responseMapper.toView(row, AdminRows.AuditVo.class);
            case "outbox" -> responseMapper.toView(row, AdminRows.OutboxVo.class);
            case "refunds" -> responseMapper.toView(row, AdminRows.RefundVo.class);
            case "ledgers" -> responseMapper.toView(row, AdminRows.LedgerVo.class);
            case "ticket_redemptions" -> responseMapper.toView(row, AdminRows.TicketRedemptionVo.class);
            default -> throw new IllegalStateException("Unsupported admin module: " + module);
        };
    }

    private Map<String, Object> entity(String module, Map<String, Object> row) {
        Map<String, Object> view = new LinkedHashMap<>();
        if (row.get("profile") instanceof String profile) {
            view.putAll(db.object(profile));
            row.remove("profile");
        }
        view.putAll(row);
        for (String key : List.of("allocations", "details", "evidence_media_ids", "payload")) {
            if (view.get(key) instanceof String value) view.put(key, db.decode(value));
        }
        if (module.equals("stores") || module.equals("merchants")) {
            Map<String, Object> account = moduleMapper.subjectAccount(row.get("id"), module.equals("stores"));
            if (account != null) view.putAll(map("username", account.get("username"), "phone", account.get("phone"),
                    "user_id", account.get("id"), "account_active", flag(account.get("active"))));
        }
        return view;
    }

    public ApiResponse<CityVo> createCity(CityWriteRequest body, HttpServletRequest request, HttpServletResponse response) {
        Object actor = auth.admin(request, response).get("id");
        String name = body.name();
        String id = uid("city_");
        return db.transaction(() -> {
            City city = new City();
            city.setId(id);
            city.setName(name);
            city.setActive(body.activeOr(true) ? 1 : 0);
            locationDao.insert(city);
            db.audit(actor, "city.create", "city", id, Map.of());
            return data(CityVo.from(locationDao.city(id)));
        });
    }

    public ApiResponse<CityVo> patchCity(String id, CityWriteRequest body,
                     HttpServletRequest request, HttpServletResponse response) {
        Object actor = auth.admin(request, response).get("id");
        return db.transaction(() -> {
            City city = locationDao.city(id);
            require(city != null, "NOT_FOUND", "城市不存在", 404);
            city.setName(body.nameOr(city.getName()));
            city.setActive(body.activeOr(flag(city.getActive())) ? 1 : 0);
            locationDao.update(city);
            db.audit(actor, "city.update", "city", id, Map.of());
            return data(CityVo.from(locationDao.city(id)));
        });
    }

    public ApiResponse<CommunityVo> createCommunity(CommunityWriteRequest body, HttpServletRequest request, HttpServletResponse response) {
        Object actor = auth.admin(request, response).get("id");
        String city = body.cityId();
        Map<String, Object> changes = body.changes();
        Locations.coordinates(changes);
        String id = uid("com_");
        return db.transaction(() -> {
            locations.check(city, null);
            Community community = new Community();
            community.setId(id);
            community.setCityId(city);
            setCommunityFields(community, changes, body.activeOr(true));
            locationDao.insert(community);
            db.audit(actor, "community.create", "community", id, Map.of());
            return data(CommunityVo.from(locationDao.community(id)));
        });
    }

    public ApiResponse<CommunityVo> patchCommunity(String id, CommunityWriteRequest body,
                          HttpServletRequest request, HttpServletResponse response) {
        Object actor = auth.admin(request, response).get("id");
        return db.transaction(() -> {
            Community community = locationDao.community(id);
            require(community != null, "NOT_FOUND", "小区不存在", 404);
            Map<String, Object> merged = map("city_id", community.getCityId(), "name", community.getName(),
                    "latitude", community.getLatitude(), "longitude", community.getLongitude());
            merged.putAll(body.changes());
            require(Objects.equals(merged.get("city_id"), community.getCityId()), "CITY_MIGRATION", "已建小区不能直接改变所属城市");
            Locations.coordinates(merged);
            setCommunityFields(community, merged, body.activeOr(flag(community.getActive())));
            locationDao.update(community);
            db.audit(actor, "community.update", "community", id, Map.of());
            return data(CommunityVo.from(locationDao.community(id)));
        });
    }

    private void setCommunityFields(Community community, Map<String, Object> values, boolean active) {
        community.setName(string(values, "name", 1, 200));
        community.setLatitude(values.get("latitude") instanceof Number latitude ? latitude.doubleValue() : null);
        community.setLongitude(values.get("longitude") instanceof Number longitude ? longitude.doubleValue() : null);
        community.setActive(active ? 1 : 0);
    }

    public ApiResponse<ProductVo> review(String id, ProductReviewRequest body,
                  HttpServletRequest request, HttpServletResponse response) {
        return reviewProduct(id, body, auth.admin(request, response).get("id"));
    }

    private ApiResponse<ProductVo> reviewProduct(String id, ProductReviewRequest body, Object actor) {
        return db.transaction(() -> {
            Map<String, Object> product = moduleMapper.findProduct(id);
            require(product != null, "NOT_FOUND", "商品不存在", 404);
            boolean approve = body.approve();
            require(!approve || "approved".equals(moduleMapper.merchantStatus(product.get("merchant_id"))),
                    "MERCHANT_INACTIVE", "供应商未获批准，不能上架", 409);
            require(!approve || !((List<?>) db.decode((String) product.get("images"))).isEmpty(),
                    "PRODUCT_IMAGES", "商品须上传至少一张真实图片才能上架", 409);
            Map<String, Object> note = map("note", body.reviewNote());
            moduleMapper.reviewProduct(approve ? "approved" : "rejected", string(note, "note", 0, 2000), now(), id);
            db.audit(actor, approve ? "product.approve" : "product.reject", "product", id, note);
            return data(responseMapper.toView(products.view(moduleMapper.findProduct(id)), ProductVo.class));
        });
    }

    public ApiResponse<ProductVo> status(String id, ProductStatusRequest body,
                  HttpServletRequest request, HttpServletResponse response) {
        Object actor = auth.admin(request, response).get("id");
        String status = body.status();
        if ("approved".equals(status)) return reviewProduct(id, body.relisting(), actor);
        return db.transaction(() -> {
            require(moduleMapper.takeProductOffline(now(), id) != 0,
                    "NOT_FOUND", "商品不存在", 404);
            db.audit(actor, "product.offline", "product", id, Map.of());
            return data(responseMapper.toView(products.view(moduleMapper.findProduct(id)), ProductVo.class));
        });
    }
}
