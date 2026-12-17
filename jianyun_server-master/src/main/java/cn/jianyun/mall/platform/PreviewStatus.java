package cn.jianyun.mall.platform;

import cn.jianyun.mall.request.CatalogQuery;
import io.micrometer.core.instrument.MeterRegistry;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.boot.autoconfigure.condition.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.util.concurrent.atomic.AtomicInteger;

/** Only checks the seeded objects. Never changes orders or calls an external provider. */
@Component
@ConditionalOnWebApplication
@ConditionalOnProperty(name="liyun.preview.enabled",havingValue="true")
public class PreviewStatus {
    private static final Logger LOG=LoggerFactory.getLogger(PreviewStatus.class);
    private final ObjectProvider<CatalogIndex> index;
    private final JdbcTemplate jdbc;
    private final AtomicInteger ready=new AtomicInteger();
    private String previous="";

    public PreviewStatus(ObjectProvider<CatalogIndex> index,JdbcTemplate jdbc,MeterRegistry meters) {
        this.index=index;this.jdbc=jdbc;
        meters.gauge("liyun.preview.ready",ready);
    }
    @Scheduled(initialDelay=12000,fixedDelay=20000)
    public void verify() {
        try {
            var marker=jdbc.queryForMap("SELECT sample_order,sample_form FROM ly_preview_marker WHERE id=1");
            if(marker.get("sample_order")==null) return;
            var order=marker.get("sample_order");
            long messages=jdbc.queryForObject("""
                SELECT COUNT(*) FROM ly_event e JOIN ly_order_message m ON m.event_id=e.id
                WHERE e.order_id=? AND e.state='done' AND e.topic IN ('order.created','payment.confirmed','share.queued')
                """,Long.class,order);
            boolean paid=jdbc.queryForObject("""
                SELECT COUNT(*) FROM profitsharing_orders WHERE order_id=? AND status='paid' AND mode='mock'
                """,Integer.class,order)==1;
            boolean approved=jdbc.queryForObject("""
                SELECT COUNT(*) FROM ly_flow_binding b JOIN ACT_HI_PROCINST p ON b.process_id=p.PROC_INST_ID_
                  JOIN work_applications a ON b.application_id=a.id
                WHERE b.application_id=? AND a.status=2 AND p.END_TIME_ IS NOT NULL
                """,Integer.class,marker.get("sample_form"))==1;
            var es=index.getIfAvailable();
            long hits=es==null?-1:es.find(new CatalogQuery("","","莓茶",1,5)).map(CatalogIndex.Page::total).orElse(-1L);
            String message="goodsHits="+hits+" messages="+messages+" mockSharing="+paid+" flowable="+approved;
            if(!message.equals(previous)){
                LOG.info("Preview status: {}",message);
                previous=message;
            }
            ready.set(messages==3 && paid && approved && hits>=1?1:0);
        } catch(RuntimeException e){
            ready.set(0);
            LOG.warn("Preview status pending ({})",e.getClass().getSimpleName());
        }
    }
}
