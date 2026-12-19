package cn.jianyun.mall.work;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.service.OrderService;
import cn.jianyun.mall.work.WorkPolicy.Plan;
import cn.jianyun.mall.work.WorkPolicy.Staff;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.support.TransactionTemplate;

import java.time.LocalDate;
import java.time.YearMonth;
import java.time.ZoneId;
import java.util.*;
import java.util.function.Function;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.dao.DataStore.uid;
import static cn.jianyun.mall.utils.Api.*;
import static cn.jianyun.mall.work.WorkPolicy.*;

/** One locked application row per transition, one audit event per version. */
@Service
@RequiredArgsConstructor
public class WorkService {
    private static final String SELECT = """
            SELECT a.*,u.name applicant FROM work_applications a JOIN users u ON u.id=a.applicant_id
            """;
    private final JdbcTemplate jdbc;
    private final TransactionTemplate transactions;
    private final DataStore db;
    private final WorkDirectory directory;
    private final OrderService orders;
    private final MobileDelivery delivery;
    private final WorkAttachments attachments;
    private final FlowRoutes flows;
    private static final String PENDING = """
            a.applicant_id<>? AND a.status=1 AND a.stage IN
            (SELECT duty FROM JSON_TABLE(?, '$[*]' COLUMNS (duty VARCHAR(32) PATH '$')) roleset)
            AND (a.stage<>'manager' OR a.department=?)
            """;
    private static final String REVISION = "a.applicant_id=? AND a.status=1 AND a.stage='revision'";

    private List<String> reviewRoles(Staff staff) {
        return REVIEW.stream().filter(staff::holdsStage).toList();
    }

    // Only categorical counts leave this query. The caller supplies neither scope nor dates.
    private Map<String,Object> departmentReport(Staff staff) {
        var zone = ZoneId.of("Asia/Shanghai");
        var month = YearMonth.now(zone);
        long start = month.atDay(1).atStartOfDay(zone).toEpochSecond();
        long end = month.plusMonths(1).atDay(1).atStartOfDay(zone).toEpochSecond();
        var rows = jdbc.queryForList("""
            SELECT kind,COUNT(*) total,
                   COUNT(CASE WHEN status=1 AND stage<>'revision' THEN 1 END) running,
                   COUNT(CASE WHEN status=1 AND stage='revision' THEN 1 END) revision,
                   COUNT(CASE WHEN status=2 THEN 1 END) approved,
                   COUNT(CASE WHEN status=3 THEN 1 END) rejected,
                   COUNT(CASE WHEN status=4 THEN 1 END) withdrawn
            FROM work_applications WHERE city_id=? AND department=? AND created_at>=? AND created_at<?
            GROUP BY kind ORDER BY total DESC,kind
            """,staff.city(),staff.department(),start,end);
        return map("period",month.toString(),"department",staff.department(),"rows",rows);
    }

    /** Use the same city, department and user predicates as the paginated inbox. */
    @Transactional(readOnly = true)
    public Map<String,Object> summary(Map<String,Object> user, boolean dashboard) {
        Staff staff = directory.staff(user);
        var counts = new LinkedHashMap<String,Object>();
        if (staff.active()) {
            String count = "SELECT COUNT(*) FROM work_applications a WHERE a.city_id=? AND ";
            var stages = reviewRoles(staff);
            counts.put("pending", stages.isEmpty() ? 0L
                    : jdbc.queryForObject(count + PENDING, Long.class, staff.city(), staff.id(),
                            db.encode(stages), staff.department()));
            counts.put("revision", jdbc.queryForObject(count + REVISION, Long.class, staff.city(), staff.id()));
        }
        counts.putAll(delivery.summary(staff, "rider".equals(user.get("role"))));
        if (dashboard && staff.canSeeReport()) counts.put("department_report",departmentReport(staff));
        if (dashboard && staff.city()!=null && "rider".equals(user.get("role"))) {
            var zone = ZoneId.of("Asia/Shanghai");
            var day = LocalDate.now(zone);
            counts.putAll(delivery.today(staff,day.atStartOfDay(zone).toEpochSecond(),
                    day.plusDays(1).atStartOfDay(zone).toEpochSecond()));
        }
        return counts;
    }

