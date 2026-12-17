package cn.jianyun.mall.platform;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import java.util.*;
import static cn.jianyun.mall.dao.DataStore.now;

/** Only opaque event IDs leave MySQL. Business decisions are always read from the database. */
@Service
public class OrderEvents {
    public static final Map<String,String> MESSAGES=Map.of(
        "order.created","订单已提交",
        "order.cancelled","订单已取消，库存已释放",
        "payment.confirmed","付款已确认",
        "payment.late","订单已取消，迟到的付款已转退款处理",
        "share.queued","订单已结算，分账任务已受理"
    );
    private final JdbcTemplate db;
    private final boolean enabled;
    public OrderEvents(JdbcTemplate db, @Value("${liyun.mq.enabled:false}") boolean enabled) {
        this.db=db;
        this.enabled=enabled;
    }
    public void emit(String topic, Object id) {
        if(!enabled) return;
        if(!MESSAGES.containsKey(topic) || id==null || !TransactionSynchronizationManager.isActualTransactionActive())
            throw new IllegalStateException("Order event must be written inside a business transaction");
        db.update("""
            INSERT INTO ly_event(topic,order_id,next_at,created_at) VALUES(?,?,?,?)
            ON DUPLICATE KEY UPDATE id=id
            """,topic,id,now(),now());
    }
    public List<Map<String,Object>> inbox(String userId) {
        return db.queryForList("""
            SELECT m.event_id,m.event_type,m.order_id,o.number,m.message,m.created_at
            FROM ly_order_message m JOIN orders o ON o.id=m.order_id AND o.user_id=m.user_id
            WHERE m.user_id=? ORDER BY m.event_id DESC LIMIT 30
            """,userId);
    }
}
