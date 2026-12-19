package cn.jianyun.mall.service;

import cn.jianyun.mall.vo.AuthResponses.UserVo;
import cn.jianyun.mall.vo.CatalogResponses.PublicConfigVo;
import cn.jianyun.mall.vo.CatalogResponses.CapabilitiesVo;
import cn.jianyun.mall.vo.CatalogResponses.PaymentMethodVo;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.CatalogResponses.PublicStoreVo;
import cn.jianyun.mall.vo.ProductVo;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.ResponseFlags.HealthVo;
import cn.jianyun.mall.vo.CatalogResponses.CategoryVo;
import cn.jianyun.mall.vo.CatalogResponses.BootstrapVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.dao.LocationDao;
import cn.jianyun.mall.mapper.CatalogMapper;
import cn.jianyun.mall.request.CatalogQuery;
import cn.jianyun.mall.utils.Api;
import cn.jianyun.mall.vo.CityVo;
import cn.jianyun.mall.vo.CommunityVo;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.Map;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

import static cn.jianyun.mall.utils.Api.*;

@Service
public class CatalogService {
    // Public browse pages only. Do not retain a priced page after the read has finished.
    private final ConcurrentHashMap<CatalogQuery, CompletableFuture<ApiResponse<PageVo<ProductVo>>>> browsing =
            new ConcurrentHashMap<>();
    private final DataStore db;
    private final ResponseMapper responseMapper;
    private final LocationDao locations;
    private final CatalogMapper catalog;
    private final cn.jianyun.mall.platform.CatalogRead search;
    private final ProductViews products;
    private final SessionService auth;
    private final PaymentService payments;
    private final TrackingService tracking;
    private final PromotionCodes codes;
    private final WechatPayGateway wechat;
    private final cn.jianyun.mall.utils.MediaTools mediaTools;

    public CatalogService(cn.jianyun.mall.platform.CatalogRead search,DataStore db, ProductViews products, SessionService auth, LocationDao locations, CatalogMapper catalog, ResponseMapper responseMapper, PaymentService payments, TrackingService tracking, PromotionCodes codes, WechatPayGateway wechat, cn.jianyun.mall.utils.MediaTools mediaTools) {
        this.search=search;
        this.mediaTools = mediaTools;
        this.wechat = wechat;
        this.codes = codes;
        this.tracking = tracking;
        this.payments = payments;
        this.db = db;
        this.responseMapper = responseMapper;
        this.locations = locations;
        this.catalog = catalog;
        this.products = products;
        this.auth = auth;
    }

    public ApiResponse<HealthVo> health() {
        catalog.healthCheck();
        return data(new HealthVo("ok"));
    }

    public ApiResponse<BootstrapVo> bootstrap(HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = null;
        if (SessionService.token(request) != null) {
            try { user = auth.current(request, response); }
            catch (Api.Error error) {
                if (error.status() != 401 && error.status() != 403) throw error;
            }
        }
        Map<String, Object> config = db.settings();
        Map<String, Object> visible = map();
        for (String key : List.of("rules_confirmed", "merchant_bps", "platform_bps", "referral_bps", "store_bps",
                "counterfeit_multiplier", "water_gift_every", "buyout_price_cents", "video_min_seconds", "video_max_seconds")) {
            visible.put(key, config.get(key));
        }
        return data(new BootstrapVo(responseMapper.toView(user, UserVo.class), activeCities(), activeCommunities(""),
                responseMapper.toView(visible, PublicConfigVo.class), capabilities(config, true)));
    }

