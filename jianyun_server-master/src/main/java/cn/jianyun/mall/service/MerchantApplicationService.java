package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.request.AdminAccountRequests;
import cn.jianyun.mall.utils.Api;
import cn.jianyun.mall.vo.AdminAccountResponses.MerchantCreated;
import cn.jianyun.mall.vo.PageVo;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import lombok.RequiredArgsConstructor;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.dao.DataStore.uid;
import static cn.jianyun.mall.utils.Api.*;

@Service
@RequiredArgsConstructor
public class MerchantApplicationService {
    private static final String SELECT = """
            SELECT id,applicant_id,name,registration_no,legal_name,phone,city_id,address,license_id,
                   status,version,merchant_id,created_at,updated_at
            FROM merchant_applications
            """;
    private static final String SORT = " ORDER BY updated_at DESC,id DESC";
    private static final String STALE = "申请状态已变化，请刷新后重试";
    private final JdbcTemplate jdbc;
    private final ObjectMapper json;
    private final DataStore db;
    private final Locations locations;
    private final OrderService orders;
    private final AdminAccountService accounts;

    private static String buyer(Map<String,Object> user) {
        require("user".equals(user.get("role")), "FORBIDDEN", "请用买家账号提交入驻资料", 403);
        return (String)user.get("id");
    }

    static Map<String,Object> form(Map<String,Object> body, boolean revision) {
        allowed(body, "name", "registration_no", "legal_name", "phone", "city_id", "address", "license_id",
                revision ? "version" : "idempotency_key");
        String registration = string(body,"registration_no",18,18).toUpperCase(Locale.ROOT);
        require(registration.matches("[A-Z0-9]{18}"),"REGISTRATION","登记号应为18位英文字母或数字");
        String phone = string(body,"phone",11,11);
        require(phone.matches("1[0-9]{10}"),"PHONE","请输入11位手机号码");
        return map("name",string(body,"name",1,200), "registration_no",registration,
                "legal_name",string(body,"legal_name",1,100), "phone",phone,
                "city_id",string(body,"city_id",1,96), "address",string(body,"address",1,500),
                "license_id",string(body,"license_id",1,96));
    }

    private void validate(String owner, Map<String,Object> form) {
        locations.check((String)form.get("city_id"),null);
        require(!jdbc.queryForList("""
                SELECT id FROM media WHERE id=? AND user_id=? AND kind='license' FOR SHARE
                """,form.get("license_id"),owner).isEmpty(), "LICENSE_MEDIA", "请关联本人上传的执照材料", 403);
    }

    @Transactional
    public Map<String,Object> submit(Map<String,Object> user, Map<String,Object> body) {
        String owner = buyer(user);
        var form = form(body,false);
        String key = string(body,"idempotency_key",8,128);
        String hash = orders.payloadHash(form);
        // Serialize retries from one applicant. The UNIQUE key also handles other applicants.
        require(!jdbc.queryForList("SELECT id FROM users WHERE id=? AND active=1 FOR UPDATE",owner).isEmpty(),
                "FORBIDDEN","账号已停用",403);
        var previous = jdbc.queryForList("""
                SELECT id,request_hash FROM merchant_applications WHERE applicant_id=? AND submit_key=?
                """,owner,key);
        if (!previous.isEmpty()) {
            require(hash.equals(previous.get(0).get("request_hash")), "IDEMPOTENCY_CONFLICT", "提交编号已用于其他申请",409);
            return detail(user,(String)previous.get(0).get("id"));
        }
        validate(owner,form);
        String id = uid("ma_");
        long time = now();
        try {
            jdbc.update("""
                    INSERT INTO merchant_applications(id,applicant_id,name,registration_no,legal_name,phone,
                         city_id,address,license_id,status,version,submit_key,request_hash,created_at,updated_at)
                    VALUES(?,?,?,?,?,?,?,?,?,'pending',1,?,?,?,?)
                    """,id,owner,form.get("name"),form.get("registration_no"),form.get("legal_name"),form.get("phone"),
                    form.get("city_id"),form.get("address"),form.get("license_id"),key,hash,time,time);
        } catch (DuplicateKeyException conflict) {
            throw duplicate();
        }
        return record(id,owner,"submit","");
    }

    private Api.Error duplicate() {
        return new Api.Error("REGISTRATION_DUPLICATE","该登记号已有办理中或已通过的申请",409);
    }

    @Transactional
    public Map<String,Object> resubmit(Map<String,Object> user, String id, Map<String,Object> input) {
        String owner = buyer(user);
        var form = form(input,true);
        var row = get(id,true);
        require(owner.equals(row.get("applicant_id")),"FORBIDDEN","只能补交本人申请",403);
        long version = integer(input,"version",1,Integer.MAX_VALUE-1);
        require("revision".equals(row.get("status")) && version==number(row.get("version")),"STALE",STALE,409);
        validate(owner,form);
        try {
            require(jdbc.update("""
                    UPDATE merchant_applications SET name=?,registration_no=?,legal_name=?,phone=?,city_id=?,address=?,
                           license_id=?,status='pending',version=version+1,updated_at=?
                    WHERE id=? AND applicant_id=? AND version=? AND status='revision'
                    """,form.get("name"),form.get("registration_no"),form.get("legal_name"),form.get("phone"),
                    form.get("city_id"),form.get("address"),form.get("license_id"),now(),id,owner,version)==1,"STALE",STALE,409);
        } catch (DuplicateKeyException conflict) {
            throw duplicate();
        }
        return record(id,owner,"resubmit","");
    }

