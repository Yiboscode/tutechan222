package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.TrackingCacheMapper;
import cn.jianyun.mall.model.Order;
import cn.jianyun.mall.model.TrackingCache;
import cn.jianyun.mall.utils.Api;
import cn.jianyun.mall.vo.OrderVo;
import cn.jianyun.mall.vo.TrackingResponses.*;
import org.springframework.core.env.Environment;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.io.IOException;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.utils.Api.require;

@Service
@RequiredArgsConstructor
public class TrackingService {
    private record Waybill(String orderId, String carrier, String number) {}
    private final ConcurrentHashMap<Waybill, CompletableFuture<Express>> pending = new ConcurrentHashMap<>();
    private final Semaphore providerSlots = new Semaphore(8);
    private final Environment env;
    private final Kuaidi100Client client;
    private final OrderService orders;
    private final SessionService sessions;
    private final TrackingCacheMapper cache;
    private final DataStore db;
    private final ObjectMapper json;
    private String provider() { return env.getProperty("MALL_LOGISTICS_PROVIDER", "kuaidi100"); }

    public String mode() {
        if ("mock".equals(provider())) return sessions.development() ? "mock" : "disabled";
        return "kuaidi100".equals(provider()) && client.configured() ? "kuaidi100" : "unconfigured";
    }

    public TrackingVo tracking(Map<String, Object> user, String id) {
        Order order = orders.requireOrder(id, false);
        orders.access(user, order, false);
        OrderVo view = orders.view(order);
        if ("community".equals(view.carrierCode()) || List.of("water", "gift").contains(view.kind())
                && (view.trackingNo() == null || view.trackingNo().isBlank())) {
            return new Community("community_delivery", view.logisticsEvents(), view.status(), view.riderId());
        }
        if ("mock".equals(provider())) {
            require(sessions.development(), "MOCK_DISABLED", "生产环境禁止模拟物流", 403);
            return new Mock("sandbox/mock", true, "开发环境模拟物流：仅展示本订单系统履约事件，不代表承运商揽收或签收。",
                    view.trackingNo(), view.carrierCode(), view.status(), view.logisticsEvents(), now());
        }
        require("kuaidi100".equals(provider()), "LOGISTICS_NOT_CONFIGURED", "物流渠道未配置", 503);
        return cachedTracking(view);
    }

    private Express cachedTracking(OrderVo order) {
        require(order.trackingNo() != null && !order.trackingNo().isBlank()
                        && order.carrierCode() != null && !order.carrierCode().isBlank(),
                "TRACKING_PENDING", "商家尚未录入快递单号", 409);
        // Permission is checked per caller before any cache or in-flight result can be reused.
        Waybill key = new Waybill(order.id(), order.carrierCode(), order.trackingNo());
        CompletableFuture<Express> flight = new CompletableFuture<>();
        CompletableFuture<Express> owner = pending.putIfAbsent(key, flight);
        if (owner != null) return await(owner);
        try {
            Express result = load(order);
            flight.complete(result);
            return result;
        } catch (RuntimeException | Error ex) {
            flight.completeExceptionally(ex);
            throw ex;
        } finally {
            pending.remove(key, flight);
        }
    }

    private static Express await(CompletableFuture<Express> owner) {
        try {
            return owner.get(6, TimeUnit.SECONDS);
        } catch (InterruptedException ex) {
            Thread.currentThread().interrupt();
        } catch (ExecutionException ex) {
            if (ex.getCause() instanceof RuntimeException cause) throw cause;
        } catch (TimeoutException ex) {
            // A slow lookup must not pin all request threads or trigger a second paid request.
        }
        throw new Api.Error("LOGISTICS_BUSY", "物流查询繁忙，请稍后再查", 503);
    }

    private Express load(OrderVo order) {
        String value = env.getProperty("MALL_TRACKING_CACHE_SECONDS", "900").strip();
        int ttl = value.matches("[0-9]{1,5}") ? Math.min(86400, Integer.parseInt(value)) : 900;
        TrackingCache row = ttl == 0 ? null : cache.selectById(order.id());
        if (row != null && Objects.equals(row.getCarrierCode(), order.carrierCode())
                && Objects.equals(row.getTrackingNo(), order.trackingNo()) && row.getFetchedAt() != null
                && row.getFetchedAt() <= now() && row.getFetchedAt() > now() - ttl && row.getResponse() != null) {
            try {
                Express hit = json.readValue(row.getResponse(), Express.class);
                if (hit != null && "kuaidi100".equals(hit.source()) && !hit.simulated()
                        && order.trackingNo().equals(hit.trackingNo()) && order.carrierCode().equals(hit.carrierCode())
                        && hit.events() != null && !hit.events().isEmpty()) return hit.cacheHit();
            } catch (IOException invalidCache) {
                // Refresh malformed rows from older versions.
            }
        }
        require(providerSlots.tryAcquire(), "LOGISTICS_BUSY", "物流查询繁忙，请稍后再查", 503);
        Express result;
        try {
            result = client.query(order);
        } finally {
            providerSlots.release();
        }
        if (ttl > 0) {
            TrackingCache fresh = new TrackingCache();
            fresh.setOrderId(order.id());
            fresh.setCarrierCode(order.carrierCode());
            fresh.setTrackingNo(order.trackingNo());
            fresh.setResponse(db.encode(result));
            fresh.setFetchedAt(result.queriedAt());
            cache.upsert(fresh);
        }
        return result;
    }
}
