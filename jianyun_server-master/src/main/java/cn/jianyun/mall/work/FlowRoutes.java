package cn.jianyun.mall.work;

import cn.jianyun.mall.dao.DataStore;
import lombok.RequiredArgsConstructor;
import org.flowable.engine.ProcessEngine;
import org.flowable.task.api.Task;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.*;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.utils.Api.*;
import static cn.jianyun.mall.work.ApprovalTemplate.*;

/** One business transaction covers the form, budget, audit log, approval task and history. */
@Service
@RequiredArgsConstructor
public class FlowRoutes {
    private final ObjectProvider<ProcessEngine> engine;
    private final JdbcTemplate jdbc;
    private final DataStore db;
    private static final String CHANGED="审批流程已更新，请先刷新";
    private static final String DIVERGED="申请与流程节点不一致，已中止操作";
    record Snapshot(String process,long revision,List<String> extra) {
        List<String> route(WorkPolicy.Plan plan) {return merge(plan.route(),extra);}
    }
    private static final Snapshot DEFAULT=new Snapshot(null,0,List.of());

    private List<String> readRoles(Object raw) {
        Object value=db.decode(raw.toString());
        if(!(value instanceof List<?> roles)) throw new IllegalStateException("Invalid approval rule");
        return roles.stream().map(String.class::cast).toList();
    }

    Snapshot current(String kind) {
        var rows=jdbc.queryForList("SELECT revision,extra_roles FROM ly_flow_rule WHERE kind=?",kind);
        if(rows.isEmpty()) return DEFAULT;
        var row=rows.get(0);
        return new Snapshot(null,number(row.get("revision")),readRoles(row.get("extra_roles")));
    }

    Snapshot binding(String id) {
        var rows=jdbc.queryForList("SELECT process_id,rule_revision,extra_roles FROM ly_flow_binding WHERE application_id=?",id);
        if(rows.isEmpty()) return DEFAULT;
        var row=rows.get(0);
        return new Snapshot((String)row.get("process_id"),number(row.get("rule_revision")),readRoles(row.get("extra_roles")));
    }

    @Transactional(readOnly=true)
    public Map<String,Object> rules(){
        var rules=new ArrayList<Map<String,Object>>();
        for(String kind:KINDS){
            var snapshot=current(kind);
            rules.add(map("kind",kind,"roles",snapshot.extra(),"revision",snapshot.revision()));
        }
        return map("enabled",engine.getIfAvailable()!=null,"rules",rules,"options",EXTRA);
    }

    @Transactional
    public Map<String,Object> update(Map<String,Object> admin,String kind,Map<String,Object> body){
        allowed(body,"roles","revision");
        require(KINDS.contains(kind),"KIND","未知申请类型");
        long revision=integer(body,"revision",0,Integer.MAX_VALUE-1);
        require(body.get("roles") instanceof List<?>,"ROLES","请选择加签岗位");
        var list=(List<?>)body.get("roles");
        require(list.size()<=EXTRA.size() && list.stream().allMatch(o->o instanceof String && EXTRA.contains(o))
                && new HashSet<>(list).size()==list.size(),"ROLES","加签岗位无效或重复");
        require(engine.getIfAvailable()!=null,"FLOW_DISABLED","当前未启用 Flowable",503);
        var before=current(kind);
        require(before.revision()==revision,"STALE",CHANGED,409);
        if(revision==0){
            try {
                jdbc.update("INSERT INTO ly_flow_rule(kind,revision,extra_roles,changed_by,changed_at) VALUES(?,1,?,?,?)",
                        kind,db.encode(list),admin.get("id"),now());
            } catch(DuplicateKeyException conflict) {
                throw new cn.jianyun.mall.utils.Api.Error("STALE",CHANGED,409);
            }
        } else {
            require(jdbc.update("""
                UPDATE ly_flow_rule SET revision=revision+1,extra_roles=?,changed_by=?,changed_at=?
                WHERE kind=? AND revision=?
                """,db.encode(list),admin.get("id"),now(),kind,revision)==1,"STALE",CHANGED,409);
        }
        db.audit(admin.get("id"),"work.flow","approval",kind,
                map("before",before.extra(),"roles",list,"revision",revision+1));
        return map("kind",kind,"roles",list,"revision",revision+1);
    }

    private Task task(ProcessEngine active,String process,String expected){
        Task task=active.getTaskService().createTaskQuery().processInstanceId(process).singleResult();
        require(task!=null && expected.equals(task.getTaskDefinitionKey()),"FLOW_STAGE",DIVERGED,409);
        return task;
    }

    void start(String id,String first,List<String> route,Snapshot rule) {
        var active=engine.getIfAvailable();
        if(active==null) {
            require(rule.process()==null && rule.revision()==0,"FLOW_DISABLED","审批引擎尚未就绪",503);
            return;
        }
        var definition=create(first,route);
        var repo=active.getRepositoryService();
        var existing=repo.createProcessDefinitionQuery().processDefinitionKey(definition.key()).latestVersion().singleResult();
        if(existing==null) {
            // Serialize only the first deployment of an unseen route across all app replicas.
            jdbc.update("""
                INSERT INTO ly_flow_template(route_key) VALUES(?) ON DUPLICATE KEY UPDATE route_key=route_key
                """,definition.key());
            existing=repo.createProcessDefinitionQuery().processDefinitionKey(definition.key()).latestVersion().singleResult();
            if(existing==null) {
                var deployment=repo.createDeployment().name(definition.key())
                        .addString(definition.key()+".bpmn20.xml",definition.xml()).deploy();
                existing=repo.createProcessDefinitionQuery().deploymentId(deployment.getId()).singleResult();
            }
        }
        var instance=active.getRuntimeService().startProcessInstanceById(existing.getId(),id,
                Map.of("ruleRevision",rule.revision()));
        task(active,instance.getId(),first);
        if(rule.process()==null){
            jdbc.update("""
                INSERT INTO ly_flow_binding(application_id,process_id,rule_revision,extra_roles,updated_at)
                VALUES(?,?,?,?,?)
                """,id,instance.getId(),rule.revision(),db.encode(rule.extra()),now());
        } else {
            require(jdbc.update("""
                UPDATE ly_flow_binding SET process_id=?,updated_at=? WHERE application_id=? AND process_id=?
                """,instance.getId(),now(),id,rule.process())==1,"FLOW_STAGE",DIVERGED,409);
        }
    }

    void transition(String id,String actor,Snapshot rule,String stage,String action,String next,List<?> route) {
        if(rule.process()==null) return; // Pre-migration forms retain their original business state machine.
        var active=engine.getIfAvailable();
        require(active!=null,"FLOW_DISABLED","已有审批流程需要启用 Flowable",503);
        var current=task(active,rule.process(),stage);
        var tasks=active.getTaskService();
        tasks.setAssignee(current.getId(),actor);
        tasks.complete(current.getId(),Map.of("decision",action));
        if(next.isEmpty() || "resubmit".equals(action)){
            require(active.getRuntimeService().createProcessInstanceQuery().processInstanceId(rule.process()).count()==0,
                    "FLOW_STAGE",DIVERGED,409);
            if(!next.isEmpty()) start(id,next,route.stream().map(String.class::cast).toList(),rule);
        } else task(active,rule.process(),next);
    }
}
