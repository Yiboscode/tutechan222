package cn.jianyun.mall.work;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.DeliveryMapper;
import cn.jianyun.mall.model.Order;
import cn.jianyun.mall.service.OrderService;
import cn.jianyun.mall.work.WorkPolicy.Staff;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.*;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.dao.DataStore.uid;
import static cn.jianyun.mall.utils.Api.*;
import static cn.jianyun.mall.work.DeliveryPolicy.*;

/** All on-road mutations take the same order row lock as legacy delivery and refund operations. */
@Service
@RequiredArgsConstructor
public class MobileDelivery {
    private final JdbcTemplate jdbc;
    private final DataStore db;
    private final DeliveryMapper delivery;
    private final WorkDirectory directory;
    private final OrderService orders;
    private final WorkAttachments attachments;

    @Value("${mall.delivery-checkin-meters:500}")
    private int radius;

    private static boolean supervisor(Staff staff) { return staff.duties().contains("dispatcher"); }
    private static boolean warehouse(Staff staff) { return staff.duties().contains("warehouse"); }

    public List<Map<String,Object>> riders(Map<String,Object> user) {
        Staff member = directory.staff(user);
        require(supervisor(member),"FORBIDDEN","仅调度人员可查看同城运力",403);
        return jdbc.queryForList("""
                SELECT u.id,u.name,(SELECT COUNT(*) FROM orders o WHERE o.rider_id=u.id AND o.status='delivering') active_count
                FROM users u WHERE u.city_id=? AND u.role='rider' AND u.active=1 ORDER BY active_count,u.id
                """,member.city());
    }

    private static final String TASK_FROM = """
              FROM orders o JOIN stores s ON s.id=o.store_id AND s.city_id=o.city_id
              JOIN communities c ON c.id=s.community_id AND c.city_id=s.city_id
              JOIN cities city ON city.id=s.city_id
              LEFT JOIN users u ON u.id=o.rider_id
              LEFT JOIN delivery_proofs p ON p.order_id=o.id AND p.rider_id=o.rider_id
             WHERE o.city_id=? AND o.carrier_code='community'
               AND (o.rider_id IS NOT NULL OR (s.active=1 AND c.active=1 AND city.active=1 AND
                    s.community_id=JSON_UNQUOTE(JSON_EXTRACT(o.address,'$.community_id'))))
               AND
            """;
    private static final String POOL = "o.rider_id IS NULL AND o.status='shipped'";
    private static final String MINE = "o.rider_id=? AND o.status='delivering'";
    private static final String STATION = "o.status IN ('shipped','delivering')";
    private static final String LOADING = "o.status='delivering' AND COALESCE(p.phase,'accepted')='accepted' AND p.exception_note IS NULL";
    private static final String PAUSED = "p.exception_note IS NOT NULL";

    Map<String,Object> today(Staff staff, long start, long end) {
        return jdbc.queryForMap("""
            SELECT COUNT(*) delivered_today,COALESCE(SUM(p.returned_buckets),0) returned_today
            FROM delivery_proofs p JOIN orders o ON o.id=p.order_id AND o.rider_id=p.rider_id
            WHERE p.rider_id=? AND o.city_id=? AND p.phase='signed' AND p.updated_at>=? AND p.updated_at<?
            """,staff.id(),staff.city(),start,end);
    }

    Map<String,Object> summary(Staff staff, boolean rider) {
        if (staff.city()==null || !(rider || supervisor(staff) || warehouse(staff))) return Map.of();
        String tally = """
            SELECT COUNT(CASE WHEN %s THEN 1 END) available_count,
                   COUNT(CASE WHEN %s THEN 1 END) own_count,
                   COUNT(CASE WHEN %s THEN 1 END) loading_count,
                   COUNT(CASE WHEN %s THEN 1 END) paused_count
            """.formatted(POOL, MINE, LOADING, PAUSED);
        // A rider never needs to count another rider's assignments.
        boolean station = supervisor(staff) || warehouse(staff);
        var row = station ? jdbc.queryForMap(tally+TASK_FROM+STATION,staff.id(),staff.city())
                : jdbc.queryForMap(tally+TASK_FROM+"("+POOL+" OR "+MINE+")",staff.id(),staff.city(),staff.id());
        var counts = new LinkedHashMap<String,Object>();
        if (rider) {
            counts.put("pool",row.get("available_count"));
            counts.put("mine",row.get("own_count"));
        }
        if (supervisor(staff)) {
            counts.put("assign",row.get("available_count"));
            counts.put("paused",row.get("paused_count"));
        }
        if (warehouse(staff)) counts.put("load",row.get("loading_count"));
        return counts;
    }

