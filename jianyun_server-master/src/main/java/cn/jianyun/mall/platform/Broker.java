package cn.jianyun.mall.platform;

import cn.jianyun.mall.service.ProfitSharingService;
import io.micrometer.core.instrument.MeterRegistry;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.amqp.core.*;
import org.springframework.amqp.rabbit.annotation.RabbitListener;
import org.springframework.amqp.rabbit.connection.CorrelationData;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.beans.factory.annotation.*;
import org.springframework.boot.autoconfigure.condition.*;
import org.springframework.context.annotation.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import java.util.*;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import static cn.jianyun.mall.dao.DataStore.now;

@Configuration(proxyBeanMethods=false)
@ConditionalOnWebApplication
@ConditionalOnProperty(name="liyun.mq.enabled",havingValue="true")
public class Broker {
    static final String EXCHANGE="liyun.events.v1", QUEUE="liyun.order-work.v1", DEAD="liyun.order-dead.v1";
    private static final Logger LOG=LoggerFactory.getLogger(Broker.class);
    private final JdbcTemplate jdbc;
    private final RabbitTemplate rabbit;
    private final MeterRegistry meters;
    private final ProfitSharingService sharing;
    private final TransactionTemplate transaction;
    private final AtomicInteger queued=new AtomicInteger(), parked=new AtomicInteger();

    public Broker(JdbcTemplate jdbc,RabbitTemplate rabbit,MeterRegistry meters,ProfitSharingService sharing,
                  PlatformTransactionManager transactionManager) {
        this.jdbc=jdbc;this.rabbit=rabbit;this.meters=meters;this.sharing=sharing;
        this.transaction=new TransactionTemplate(transactionManager);
        meters.gauge("liyun.mq.backlog",queued);
        meters.gauge("liyun.mq.parked",parked);
    }
    @Bean
    Declarables orderTopology() {
        var topic=new TopicExchange(EXCHANGE,true,false);
        var dead=QueueBuilder.durable(DEAD).build();
        var queue=QueueBuilder.durable(QUEUE).deadLetterExchange("").deadLetterRoutingKey(DEAD).build();
        return new Declarables(topic,dead,queue,
            BindingBuilder.bind(queue).to(topic).with("order.*"),
            BindingBuilder.bind(queue).to(topic).with("payment.*"),
            BindingBuilder.bind(queue).to(topic).with("share.*"));
    }
    // A broker confirmation never marks the event as consumed. A lost callback or a crashed
    // listener is reclaimed once its lease expires, even after a process restart.
    @Scheduled(fixedDelayString="${liyun.mq.poll-ms:1500}",initialDelay=3000)
    public void dispatch() {
        long time=now();
        queued.set(jdbc.queryForObject("SELECT COUNT(*) FROM ly_event WHERE state IN ('waiting','inflight','processing')",Integer.class));
        parked.set(jdbc.queryForObject("SELECT COUNT(*) FROM ly_event WHERE state='parked'",Integer.class));
        var rows=jdbc.queryForList("""
            SELECT id,topic,attempts FROM ly_event
            WHERE state IN ('waiting','inflight','processing') AND next_at<=?
            ORDER BY next_at,id LIMIT 48
            """,time);
        for(var row:rows) {
            long id=((Number)row.get("id")).longValue();
            int attempts=((Number)row.get("attempts")).intValue()+1;
            if(jdbc.update("""
                UPDATE ly_event SET state='inflight',attempts=?,next_at=?
                WHERE id=? AND attempts=? AND next_at<=? AND state IN ('waiting','inflight','processing')
                """,attempts,now()+90,id,attempts-1,time)!=1) continue;
            String topic=row.get("topic").toString();
            var correlation=new CorrelationData(id+"-"+attempts);
            try {
                var message=MessageBuilder.withBody(Long.toString(id).getBytes(java.nio.charset.StandardCharsets.US_ASCII))
                        .setMessageId(Long.toString(id)).setContentType("text/plain")
                        .setDeliveryMode(MessageDeliveryMode.PERSISTENT).build();
                rabbit.send(EXCHANGE,topic,message,correlation);
                if(!correlation.getFuture().get(4,TimeUnit.SECONDS).isAck() || correlation.getReturned()!=null)
                    throw new IllegalStateException("Message not routed");
                meters.counter("liyun.mq.published","type",topic).increment();
            } catch(Exception ex) {
                if(ex instanceof InterruptedException) Thread.currentThread().interrupt();
                retry(id,attempts,"inflight",ex,false);
                break;
            }
        }
    }

    private void retry(long id,int attempts,String state,Exception error,boolean business) {
        long delay=Math.min(300L,1L<<Math.min(attempts,9));
        // Infrastructure outages must not discard a payment. Quarantine repeated business failures for review.
        String next=business && attempts>=12 ? "parked" : "waiting";
        int changed=jdbc.update("""
            UPDATE ly_event SET state=?,next_at=?,last_error=?
            WHERE id=? AND state=? AND attempts=?
            """,next,now()+delay,error.getClass().getSimpleName(),id,state,attempts);
        if(changed!=0) {
            meters.counter("liyun.mq.retry","phase",state).increment();
            LOG.warn("Event {} deferred ({})",id,error.getClass().getSimpleName());
        }
    }
    @RabbitListener(queues=QUEUE,concurrency="1-2")
    public void receive(Message message) {
        String text=new String(message.getBody(),java.nio.charset.StandardCharsets.US_ASCII);
        if(!text.matches("[1-9][0-9]{0,17}")) throw new IllegalArgumentException("Invalid event number");
        long id=Long.parseLong(text);
        if(jdbc.update("""
            UPDATE ly_event SET state='processing', next_at=?
            WHERE id=? AND state='inflight' AND topic=?
            """,now()+120,id,message.getMessageProperties().getReceivedRoutingKey())!=1) return;
        var row=jdbc.queryForMap("SELECT topic,order_id,attempts FROM ly_event WHERE id=?",id);
        String topic=(String)row.get("topic"),orderId=(String)row.get("order_id");
        int attempts=((Number)row.get("attempts")).intValue();
        try {
            if("share.queued".equals(topic)) {
                // External calls stay outside a SQL transaction. The existing sharing processor
                // reuses its provider reference, lease and terminal-state checks on redelivery.
                String status=sharing.process(orderId).status();
                if(!Set.of("paid","cancelled","review_required").contains(status))
                    throw new IllegalStateException("Sharing pending");
            }
            transaction.executeWithoutResult(tx->{
                if(jdbc.update("""
                    UPDATE ly_event SET state='done',received_at=?,last_error=NULL
                    WHERE id=? AND state='processing' AND attempts=?
                    """,now(),id,attempts)!=1) throw new IllegalStateException("Lease expired");
                if(jdbc.update("""
                    INSERT INTO ly_order_message(event_id,user_id,order_id,event_type,message,created_at)
                    SELECT ?,user_id,id,?,?,? FROM orders WHERE id=?
                    """,id,topic,Objects.requireNonNull(OrderEvents.MESSAGES.get(topic)),now(),orderId)!=1)
                    throw new IllegalStateException("Missing order");
            });
            meters.counter("liyun.mq.consumed","type",topic).increment();
        } catch(RuntimeException ex) {
            retry(id,attempts,"processing",ex,true);
        }
    }
}