    private Staff member(Map<String,Object> user) {
        return requireMember(directory.staff(user));
    }

    private Staff requireMember(Staff staff) {
        require(staff.active(),"NO_STAFF","当前账号未开通移动办公",403);
        return staff;
    }

    public List<Map<String,Object>> list(Map<String,Object> user, String tab, int page, int size, String query, String kind) {
        pagination(page,size,100000);
        Staff staff = member(user);
        String clause;
        List<Object> args = new ArrayList<>(List.of(staff.city(),staff.id()));
        switch (tab) {
            case "mine" -> clause = "a.applicant_id=?";
            case "revision" -> clause = REVISION;
            case "done" -> clause = """
                    EXISTS (SELECT 1 FROM work_actions x WHERE x.actor_id=? AND x.application_id=a.id
                    AND x.action IN ('approve','reject','return'))
                    """;
            case "pending" -> {
                clause = PENDING;
                args.add(db.encode(reviewRoles(staff)));
                args.add(staff.department());
            }
            default -> throw new cn.jianyun.mall.utils.Api.Error("TAB","待办筛选无效",400);
        }
        // Authorization and the current tab always restrict the query before pagination.
        // LOCATE treats percent and underscore as ordinary characters in expense/contract references.
        if (!kind.isBlank()) {
            require(Set.of("leave","expenses","purchase","contracts","seal","trip","outing").contains(kind),
                    "KIND","未知申请类型");
            clause += " AND a.kind=?";
            args.add(kind);
        }
        String term = query.strip();
        require(term.codePointCount(0, term.length()) <= 100,"SEARCH","搜索内容请勿超过 100 字");
        if (!term.isEmpty()) {
            clause += """
                     AND (LOCATE(?,a.title)>0 OR LOCATE(?,u.name)>0 OR LOCATE(?,a.department)>0
                       OR LOCATE(?,CASE a.kind WHEN 'leave' THEN '请假' WHEN 'expenses' THEN '报销'
                       WHEN 'purchase' THEN '采购' WHEN 'contracts' THEN '合同' WHEN 'seal' THEN '用章'
                       WHEN 'trip' THEN '出差' WHEN 'outing' THEN '外出' ELSE '' END)>0)
                    """;
            args.addAll(Collections.nCopies(4, term));
        }
        args.add(size);
        args.add((long)(page-1)*size);
        var list = jdbc.queryForList(SELECT + " WHERE a.city_id=? AND " + clause +
                " ORDER BY a.updated_at DESC,a.id LIMIT ? OFFSET ?",args.toArray());
        return list.stream().filter(row -> !"pending".equals(tab) || staff.canReview(row))
                .map(row -> present(staff,row)).toList();
    }

    private Map<String,Object> present(Staff staff, Map<String,Object> row) {
        Map<String,Object> item = new LinkedHashMap<>(row);
        item.remove("request_hash");
        item.remove("submit_key");
        item.put("can_review",staff.canReview(row));
        item.put("mine",staff.id().equals(row.get("applicant_id")));
        item.put("form",db.object(row.get("form").toString()));
        item.put("route",db.decode(row.get("route").toString()));
        return item;
    }

    private Map<String,Object> row(String id, boolean lock) {
        var rows = jdbc.queryForList(SELECT + " WHERE a.id=?" + (lock ? " FOR UPDATE OF a" : ""),id);
        require(!rows.isEmpty(),"NOT_FOUND","未找到申请",404);
        return rows.get(0);
    }

    @Transactional(readOnly = true)
    public Map<String,Object> detail(Map<String,Object> user, String id) {
        Staff staff = member(user);
        Map<String,Object> row = row(id,false);
        require(staff.city().equals(row.get("city_id")) &&
                (staff.id().equals(row.get("applicant_id")) || staff.canReview(row)
                || !jdbc.queryForList("SELECT 1 FROM work_actions WHERE application_id=? AND actor_id=? LIMIT 1",id,staff.id()).isEmpty()),
                "FORBIDDEN","无权查看该申请",403);
        return withHistory(staff,row);
    }

