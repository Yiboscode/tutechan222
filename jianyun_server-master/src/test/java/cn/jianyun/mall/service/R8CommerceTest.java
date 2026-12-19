package cn.jianyun.mall.service;

import cn.jianyun.mall.model.Order;
import cn.jianyun.mall.request.PaperTicketRequests;
import cn.jianyun.mall.utils.Api;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

import static cn.jianyun.mall.utils.Api.map;
import static org.assertj.core.api.Assertions.*;

class R8CommerceTest {
    @Test void refundUsesRedemptionsAndHonorsThePaidAmount() {
        var lines = List.of(map("quantity",10,"price_cents",1000));
        assertThat(OrderService.ticketRefund(lines,10000,3)).isEqualTo(7000);
        assertThat(OrderService.ticketRefund(lines,10000,0)).isEqualTo(10000);
        assertThat(OrderService.ticketRefund(lines,10000,10)).isZero();
        assertThat(OrderService.ticketRefund(lines,5000,3)).isEqualTo(5000);
        assertThatThrownBy(() -> OrderService.ticketRefund(lines,10000,11)).isInstanceOf(Api.Error.class);
    }

    @Test void communityAndCourierHaveSeparateCompletionConditions() {
        Order order = new Order();
        order.setStatus("shipped");
        for (String kind : List.of("water","gift","goods","ticket")) {
            order.setKind(kind);
            order.setCarrierCode("sf");
            order.setTrackingNo("QA123456");
            assertThat(OrderService.shippedByCourier(order)).isEqualTo(!"ticket".equals(kind));
            order.setCarrierCode("community");
            assertThat(OrderService.shippedByCourier(order)).isFalse();
            order.setCarrierCode("sf");
            order.setTrackingNo(null);
            assertThat(OrderService.shippedByCourier(order)).isFalse();
        }
    }

    @Test void reportDatesUseUtcPlusEightAndExplicitOffsetsArePreserved() {
        var natural = ReportingService.range("2026-12-18","2026-12-18");
        var utc = ReportingService.range("2026-12-17T16:00:00Z","2026-12-18T16:00:00Z");
        assertThat(natural).isEqualTo(utc);
        assertThat(natural.upper()-natural.lower()).isEqualTo(86400);
        var seconds = ReportingService.range("2026-12-18 00:00:00","2026-12-18T00:00:01+08:00");
        assertThat(seconds.upper()-seconds.lower()).isEqualTo(1);
        assertThatThrownBy(() -> ReportingService.range("2026-12-18","2026-12-17")).isInstanceOf(Api.Error.class);
    }

    @Test void issuanceRequiresStableRequestKey() {
        var fields = new ObjectMapper().createObjectNode();
        var batch = new PaperTicketRequests.Batch(fields);
        assertThatThrownBy(batch::idempotencyKey).isInstanceOf(Api.Error.class);
        fields.put("idempotency_key","paper-key-01");
        assertThat(batch.idempotencyKey()).isEqualTo("paper-key-01");
    }

    @Test void applicationUsesTextRegistrationAndRejectsAdditionalStatus() {
        Map<String,Object> fields = map("name","测试商家","registration_no","01abc0000000000001",
                "legal_name","模拟人","phone","10000000001","city_id","city","address","测试地址",
                "license_id","synthetic","idempotency_key","sample-only");
        assertThat(MerchantApplicationService.form(fields,false)).containsEntry("registration_no","01ABC0000000000001");
        fields.put("status","approved");
        assertThatThrownBy(() -> MerchantApplicationService.form(fields,false)).isInstanceOf(Api.Error.class);
        fields.remove("status");
        fields.put("registration_no",100000000000000000L);
        assertThatThrownBy(() -> MerchantApplicationService.form(fields,false)).isInstanceOf(Api.Error.class);
    }
}