    public List<Map<String,Object>> tasks(Map<String,Object> user,String tab,String filter,int page,int size,String orderId) {
        pagination(page,size,100000);
        Staff staff = directory.staff(user);
        boolean rider = "rider".equals(user.get("role"));
        boolean station = "station".equals(tab);
        require(staff.city()!=null && (station ? supervisor(staff) || warehouse(staff) : rider),
                "FORBIDDEN","请使用有权限的同城岗位账号",403);
        List<Object> args = new ArrayList<>(List.of(staff.city()));
        String scope = switch(tab) {
            case "pool" -> POOL;
            case "mine" -> MINE;
            case "done" -> "o.rider_id=? AND o.status IN ('delivered','completed')";
            case "station" -> STATION;
            default -> throw new cn.jianyun.mall.utils.Api.Error("TAB","任务筛选无效",400);
        };
        if (!"all".equals(filter)) {
            require(station,"FILTER","仅调度仓储可使用任务筛选");
            scope += " AND " + switch (filter) {
                case "pool" -> POOL;
                case "accepted" -> LOADING;
                case "paused" -> PAUSED;
                default -> throw new cn.jianyun.mall.utils.Api.Error("FILTER","任务筛选无效",400);
            };
        }
        if (tab.equals("mine") || tab.equals("done")) args.add(staff.id());
        if (!orderId.isBlank()) {
            require("mine".equals(tab) && orderId.length()<=96,"FILTER","只能定位本人配送中的订单");
            scope += " AND o.id=?";
            args.add(orderId);
        }
        args.add(size);
        args.add((long)(page-1)*size);
        var rows = jdbc.queryForList("""
            SELECT o.id,o.number,o.kind,o.items,o.address,o.status,o.created_at,s.name store,c.name community,
                   u.name rider_name,p.phase,p.loaded_units,p.departed_at,p.checked_at,p.distance_m,p.returned_buckets,
                   p.exception_note,COALESCE(p.version,0) version
            """ + TASK_FROM + scope + " ORDER BY (p.exception_note IS NOT NULL) DESC,o.created_at DESC,o.id LIMIT ? OFFSET ?",args.toArray());
        for (var row : rows) {
            var items = db.decode(row.get("items").toString());
            row.put("items",items);
            row.put("units",units(items));
            Object address = row.remove("address");
            if (tab.equals("mine")) {
                var full = db.object(address.toString());
                var contact = map();
                for (String field : List.of("name","phone","detail","latitude","longitude","coord_system")) {
                    contact.put(field,full.get(field));
                }
                row.put("address",contact);
            }
            if (row.get("phase")==null) row.put("phase",switch (row.get("status").toString()) {
                case "shipped" -> "pool";
                case "delivering" -> "accepted";
                default -> "signed";
            });
        }
        return rows;
    }

    private void event(String id,String actor,String action,String description) {
        delivery.insertDeliveryEvent(uid("de_"),id,actor,action,description,now());
        db.audit(actor,"delivery."+action,"order",id,Map.of());
    }