    private Map<String,Object> withHistory(Staff staff,Map<String,Object> row) {
        var item = present(staff,row);
        item.put("history",jdbc.queryForList("""
            SELECT x.stage,x.version,x.action,x.note,x.created_at,u.name actor,x.task_status
            FROM work_actions x JOIN users u ON u.id=x.actor_id WHERE x.application_id=? ORDER BY x.version
            """,row.get("id")));
        if (row.get("budget_period") != null && ("budget".equals(row.get("stage")) || staff.duties().contains("finance"))
                && staff.canReview(row)) {
            item.put("budget",directory.balance(staff.city(),row.get("department").toString(),row.get("budget_period").toString()));
        }
        return item;
    }

    private void record(String id, long version, Staff staff, String action, String stage, String note, Object snapshot) {
        jdbc.update("""
            INSERT INTO work_actions(application_id,version,actor_id,action,task_status,stage,note,snapshot,created_at)
            VALUES(?,?,?,?,?,?,?,?,?)
            """,id,version,staff.id(),action,WorkPolicy.action(action).getStatus(),stage,note,
                snapshot == null ? null : db.encode(snapshot),now());
        db.audit(staff.id(),"work."+action,"application",id,map("version",version,"stage",stage));
    }

    @SuppressWarnings("unchecked")
    private Map<String,Object> inputForm(Map<String,Object> body) {
        require(body.get("form") instanceof Map<?,?>,"FORM","请填写申请资料");
        return (Map<String,Object>)body.get("form");
    }

    private enum Hold { DEFER, WAIT_FOR_BUDGET, IN_CALLER_TRANSACTION }
    private static final class AllocationLost extends RuntimeException {}

    // Only a newly started transaction can be fully rolled back and retried here.
    // A conditional UPDATE remains the authority for both initial and corrected requests.
    private <T> T write(Function<Hold,T> change) {
        try {
            return transactions.execute(tx -> change.apply(
                    tx.isNewTransaction() ? Hold.DEFER : Hold.IN_CALLER_TRANSACTION));
        } catch (AllocationLost unavailable) {
            // The competing spend won. The form, history and Flowable task rolled back
            // together. Revalidate the actor, version and submit key on the budget route.
            return transactions.execute(tx -> change.apply(Hold.WAIT_FOR_BUDGET));
        }
    }

    private boolean planHold(Hold mode, Object city, Object dept, Object period, long cents) {
        if (mode == Hold.WAIT_FOR_BUDGET) return false;
        if (mode == Hold.IN_CALLER_TRANSACTION) return reserve(city, dept, period, cents);
        return !jdbc.queryForList("""
                SELECT 1 FROM work_budgets WHERE city_id=? AND department=? AND period=?
                    AND limit_cents-used_cents-held_cents>=?
                """, city, dept, period, cents).isEmpty();
    }

    @Transactional(readOnly = true)
    public Map<String,Object> preview(Map<String,Object> user, Map<String,Object> input) {
        allowed(input, "form", "application_id", "version");
        Staff staff = member(user);
        Plan plan = plan(inputForm(input));
        FlowRoutes.Snapshot rule;
        Object period = YearMonth.now(ZoneId.of("Asia/Shanghai")).toString();
        if (input.containsKey("application_id")) {
            String id = string(input, "application_id", 1, 128);
            var saved = row(id, false);
            require(staff.id().equals(saved.get("applicant_id")) && staff.city().equals(saved.get("city_id"))
                    && staff.department().equals(saved.get("department")), "FORBIDDEN", "仅可查看自己的补件流程", 403);
            require(number(saved.get("status")) == RUNNING && "revision".equals(saved.get("stage"))
                    && number(saved.get("version")) == integer(input, "version", 1, Integer.MAX_VALUE-1),
                    "STALE", "该申请已更新，请刷新后重试", 409);
            require(plan.kind().equals(saved.get("kind")), "FORM", "补件不能改变申请类别");
            rule = flows.binding(id);
            period = saved.get("budget_period");
        } else {
            rule = flows.current(plan.kind());
        }
        var route = new ArrayList<>(rule.route(plan));
        // Preview never reserves funds. The actual submission rechecks the balance.
        if (plan.budget() && !planHold(Hold.DEFER, staff.city(), staff.department(), period, plan.cents())) {
            route.add(0, "budget");
        }
        return map("route", route, "revision", rule.revision());
    }

