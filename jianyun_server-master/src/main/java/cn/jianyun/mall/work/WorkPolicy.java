package cn.jianyun.mall.work;

import cn.iocoder.yudao.module.bpm.enums.task.BpmProcessInstanceStatusEnum;
import cn.iocoder.yudao.module.bpm.enums.task.BpmTaskStatusEnum;
import cn.jianyun.mall.utils.Api;

import java.time.LocalDate;
import java.time.LocalTime;
import java.time.format.DateTimeParseException;
import java.time.temporal.ChronoUnit;
import java.util.*;

import static cn.jianyun.mall.utils.Api.*;

/** The server owns the routing, amounts and applicant scope. Never accept a client-supplied reviewer. */
public final class WorkPolicy {
    public static final Set<String> REVIEW = Set.of("manager","hr","finance","legal","buyer","risk","budget");
    public static final Set<String> DUTIES = Set.of("employee","manager","hr","finance","legal","buyer","risk","budget",
            "warehouse","dispatcher","channel","observer","city_lead");
    public static final int RUNNING = BpmProcessInstanceStatusEnum.RUNNING.getStatus();
    public static final int APPROVED = BpmProcessInstanceStatusEnum.APPROVE.getStatus();
    public static final int REJECTED = BpmProcessInstanceStatusEnum.REJECT.getStatus();
    public static final int WITHDRAWN = BpmProcessInstanceStatusEnum.CANCEL.getStatus();

    private WorkPolicy() {}

    public record Staff(String id, String city, String department, Set<String> duties) {
        public boolean assigned() {
            return city != null && !city.isBlank() && department != null && !department.isBlank();
        }

        // A read-only assignment must never qualify for submission, attachments or a personal inbox.
        public boolean active() {
            return assigned() && duties.stream().anyMatch(d -> DUTIES.contains(d) && !"observer".equals(d));
        }

        public boolean canSeeReport() {
            return assigned() && (duties.contains("observer") || duties.contains("city_lead"));
        }

        public boolean holdsStage(String stage) {
            return stage != null && REVIEW.contains(stage)
                    && (duties.contains(stage) || ("manager".equals(stage) && duties.contains("city_lead")));
        }
        public boolean canReview(Map<String,Object> row) {
            String stage = (String) row.get("stage");
            return active() && !id.equals(row.get("applicant_id")) && city.equals(row.get("city_id"))
                    && number(row.get("status")) == RUNNING && holdsStage(stage)
                    && (!"manager".equals(stage) || department.equals(row.get("department")));
        }
    }

    public record Plan(String kind, String title, long cents, List<String> route, boolean budget) {}

