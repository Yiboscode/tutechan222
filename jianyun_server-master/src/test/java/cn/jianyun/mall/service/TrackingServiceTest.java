package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.TrackingCacheMapper;
import cn.jianyun.mall.model.Order;
import cn.jianyun.mall.model.TrackingCache;
import cn.jianyun.mall.utils.Api;
import cn.jianyun.mall.vo.OrderAddressVo;
import cn.jianyun.mall.vo.OrderVo;
import cn.jianyun.mall.vo.TrackingResponses.*;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.mock.env.MockEnvironment;

import java.io.ByteArrayOutputStream;
import java.net.URLDecoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class TrackingServiceTest {
    private final ObjectMapper json = new ObjectMapper();
    private final OrderService orders = mock(OrderService.class);
    private final Order order = new Order();
    private final OrderVo view = mock(OrderVo.class);
    private final TrackingCacheMapper mapper = mock(TrackingCacheMapper.class);
    private final Kuaidi100Client client = mock(Kuaidi100Client.class);
    private final MockEnvironment env = new MockEnvironment().withProperty("MALL_LOGISTICS_PROVIDER", "kuaidi100");
    private final SessionService sessions = mock(SessionService.class);
    private final AtomicReference<TrackingCache> saved = new AtomicReference<>();
    private final Map<String, Object> user = Map.of("id", "buyer");
    private TrackingService service;
    private Express reply;
    private static final String VALID = """
        {"status":"200","nu":"QA001","com":"yunda","state":"3","data":[{"time":"2026-01-01",
          "context":"包裹已签收","areaName":"张家界","statusCode":"301","futureField":"ignored"}]}
        """;

    @BeforeEach void setup() throws Exception {
        when(orders.requireOrder("o", false)).thenReturn(order);
        when(orders.view(order)).thenReturn(view);
        when(view.id()).thenReturn("o");
        when(view.kind()).thenReturn("goods");
        when(view.carrierCode()).thenReturn("yunda");
        when(view.trackingNo()).thenReturn("QA001");
        when(view.address()).thenReturn(new OrderAddressVo.Full(null,null,null,"10000004321",null,null,null,
                null,null,null,null,null));
        when(mapper.selectById("o")).thenAnswer(inv -> saved.get());
        when(mapper.upsert(any())).thenAnswer(inv -> { saved.set(inv.getArgument(0)); return 1; });
        DataStore db = mock(DataStore.class);
        when(db.encode(any())).thenAnswer(inv -> json.writeValueAsString(inv.getArgument(0)));
        service = new TrackingService(env, client, orders, sessions, mapper, db, json);
        reply = new Express("kuaidi100", false, "QA001", "yunda", "3",
                List.of(json.treeToValue(json.readTree(VALID).get("data").get(0), ExpressEvent.class)), DataStore.now(), null);
    }

    @Test void simultaneousBuyersShareOneLookupAndPermissionsAreCheckedOnEveryRead() throws Exception {
        ExecutorService pool = Executors.newFixedThreadPool(32);
        CyclicBarrier start = new CyclicBarrier(32);
        CountDownLatch release = new CountDownLatch(1);
        when(client.query(view)).thenAnswer(inv -> { assertTrue(release.await(4, TimeUnit.SECONDS)); return reply; });
        try {
            List<Future<Express>> jobs = new ArrayList<>();
            for (int i = 0; i < 32; i++) jobs.add(pool.submit(() -> {
                start.await(5, TimeUnit.SECONDS);
                return (Express) service.tracking(user, "o");
            }));
            verify(orders, timeout(4500).times(32)).access(user, order, false);
            release.countDown();
            for (var job : jobs) assertEquals("张家界", job.get(6, TimeUnit.SECONDS).events().get(0).areaName());
            assertEquals(true, ((Express) service.tracking(user, "o")).cached());
            Map<String,Object> denied = Map.of("id", "other");
            doThrow(new Api.Error("FORBIDDEN","拒绝",403)).when(orders).access(denied, order, false);
            assertEquals(403, assertThrows(Api.Error.class, () -> service.tracking(denied, "o")).status());
            verify(client).query(view);
            verify(mapper).upsert(any());
        } finally {
            release.countDown();
            pool.shutdownNow();
        }
    }

    @Test void failedLookupsAreRemovedAndOnlyFreshMatchingResultsAreUsed() {
        when(client.query(view)).thenThrow(new Api.Error("LOGISTICS_NETWORK","测试",502)).thenReturn(reply);
        assertThrows(Api.Error.class, () -> service.tracking(user, "o"));
        assertNull(saved.get());
        service.tracking(user, "o");
        saved.get().setFetchedAt(DataStore.now()-901);
        service.tracking(user, "o");
        saved.get().setTrackingNo("another");
        service.tracking(user, "o");
        saved.get().setResponse("{");
        service.tracking(user, "o");
        env.setProperty("MALL_TRACKING_CACHE_SECONDS", "0");
        service.tracking(user, "o");
        verify(client, times(6)).query(view);
        verify(mapper, times(4)).upsert(any());
    }

    @Test void waterWithARealWaybillUsesTheExpressPath() {
        when(view.kind()).thenReturn("water");
        when(client.query(view)).thenReturn(reply);
        assertInstanceOf(Express.class, service.tracking(user, "o"));
        verify(client).query(view);
    }

    @Test void noOrderNumberOrLocalFulfilmentNeverCallsProvider() {
        when(view.trackingNo()).thenReturn(" ");
        assertEquals("TRACKING_PENDING", assertThrows(Api.Error.class, () -> service.tracking(user, "o")).code());
        when(view.kind()).thenReturn("water");
        assertInstanceOf(Community.class, service.tracking(user, "o"));
        when(view.kind()).thenReturn("goods");
        env.setProperty("MALL_LOGISTICS_PROVIDER", "mock");
        assertEquals("MOCK_DISABLED", assertThrows(Api.Error.class, () -> service.tracking(user, "o")).code());
        when(sessions.development()).thenReturn(true);
        assertInstanceOf(Mock.class, service.tracking(user, "o"));
        verifyNoInteractions(client, mapper);
    }

    private static String formBody(HttpRequest req) throws Exception {
        var buffer = new ByteArrayOutputStream();
        var complete = new CompletableFuture<String>();
        req.bodyPublisher().orElseThrow().subscribe(new Flow.Subscriber<>() {
            public void onSubscribe(Flow.Subscription sub) { sub.request(Long.MAX_VALUE); }
            public void onNext(ByteBuffer bytes) { while (bytes.hasRemaining()) buffer.write(bytes.get()); }
            public void onError(Throwable ex) { complete.completeExceptionally(ex); }
            public void onComplete() { complete.complete(buffer.toString(StandardCharsets.UTF_8)); }
        });
        return complete.get(2, TimeUnit.SECONDS);
    }

    @Test @SuppressWarnings("unchecked") void verifiesFormSignaturePhoneSuffixCarrierAndResponseWithoutNetwork() throws Exception {
        HttpClient transport = mock(HttpClient.class);
        HttpResponse<String> response = mock(HttpResponse.class);
        when(transport.send(any(), any(HttpResponse.BodyHandler.class))).thenReturn(response);
        Kuaidi100Client adapter = new Kuaidi100Client(env, json, transport);
        assertEquals("LOGISTICS_NOT_CONFIGURED", assertThrows(Api.Error.class, () -> adapter.query(view)).code());
        verifyNoInteractions(transport);
        env.setProperty("KUAIDI100_CUSTOMER","qa-customer");
        env.setProperty("KUAIDI100_KEY","qa-only");
        when(response.statusCode()).thenReturn(200);
        when(response.body()).thenReturn(VALID, VALID.replace("QA001","QA002"), VALID.replace("yunda","shunfeng"),
                "{\"returnCode\":\"601\"}","{}", "{", "{\"status\":200,\"com\":\"yunda\",\"nu\":\"QA001\",\"data\":[]}");
        assertEquals("301", adapter.query(view).events().get(0).statusCode());
        var request = org.mockito.ArgumentCaptor.forClass(HttpRequest.class);
        verify(transport).send(request.capture(), any(HttpResponse.BodyHandler.class));
        assertEquals("https://poll.kuaidi100.com/poll/query.do", request.getValue().uri().toString());
        var fields = new HashMap<String,String>();
        for (String pair : formBody(request.getValue()).split("&")) {
            String[] parts = pair.split("=", 2);
            fields.put(parts[0], URLDecoder.decode(parts[1], StandardCharsets.UTF_8));
        }
        String payload = fields.get("param");
        assertEquals("4321", json.readTree(payload).get("phone").asText());
        assertFalse(payload.contains("10000004321"));
        assertEquals("qa-customer", fields.get("customer"));
        assertEquals(HexFormat.of().withUpperCase().formatHex(MessageDigest.getInstance("MD5")
                .digest((payload + "qa-onlyqa-customer").getBytes(StandardCharsets.UTF_8))), fields.get("sign"));
        for (String code : List.of("LOGISTICS_MISMATCH","LOGISTICS_MISMATCH","LOGISTICS_PROVIDER",
                                   "LOGISTICS_PROVIDER","LOGISTICS_NETWORK","TRACKING_PENDING"))
            assertEquals(code, assertThrows(Api.Error.class, () -> adapter.query(view)).code());
    }
}