    public Map<String,Object> submit(Map<String,Object> user,Map<String,Object> input) {
        return write(mode -> submit(user, input, mode));
    }

    private Map<String,Object> submit(Map<String,Object> user,Map<String,Object> input,Hold mode) {
        allowed(input,"form","idempotency_key","rule_revision");
        Staff staff = requireMember(directory.lockStaff(user,true));
        var form = inputForm(input);
        Plan plan = plan(form);
        String key = string(input,"idempotency_key",8,128);
        String hash = orders.payloadHash(form);
        // Serialize this employee's retries only. Another employee can contend for the same budget.
        var existing = jdbc.queryForList(SELECT + " WHERE a.applicant_id=? AND a.submit_key=?",staff.id(),key);
        if (!existing.isEmpty()) {
            require(hash.equals(existing.get(0).get("request_hash")) && staff.city().equals(existing.get(0).get("city_id")),
                    "IDEMPOTENCY_CONFLICT","同一提交编号不能用于不同申请",409);
            return withHistory(staff,existing.get(0));
        }
        var rule = flows.current(plan.kind());
        if (input.containsKey("rule_revision")) {
            require(rule.revision() == integer(input, "rule_revision", 0, Integer.MAX_VALUE),
                    "FLOW_CHANGED", "审批流程已更新，请重新确认后提交", 409);
        }
        var route = rule.route(plan);
        String id = uid("oa_");
        String period = plan.budget() ? YearMonth.now(ZoneId.of("Asia/Shanghai")).toString() : null;
        boolean held = plan.budget() && planHold(mode,staff.city(),staff.department(),period,plan.cents());
        String stage = plan.budget() && !held ? "budget" : "manager";
        jdbc.update("""
            INSERT INTO work_applications(id,applicant_id,city_id,department,kind,title,form,route,stage,step,status,
                version,amount_cents,budget_period,held_cents,submit_key,request_hash,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,id,staff.id(),staff.city(),staff.department(),plan.kind(),plan.title(),db.encode(form),db.encode(route),
                stage,held || !plan.budget() ? 0 : -1,RUNNING,1,plan.cents(),period,held ? plan.cents() : 0,key,hash,now(),now());
        attachments.application(staff.id(),id,attachmentIds(form),false);
        flows.start(id,stage,route,rule);
        record(id,1,staff,"submit","applicant","提交申请",form);
        var result = withHistory(staff,row(id,false));
        if (held && mode == Hold.DEFER && !reserve(staff.city(),staff.department(),period,plan.cents())) {
            throw new AllocationLost();
        }
        return result;
    }

    private boolean reserve(Object city,Object dept,Object period,long cents) {
        return jdbc.update("""
                UPDATE work_budgets SET held_cents=held_cents+?
                WHERE city_id=? AND department=? AND period=? AND limit_cents-used_cents-held_cents>=?
                """,cents,city,dept,period,cents) == 1;
    }

    private void release(Map<String,Object> row, long held, boolean use) {
        if (held == 0) return;
        require(jdbc.update("""
                UPDATE work_budgets SET held_cents=held_cents-?,used_cents=used_cents+?
                WHERE city_id=? AND department=? AND period=? AND held_cents>=?
                """,held,use ? held : 0,row.get("city_id"),row.get("department"),row.get("budget_period"),held)==1,
                "BUDGET","预算占用发生变化",409);
    }

    public Map<String,Object> decide(Map<String,Object> user,String id,Map<String,Object> body) {
        return write(mode -> decide(user, id, body, mode));
    }

    private Map<String,Object> decide(Map<String,Object> user,String id,Map<String,Object> body,Hold mode) {
        member(user);
        String action = string(body,"action",1,16);
        WorkPolicy.action(action);
        require(!action.equals("submit"),"ACTION","请从申请入口提交");
        if ("resubmit".equals(action)) allowed(body,"version","action","note","form");
        else allowed(body,"version","action","note");
        long version = integer(body,"version",1,Integer.MAX_VALUE-1);
        String note = textValue(body.getOrDefault("note",""),"办理意见",action.equals("approve") ? 0 : 1,500);
        var row = row(id,true);
        Staff staff = requireMember(directory.lockStaff(user,false));
        boolean owner = staff.id().equals(row.get("applicant_id"));
        require(staff.city().equals(row.get("city_id")),"FORBIDDEN","无权处理其他城市的申请",403);
        require(version == number(row.get("version")) && number(row.get("status"))==RUNNING,
                "STALE","申请已更新，请刷新后再处理",409);
        String stage = row.get("stage").toString();
        boolean resubmit = "resubmit".equals(action);
        if (resubmit || "withdraw".equals(action)) {
            require(owner,"FORBIDDEN","仅申请人可以操作",403);
        } else {
            require(staff.canReview(row),"FORBIDDEN","当前账号无权办理此节点",403);
        }
        var rule = flows.binding(id);
        int status = RUNNING;
        int step = (int)number(row.get("step"));
        String next = "";
        long held = number(row.get("held_cents"));
        var form = db.object(row.get("form").toString());
        var route = (List<?>)db.decode(row.get("route").toString());
        long amount = number(row.get("amount_cents"));
        if (resubmit) {
            require("revision".equals(stage) && staff.department().equals(row.get("department")),
                    "STATE","仅能补充本部门退回的申请",409);
            form = inputForm(body);
            Plan plan = plan(form);
            require(plan.kind().equals(row.get("kind")),"FORM","补件不能改变申请类别");
            amount = plan.cents();
            route = rule.route(plan);
            if (plan.budget() && planHold(mode,staff.city(),staff.department(),row.get("budget_period"),amount)) {
                held = amount;
            }
            step = plan.budget() && held == 0 ? -1 : 0;
            next = step < 0 ? "budget" : "manager";
        } else if ("approve".equals(action)) {
            if (stage.equals("budget")) held = amount;
            step++;
            if (step < route.size()) next = route.get(step).toString();
            else status = APPROVED;
        } else if ("return".equals(action)) next = "revision";
        else if ("reject".equals(action)) status = REJECTED;
        else status = WITHDRAWN;

        long releasing = 0;
        if (status != RUNNING || "revision".equals(next)) {
            releasing = held;
            if (status==APPROVED && row.get("budget_period")!=null) {
                require(held==amount && amount>0,"BUDGET","预算尚未占用",409);
                jdbc.update("INSERT INTO work_payment_drafts(application_id,amount_cents,payee,created_at) VALUES(?,?,?,?)",
                        id,amount,form.get("payee") == null ? form.get("supplier") : form.get("payee"),now());
            }
            held = 0;
        }
        require(jdbc.update("""
                UPDATE work_applications SET stage=?,step=?,status=?,version=version+1,held_cents=?,updated_at=?,
                title=?,form=?,route=?,amount_cents=? WHERE id=? AND version=? AND status=?
                """,next,step,status,held,now(),form.get("title"),db.encode(form),db.encode(route),amount,id,version,RUNNING)==1,
                "STALE","申请已更新",409);
        if (resubmit) attachments.application(staff.id(),id,attachmentIds(form),true);
        flows.transition(id,staff.id(),rule,stage,action,next,route);
        record(id,version+1,staff,action,stage,note.isBlank() ? "同意" : note,resubmit ? form : null);
        var result = withHistory(staff,row(id,false));

        // Keep the shared monthly budget out of the critical path of the workflow engine.
        if ("budget".equals(stage) && "approve".equals(action)) {
            require(reserve(staff.city(),row.get("department"),row.get("budget_period"),amount),
                    "BUDGET","预算余额不足，请先追加预算或退回调整",409);
        } else if (resubmit && mode == Hold.DEFER && held > 0 &&
                !reserve(staff.city(),row.get("department"),row.get("budget_period"),held)) {
            throw new AllocationLost();
        }
        release(row,releasing,status==APPROVED);
        return result;
    }
}