    @Transactional
    public Map<String,Object> decide(String admin, String id, Map<String,Object> input) {
        allowed(input,"action","version","note","username");
        String action = string(input,"action",1,12);
        require(Set.of("approve","reject","return").contains(action),"ACTION","请选择通过、驳回或退回补件");
        String note = textValue(input.getOrDefault("note",""),"审核意见","approve".equals(action)?0:1,500);
        long version = integer(input,"version",1,Integer.MAX_VALUE-1);
        var row = get(id,true);
        require("pending".equals(row.get("status")) && version==number(row.get("version")), "STALE",STALE,409);
        String target = switch(action) {
            case "approve" -> "approved";
            case "return" -> "revision";
            default -> "rejected";
        };
        MerchantCreated account = null;
        if ("approve".equals(action)) {
            validate((String)row.get("applicant_id"),row);
            ObjectNode details = json.createObjectNode()
                    .put("username",string(input,"username",3,64))
                    .put("name",(String)row.get("name")).put("phone",(String)row.get("phone"))
                    .put("city_id",(String)row.get("city_id")).put("status","approved")
                    .put("source","入驻申请 " + id);
            // Both service calls participate in the same transaction; a failed account leaves the form pending.
            account = accounts.createMerchant(admin,new AdminAccountRequests.Create(details));
        }
        require(jdbc.update("""
                UPDATE merchant_applications SET status=?,version=version+1,merchant_id=?,updated_at=?
                WHERE id=? AND version=? AND status='pending'
                """,target,account==null ? null : account.merchant().id(),now(),id,version)==1,"STALE",STALE,409);
        var result = map("application",record(id,admin,action,note));
        if (account != null) result.put("account",account);
        return result;
    }

    private Map<String,Object> record(String id, String actor, String action, String note) {
        var row = get(id,false);
        jdbc.update("""
                INSERT INTO merchant_application_actions(application_id,version,actor_id,action,note,snapshot,created_at)
                VALUES(?,?,?,?,?,?,?)
                """,id,row.get("version"),actor,action,note,db.encode(row),row.get("updated_at"));
        db.audit(actor,"merchant_application."+action,"merchant_application",id,
                map("version",row.get("version"),"status",row.get("status")));
        return withHistory(List.of(row)).get(0);
    }

    private Map<String,Object> get(String id, boolean lock) {
        var rows = jdbc.queryForList(SELECT + " WHERE id=?" + (lock ? " FOR UPDATE" : ""),id);
        require(!rows.isEmpty(),"NOT_FOUND","找不到入驻申请",404);
        return rows.get(0);
    }

    @Transactional(readOnly=true)
    public Map<String,Object> detail(Map<String,Object> user, String id) {
        var row = get(id,false);
        require("admin".equals(user.get("role")) || user.get("id").equals(row.get("applicant_id")),
                "FORBIDDEN","仅申请人和审核人员可查看申请",403);
        return withHistory(List.of(row)).get(0);
    }

    @Transactional(readOnly=true)
    public List<Map<String,Object>> mine(Map<String,Object> user) {
        return withHistory(jdbc.queryForList(SELECT + " WHERE applicant_id=?" + SORT,buyer(user)));
    }

    @Transactional(readOnly=true)
    public PageVo<Map<String,Object>> queue(String status,int page,int size) {
        pagination(page,size,100000);
        require(Set.of("","pending","revision","approved","rejected").contains(status),"STATUS","审核状态无效");
        String filter = " WHERE (?='' OR status=?)";
        long count = jdbc.queryForObject("SELECT COUNT(*) FROM merchant_applications" + filter,Long.class,status,status);
        var rows = jdbc.queryForList(SELECT + filter + SORT + " LIMIT ? OFFSET ?",status,status,size,(long)(page-1)*size);
        return new PageVo<>(withHistory(rows),count,page,size);
    }

    private List<Map<String,Object>> withHistory(List<Map<String,Object>> rows) {
        if (rows.isEmpty()) return rows;
        Object[] ids = rows.stream().map(row -> row.get("id")).toArray();
        String marks = String.join(",",java.util.Collections.nCopies(ids.length,"?"));
        var history = jdbc.queryForList("""
                SELECT application_id,version,action,note,created_at
                FROM merchant_application_actions WHERE application_id IN (
                """ + marks + ") ORDER BY application_id,version",ids)
                .stream().collect(Collectors.groupingBy(entry -> entry.get("application_id")));
        for (var row : rows) row.put("history",history.getOrDefault(row.get("id"), List.of()));
        return rows;
    }
}