    @Transactional
    public Map<String,Object> act(Map<String,Object> user,String id,Map<String,Object> input) {
        boolean rider = "rider".equals(user.get("role"));
        if (!rider) {
            var staff = directory.staff(user);
            require(supervisor(staff) || warehouse(staff),"FORBIDDEN","该账号没有配送权限",403);
        }
        String action = string(input,"action",1,20);
        Order order = orders.requireOrder(id,true);
        var member = directory.lockStaff(user,false);
        String actor = member.id();
        boolean supervisor = supervisor(member);
        require(rider || supervisor || warehouse(member),"FORBIDDEN","该账号没有配送权限",403);
        require(order.getCityId().equals(member.city()),"CITY_SCOPE","只能处理同城任务",403);
        require("community".equals(order.getCarrierCode()),"TASK_KIND","该订单不属于社区配送",409);
        if (action.equals("accept") || action.equals("assign")) {
            boolean assign = action.equals("assign");
            if (assign) allowed(input,"action","rider_id");
            else allowed(input,"action");
            require(assign ? supervisor : rider,"FORBIDDEN","当前岗位不可分派或接取任务",403);
            String target = assign ? string(input,"rider_id",1,96) : actor;
            require(!jdbc.queryForList("SELECT id FROM users WHERE id=? AND role='rider' AND city_id=? AND active=1 FOR SHARE",
                    target,member.city()).isEmpty(),"RIDER","请选择同城在岗骑手",403);
            orders.communityStore(order);
            require(delivery.acceptTask(target,id)==1,"TASK_TAKEN","任务已被接取或暂不可用",409);
            if (delivery.reopenReleasedTask(target,id,now())==0) {
                jdbc.update("""
                    INSERT INTO delivery_proofs(order_id,rider_id,phase,version,updated_at) VALUES(?,?,'accepted',1,?)
                    """,id,target,now());
            }
            event(id,actor,assign ? "assigned" : "accepted",assign ? "调度已安排配送员" : "配送员已接单");
            return map("id",id,"phase","accepted");
        }
        boolean owner = rider && actor.equals(order.getRiderId());
        boolean canLoad = warehouse(member) && action.equals("load");
        boolean canHandle = supervisor && Set.of("resume","release").contains(action);
        require(owner || canLoad || canHandle,"FORBIDDEN","仅可处理本人负责的任务",403);
        require("delivering".equals(order.getStatus()) && order.getRiderId()!=null,"ORDER_STATE","订单不在配送中",409);
        // Adopt an in-progress task accepted through an older client on its first mobile action.
        jdbc.update("""
                INSERT INTO delivery_proofs(order_id,rider_id,phase,version,updated_at) VALUES(?,?,'accepted',0,?)
                ON DUPLICATE KEY UPDATE order_id=order_id
                """,id,order.getRiderId(),now());
        var proof = jdbc.queryForMap("SELECT * FROM delivery_proofs WHERE order_id=? FOR UPDATE",id);
        require(order.getRiderId().equals(proof.get("rider_id")),"STALE","配送人员已变化",409);
        long version = integer(input,"version",0,Integer.MAX_VALUE-1);
        require(number(proof.get("version"))==version,"STALE","任务已更新，请刷新",409);
        String phase = proof.get("phase").toString();
        boolean paused = proof.get("exception_note")!=null;
        require(!paused || Set.of("resume","release").contains(action),"PAUSED","请先处理配送异常",409);
        String next = phase;
        String message;
        switch(action) {
            case "load" -> {
                allowed(input,"action","version","units");
                at(phase,"accepted");
                var count = integer(input,"units",1,1_000_000);
                require(count==units(db.decode(order.getItems())),"COUNT","装车数量与订单不一致",409);
                jdbc.update("UPDATE delivery_proofs SET loaded_units=? WHERE order_id=?",count,id);
                next="loaded";
                message="已核对出库并装车";
            }
            case "depart" -> {
                allowed(input,"action","version");
                at(phase,"loaded");
                jdbc.update("UPDATE delivery_proofs SET departed_at=? WHERE order_id=?",now(),id);
                next="departed";
                message="配送员已出发";
            }
            case "checkin" -> {
                allowed(input,"action","version","latitude","longitude","coord_system");
                at(phase,"departed");
                Integer meters = distance(db.object(order.getAddress()),input,radius);
                jdbc.update("UPDATE delivery_proofs SET latitude=?,longitude=?,coord_system=?,checked_at=?,distance_m=? WHERE order_id=?",
                        input.get("latitude"),input.get("longitude"),input.get("coord_system"),now(),meters,id);
                next="checked";
                message=meters==null ? "已签到，地址无可比坐标" : "已到达收货点附近";
            }
            case "sign" -> {
                allowed(input,"action","version","receipt","returned_buckets","photo_id","signature_id");
                at(phase,"checked");
                String receipt = string(input,"receipt",1,120);
                long count = integer(input,"returned_buckets",0,"goods".equals(order.getKind()) ? 0 : 999);
                attachments.delivery(actor,id,WorkPolicy.materialId(input,"photo_id"),WorkPolicy.materialId(input,"signature_id"));
                jdbc.update("UPDATE delivery_proofs SET receipt=?,returned_buckets=? WHERE order_id=?",receipt,count,id);
                next="signed";
                message="已签收，等待用户确认收货";
            }
            case "issue" -> {
                allowed(input,"action","version","note");
                String reason = string(input,"note",1,300);
                jdbc.update("UPDATE delivery_proofs SET exception_note=? WHERE order_id=?",reason,id);
                message="配送员已上报异常，暂停配送";
            }
            case "resume" -> {
                allowed(input,"action","version");
                require(paused,"STEP","没有待处理的异常",409);
                jdbc.update("UPDATE delivery_proofs SET exception_note=NULL WHERE order_id=?",id);
                message="配送异常已处理，继续配送";
            }
            case "release" -> {
                allowed(input,"action","version","note");
                require(phase.equals("accepted") || supervisor && paused,"STEP","装车后请先上报异常并交由调度处理",409);
                string(input,"note",1,300);
                require(jdbc.update("UPDATE orders SET rider_id=NULL,status='shipped' WHERE id=? AND rider_id=? AND status='delivering'",
                        id,order.getRiderId())==1,"STALE","任务已更新",409);
                jdbc.update("UPDATE delivery_proofs SET exception_note=NULL WHERE order_id=?",id);
                next="released";
                message="任务已退回，等待重新安排";
            }
            default -> throw new cn.jianyun.mall.utils.Api.Error("ACTION","不支持的配送操作",400);
        }
        require(jdbc.update("UPDATE delivery_proofs SET phase=?,version=version+1,updated_at=? WHERE order_id=? AND version=?",
                next,now(),id,version)==1,"STALE","请刷新任务",409);
        if ("signed".equals(next)) require(delivery.markDelivered(id)==1,"STALE","配送状态已变化",409);
        event(id,actor,"signed".equals(next) ? "delivered" : action,message);
        if (input.containsKey("note")) db.audit(actor,"delivery.reason","order",id,map("note",input.get("note"),"action",action));
        return map("id",id,"phase",next,"version",version+1);
    }
}