    public static Plan plan(Map<String,Object> form) {
        attachmentIds(form);
        String kind = string(form,"kind",1,32);
        String title = string(form,"title",1,100);
        string(form,"reason",1,500);
        long amount = 0;
        List<String> route = new ArrayList<>(List.of("manager"));
        switch (kind) {
            case "leave" -> {
                fields(form,"leave_type","start","end","deputy");
                String type = option(form,"leave_type","年假","病假","事假","调休","陪产假");
                string(form,"deputy",1,60);
                if (days(form) >= 3 || type.equals("病假")) route.add("hr");
            }
            case "expenses" -> {
                fields(form,"category","date","amount_cents","invoice","payee");
                option(form,"category","差旅","办公","业务招待");
                date(form,"date");
                string(form,"invoice",1,80);
                string(form,"payee",1,100);
                amount = integer(form,"amount_cents",1,100_000_000_000L);
                route.add("finance");
            }
            case "seal" -> {
                fields(form,"seal","document","copies","date","direction");
                String seal = option(form,"seal","公章","合同章","财务章","业务专用章");
                String direction = option(form,"direction","内部留存","对外送达");
                date(form,"date");
                string(form,"document",1,100);
                integer(form,"copies",1,99);
                if ("合同章".equals(seal) || "对外送达".equals(direction)) route.add("legal");
                else if ("财务章".equals(seal)) route.add("finance");
            }
            case "purchase" -> {
                fields(form,"category","item","quantity","price_cents","supplier","date");
                String category = option(form,"category","包装","办公用品","原辅料","仓储设备","服务");
                string(form,"item",1,100);
                string(form,"supplier",1,100);
                date(form,"date");
                long quantity = integer(form,"quantity",1,1_000_000);
                amount = quantity * integer(form,"price_cents",1,100_000_000_000L / quantity);
                route.add("buyer");
                if ("服务".equals(category)) route.add("legal");
                route.add("finance");
            }
            case "contracts" -> {
                fields(form,"category","counterparty","amount_cents","risk","start","end","revision");
                option(form,"category","采购合同","服务合同","合作协议","保密协议");
                string(form,"counterparty",1,100);
                string(form,"revision",1,60);
                days(form);
                amount = integer(form,"amount_cents",0,100_000_000_000L);
                route.add("legal");
                if ("高".equals(option(form,"risk","低","中","高")) || amount >= 10_000_000) route.add("risk");
            }
            case "trip" -> {
                fields(form,"destination","transport","start","end","amount_cents");
                string(form,"destination",1,100);
                option(form,"transport","高铁","飞机","汽车","自驾");
                days(form);
                amount = integer(form,"amount_cents",0,100_000_000_000L);
                if (amount >= 500_000) route.add("finance");
            }
            case "outing" -> {
                fields(form,"date","start_time","end_time","destination");
                string(form,"destination",1,100);
                date(form,"date");
                require(time(form,"end_time").isAfter(time(form,"start_time")), "TIME", "结束时间须晚于开始时间");
            }
            default -> throw new Api.Error("FORM", "不支持该申请类型", 400);
        }
        return new Plan(kind,title,amount,List.copyOf(route),Set.of("purchase","expenses").contains(kind));
    }

    public static BpmTaskStatusEnum action(String action) {
        return switch (action) {
            case "submit","resubmit" -> BpmTaskStatusEnum.RUNNING;
            case "approve" -> BpmTaskStatusEnum.APPROVE;
            case "return" -> BpmTaskStatusEnum.RETURN;
            case "reject" -> BpmTaskStatusEnum.REJECT;
            case "withdraw" -> BpmTaskStatusEnum.CANCEL;
            default -> throw new Api.Error("ACTION","无效的审批操作",400);
        };
    }

    private static String checkedId(Object id) {
        require(id instanceof String value && value.matches("m_[0-9a-f]{32}"),
                "MATERIAL", "请重新选择有效的凭证图片");
        return (String) id;
    }

    public static String materialId(Map<String,Object> body, String field) {
        return body.containsKey(field) ? checkedId(body.get(field)) : null;
    }

    public static List<String> attachmentIds(Map<String,Object> form) {
        if (!form.containsKey("attachments")) return List.of();
        Object values = form.get("attachments");
        require(values instanceof List<?> files && files.size() <= 3,
                "MATERIAL", "每张申请最多可附三张凭证");
        List<String> checked = ((List<?>) values).stream().map(WorkPolicy::checkedId).toList();
        require(new HashSet<>(checked).size() == checked.size(),"MATERIAL","请勿重复添加同一张凭证");
        return checked;
    }

    private static void fields(Map<String,Object> form, String... keys) {
        var names = new ArrayList<>(List.of("kind","title","reason","attachments"));
        names.addAll(List.of(keys));
        allowed(form,names.toArray(String[]::new));
    }

    private static String option(Map<String,Object> form, String key, String... options) {
        String value = string(form,key,1,32);
        require(List.of(options).contains(value), "VALIDATION","请检查选项");
        return value;
    }

    private static long days(Map<String,Object> form) {
        long count = ChronoUnit.DAYS.between(date(form,"start"),date(form,"end")) + 1;
        require(count > 0,"DATE","结束日期不能早于开始日期");
        return count;
    }

    private static LocalDate date(Map<String,Object> form,String key) {
        try { return LocalDate.parse(string(form,key,10,10)); }
        catch (DateTimeParseException e) { throw new Api.Error("DATE","请填写有效日期",400); }
    }

    private static LocalTime time(Map<String,Object> form,String key) {
        try { return LocalTime.parse(string(form,key,5,5)); }
        catch (DateTimeParseException e) { throw new Api.Error("TIME","请填写有效时间",400); }
    }
}
