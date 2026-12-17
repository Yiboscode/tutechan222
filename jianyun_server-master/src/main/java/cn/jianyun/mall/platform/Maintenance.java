package cn.jianyun.mall.platform;

import cn.jianyun.mall.service.OrderService;
import cn.jianyun.mall.service.ProfitSharingService;
import cn.jianyun.mall.service.RefundOutboxService;
import cn.jianyun.mall.service.PaymentReconciliation;
import io.micrometer.core.instrument.MeterRegistry;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.util.concurrent.atomic.AtomicLong;
import java.util.function.BooleanSupplier;
import static cn.jianyun.mall.dao.DataStore.now;

/** One scheduling replica per installation. Provider work uses the existing outbox and leases. */
@Component
@ConditionalOnWebApplication
@ConditionalOnProperty(name="liyun.maintenance.enabled",havingValue="true")
public class Maintenance {
    private static final Logger LOG=LoggerFactory.getLogger(Maintenance.class);
    private final OrderService orders;
    private final PaymentReconciliation payments;
    private final RefundOutboxService refunds;
    private final ProfitSharingService sharing;
    private final MeterRegistry meters;
    private final JdbcTemplate jdbc;
    private final boolean broker;
    private final AtomicLong running=new AtomicLong(), review=new AtomicLong(), oldest=new AtomicLong(), lastOk=new AtomicLong();

    public Maintenance(OrderService orders,PaymentReconciliation payments,RefundOutboxService refunds,
                       ProfitSharingService sharing,MeterRegistry meters,JdbcTemplate jdbc,
                       @Value("${liyun.mq.enabled:false}") boolean broker) {
        this.orders=orders;this.payments=payments;this.refunds=refunds;this.sharing=sharing;
        this.meters=meters;this.jdbc=jdbc;this.broker=broker;
        meters.gauge("liyun.approvals.running", running);
        meters.gauge("liyun.sharing.review",review);
        meters.gauge("liyun.mq.oldest.seconds",oldest);
        meters.gauge("liyun.maintenance.success.timestamp",lastOk);
    }

    private boolean attempt(String operation, BooleanSupplier task) {
        try {
            if(task.getAsBoolean()) return true;
        } catch (RuntimeException e) {
            LOG.warn("Maintenance deferred: {} ({})",operation,e.getClass().getSimpleName());
        }
        meters.counter("liyun.maintenance.failures","job",operation).increment();
        return false;
    }

    @Scheduled(initialDelay=15000,fixedDelayString="${liyun.maintenance.interval-ms:45000}")
    public void cycle() {
        boolean ok=attempt("expire",()->{orders.expirePending();return true;});
        ok &= attempt("payment",()->payments.reconcile().errors().isEmpty());
        ok &= attempt("refund",()->refunds.process(20).errors().isEmpty());
        if(!broker) ok &= attempt("sharing",()->sharing.processPending().errors().isEmpty());
        ok &= attempt("metrics",()->{
            running.set(jdbc.queryForObject("SELECT COUNT(*) FROM work_applications WHERE status=1",Long.class));
            review.set(jdbc.queryForObject("SELECT COUNT(*) FROM profitsharing_orders WHERE status='review_required'",Long.class));
            Long created=jdbc.queryForObject("SELECT MIN(created_at) FROM ly_event WHERE state IN ('waiting','inflight','processing')",Long.class);
            oldest.set(created==null?0:Math.max(0,now()-created));
            return true;
        });
        if(ok) lastOk.set(now());
    }
}
