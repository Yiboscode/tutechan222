package cn.jianyun.mall.work;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.work.WorkPolicy.Staff;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.YearMonth;
import java.time.format.DateTimeParseException;
import java.util.*;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.utils.Api.*;

@Service
@RequiredArgsConstructor
public class WorkDirectory {
    private final JdbcTemplate jdbc;
    private final DataStore db;

    public Staff staff(Map<String,Object> user) {
        return staff(user,"");
    }

    // Recheck the active account and its current assignment after the business row is locked.
    // A concurrent administrator can revoke a queued decision, but not interrupt a committed one.
    Staff lockStaff(Map<String,Object> user, boolean submitting) {
        require(!jdbc.queryForList("""
                SELECT id FROM users WHERE id=? AND active=1 AND role=? AND city_id=? FOR SHARE
                """,user.get("id"),user.get("role"),user.get("city_id")).isEmpty(),
                "STAFF_CHANGED","账号状态或城市已调整，请重新登录",403);
        return staff(user,submitting ? " FOR UPDATE" : " FOR SHARE");
    }

    private Staff staff(Map<String,Object> user, String lock) {
        String id = (String) user.get("id");
        String city = (String) user.get("city_id");
        var rows = jdbc.queryForList("SELECT department,duties FROM work_staff WHERE user_id=? AND city_id=?" + lock,id,city);
        if (rows.isEmpty()) return new Staff(id,city,"",Set.of());
        var row = rows.get(0);
        var duties = new TreeSet<String>();
        for (Object duty : (List<?>)db.decode(row.get("duties").toString())) duties.add(duty.toString());
        return new Staff(id,city,row.get("department").toString(), Set.copyOf(duties));
    }

    public Map<String,Object> me(Map<String,Object> user) {
        Staff member = staff(user);
        return map("id",member.id(),"name",user.get("name"),"role",user.get("role"),
                "city_id",member.city(),"department",member.department(),"duties",member.duties(),
                "channel",user.get("tier") != null || member.duties().contains("channel"));
    }

    public Map<String,Object> find(String username) {
        var accounts = jdbc.queryForList("SELECT id,name,role,city_id,tier FROM users WHERE username_fold=? AND active=1",
                SessionService.fold(textValue(username,"账号",1,64)));
        require(!accounts.isEmpty(),"NOT_FOUND","未找到有效账号",404);
        return me(accounts.get(0));
    }

    @Transactional
    public Map<String,Object> assign(String admin, String id, Map<String,Object> input) {
        allowed(input,"department","duties");
        require(!admin.equals(id),"SELF_GRANT","不允许为本人调整岗位",403);
        var rows = jdbc.queryForList("SELECT id,name,role,city_id,tier FROM users WHERE id=? AND active=1 FOR UPDATE",id);
        require(!rows.isEmpty(),"NOT_FOUND","账号无效",404);
        var user = rows.get(0);
        require(input.get("duties") instanceof List<?> list && list.size() <= WorkPolicy.DUTIES.size()
                && list.stream().allMatch(d -> d instanceof String && WorkPolicy.DUTIES.contains(d)),
                "DUTIES","岗位设置无效");
        var duties = (List<?>) input.get("duties");
        if (duties.isEmpty()) {
            jdbc.update("DELETE FROM work_staff WHERE user_id=?",id);
        } else {
            require(user.get("city_id") != null,"CITY","请先绑定账号城市");
            String department = string(input,"department",1,80);
            jdbc.update("""
                    INSERT INTO work_staff(user_id,city_id,department,duties,updated_at) VALUES(?,?,?,?,?)
                    ON DUPLICATE KEY UPDATE city_id=VALUES(city_id),department=VALUES(department),
                    duties=VALUES(duties),updated_at=VALUES(updated_at)
                    """,id,user.get("city_id"),department,db.encode(new LinkedHashSet<>(duties)),now());
        }
        db.audit(admin,"work.assign","user",id,map("duties",duties,"department",input.get("department")));
        return me(user);
    }

    @Transactional
    public Map<String,Object> budget(Map<String,Object> admin, Map<String,Object> input) {
        allowed(input,"department","city_id","period","limit_cents");
        String city = string(input,"city_id",1,96);
        String dept = string(input,"department",1,80);
        String period = string(input,"period",7,7);
        try { YearMonth.parse(period); }
        catch (DateTimeParseException e) { require(false,"PERIOD","预算月份无效"); }
        long limit = integer(input,"limit_cents",0,100_000_000_000L);
        require(!jdbc.queryForList("SELECT id FROM cities WHERE id=? AND active=1",city).isEmpty(),"CITY","城市不可用");
        jdbc.update("""
                INSERT INTO work_budgets(city_id,department,period,limit_cents) VALUES(?,?,?,0)
                ON DUPLICATE KEY UPDATE period=VALUES(period)
                """,city,dept,period);
        var balance = balance(city,dept,period);
        require(number(balance.get("held_cents"))+number(balance.get("used_cents")) <= limit,
                "BUDGET","预算低于已使用与占用金额",409);
        jdbc.update("UPDATE work_budgets SET limit_cents=? WHERE city_id=? AND department=? AND period=?",
                limit,city,dept,period);
        db.audit(admin.get("id"),"work.budget","city",city,input);
        return balance(city,dept,period);
    }

    public Map<String,Object> balance(String city,String department,String period) {
        var rows = jdbc.queryForList("""
                SELECT limit_cents,held_cents,used_cents,period FROM work_budgets
                WHERE city_id=? AND department=? AND period=?
                """,city,department,period);
        if (rows.isEmpty()) return map("configured",false,"limit_cents",0,"held_cents",0,"used_cents",0,"period",period);
        var result = rows.get(0);
        result.put("configured",true);
        return result;
    }
}