    public CapabilitiesVo capabilities(Map<String, Object> config, boolean includeQr) {
        List<PaymentMethodVo> methods = payments.methods().methods();
        String logisticsMode = tracking.mode();
        boolean configured = wechat.configured();
        boolean ready = methods.stream().anyMatch(m -> "wechat".equals(m.id()) && "real".equals(m.mode()));
        Map<String, Object> capabilities = map("payments", ready, "payment_provider", ready ? "wechatpay" : null, "payment_methods", methods,
                "online_payment", !methods.isEmpty(), "alipay", methods.stream().filter(m -> "alipay".equals(m.id()))
                        .map(PaymentMethodVo::mode).findFirst().orElse(null), "bankcard", payments.bankcardMode(), "wechat_login", WechatIdentity.configured(),
                "payment_configured", configured, "rules_confirmed", config.get("rules_confirmed"),
                "logistics", List.of("mock", "kuaidi100").contains(logisticsMode), "logistics_mode", logisticsMode, "maps", true,
                "sandbox", auth.development(), "video_upload", mediaTools.available(), "payouts", false,
                "profitsharing_mode", !auth.development() && "mock".equals(OrderService.profitsharingMode()) ? "disabled" : OrderService.profitsharingMode(),
                "payment_note", !methods.isEmpty() ? "支付方式以各商家订单收银台为准" : "请先配置商户证书并确认分账与赔付规则",
                "payout_note", "提现审批后保留待出款状态；需核对真实收款主体及支付服务商出款能力",
                "qrcode", includeQr ? codes.source() : null);
        return responseMapper.toView(capabilities, CapabilitiesVo.class);
    }

    private List<CityVo> activeCities() {
        return locations.activeCities().stream().map(CityVo::from).toList();
    }

    private List<CommunityVo> activeCommunities(String city) {
        return locations.activeCommunities(city).stream().map(CommunityVo::from).toList();
    }

    public ApiResponse<PageVo<CityVo>> cities() { return page(activeCities()); }

    public ApiResponse<PageVo<CommunityVo>> communities(String city) {
        return page(activeCommunities(city));
    }

    public ApiResponse<PageVo<PublicStoreVo>> stores(String city,
                  String community) {
        return page(responseMapper.toViews(catalog.publicStores(city, city, community, community), PublicStoreVo.class));
    }

    public ApiResponse<PageVo<ProductVo>> products(String city,
                    String category, String q,
                    int page, int size) {
        CatalogQuery query = new CatalogQuery(city, category, q, page, size);
        if (!query.search().isBlank()) return productPage(query); // Sentinel counts each keyword search.
        CompletableFuture<ApiResponse<PageVo<ProductVo>>> current = new CompletableFuture<>();
        var pending = browsing.putIfAbsent(query, current);
        if (pending != null) return awaitPage(pending);
        try {
            var result = productPage(query);
            current.complete(result);
            return result;
        } catch (RuntimeException | java.lang.Error failure) {
            current.completeExceptionally(failure);
            throw failure;
        } finally {
            browsing.remove(query, current);
        }
    }

    private ApiResponse<PageVo<ProductVo>> awaitPage(CompletableFuture<ApiResponse<PageVo<ProductVo>>> pending) {
        try {
            return pending.get(3, TimeUnit.SECONDS);
        } catch (InterruptedException ex) {
            Thread.currentThread().interrupt();
        } catch (ExecutionException ex) {
            if (ex.getCause() instanceof RuntimeException failure) throw failure;
            if (ex.getCause() instanceof java.lang.Error failure) throw failure;
        } catch (TimeoutException ex) {
            // A stalled query must not retain all request threads.
        }
        throw new Api.Error("CATALOG_BUSY", "商品列表加载繁忙，请稍后重试", 503);
    }

    private ApiResponse<PageVo<ProductVo>> productPage(CatalogQuery query) {
        var result = search.read(query);
        return page(responseMapper.toViews(products.views(result.rows()), ProductVo.class), result.total(), query.page(), query.size());
    }

    public ApiResponse<PageVo<CategoryVo>> categories(String city) {
        return page(responseMapper.toViews(catalog.categories(city), CategoryVo.class));
    }

    public ApiResponse<ProductVo> product(String id) {
        Map<String, Object> row = catalog.visibleProduct(id);
        require(row != null, "NOT_FOUND", "商品未上架或不存在", 404);
        Map<String, Object> product = products.view(row);
        product.put("reviews", catalog.productReviews(id).stream().map(db::decode).toList());
        return data(responseMapper.toView(product, ProductVo.class));
    }
}
