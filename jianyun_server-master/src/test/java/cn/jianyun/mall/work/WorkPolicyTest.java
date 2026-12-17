package cn.jianyun.mall.work;

import cn.jianyun.mall.utils.Api;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

import java.util.Map;
import java.util.Set;

import static cn.jianyun.mall.utils.Api.map;
import static cn.jianyun.mall.work.WorkPolicy.*;
import static org.assertj.core.api.Assertions.*;

class WorkPolicyTest {
    @Test void cityLeadCanHandleOnlyDepartmentStepForTheAssignedCityAndTeam() {
        var lead = new Staff("lead","zjj","城市销售团队",Set.of("city_lead"));
        var row = map("status",RUNNING,"stage","manager","city_id","zjj",
                "applicant_id","colleague","department","城市销售团队");
        assertThat(DUTIES).contains("city_lead", "observer");
        assertThat(lead.canReview(row)).isTrue();
        for (String key : Set.of("city_id","department","applicant_id","stage")) {
            var changed = new java.util.HashMap<>(row);
            changed.put(key, key.equals("applicant_id") ? "lead" : "finance");
            assertThat(lead.canReview(changed)).as(key).isFalse();
        }
        row.put("status", APPROVED);
        assertThat(lead.canReview(row)).isFalse();
    }

    @Test void observerHasNoIndividualWorkOrDecisionAccess() {
        var observer = new Staff("guest","zjj","运营部",Set.of("observer"));
        assertThat(observer.active()).isFalse();
        for (String stage : REVIEW)
            assertThat(observer.canReview(map("city_id","zjj","department","运营部",
                "stage",stage,"status",RUNNING,"applicant_id","other"))).isFalse();
        assertThat(new Staff("guest","zjj","运营部",Set.of("observer","employee")).active()).isTrue();
    }

    @Test void optionalPrivateMaterialsMustBeDistinctMediaIds() {
        var f = form("outing","date","2026-12-21","start_time","09:00","end_time","10:10","destination","仓库");
        var ids = java.util.List.of("m_" + "d".repeat(32), "m_" + "f".repeat(32));
        f.put("attachments", ids);
        assertThat(plan(f).route()).containsExactly("manager");
        assertThat(attachmentIds(f)).containsExactlyElementsOf(ids);
        f.put("attachments", java.util.List.of(ids.get(0),ids.get(0)));
        assertThatThrownBy(() -> plan(f)).isInstanceOf(Api.Error.class);
        f.put("attachments", java.util.List.of("file:///a"));
        assertThatThrownBy(() -> plan(f)).isInstanceOf(Api.Error.class);
        f.put("attachments", ids.get(0));
        assertThatThrownBy(() -> plan(f)).isInstanceOf(Api.Error.class);
        f.put("attachments", java.util.List.of(ids.get(0),ids.get(1),"m_"+"2".repeat(32),"m_"+"3".repeat(32)));
        assertThatThrownBy(() -> plan(f)).isInstanceOf(Api.Error.class);
    }

    @Test void receiptImageReferencesAreOptionalAndTyped() {
        assertThat(materialId(map(), "photo_id")).isNull();
        String id = "m_" + "b".repeat(32);
        assertThat(materialId(map("photo_id",id),"photo_id")).isEqualTo(id);
        for (Object bad : java.util.List.of("not-valid", 500, java.util.List.of(id), id+" ", "https://test/")) {
            assertThatThrownBy(() -> materialId(map("signature_id",bad),"signature_id")).isInstanceOf(Api.Error.class);
        }
    }

    private Map<String,Object> form(String kind,Object... fields) {
        var values=map("kind",kind,"title","测试申请","reason","办理业务");
        values.putAll(map(fields));
        return values;
    }

    @ParameterizedTest @CsvSource({"事假,02,false","年假,03,true","病假,01,true"})
    void leaveThresholdUsesInclusiveDays(String kind,String end,boolean hr) {
        var f=form("leave","leave_type",kind,"start","2026-12-01","end","2026-12-"+end,"deputy","小周");
        assertThat(plan(f).route().contains("hr")).isEqualTo(hr);
    }

    @Test void expenseAndServicePurchaseNeedBudgetAndFinance() {
        var exp=plan(form("expenses","category","差旅","date","2026-12-02","invoice","FP123","payee","小周","amount_cents",99));
        assertThat(exp.budget()).isTrue();
        assertThat(exp.route()).containsExactly("manager","finance");
        var purchase=plan(form("purchase","category","服务","item","运维","quantity",3,"price_cents",101,
                "supplier","供应商","date","2026-12-03"));
        assertThat(purchase.cents()).isEqualTo(303);
        assertThat(purchase.route()).containsExactly("manager","buyer","legal","finance");
    }

    @ParameterizedTest @CsvSource({"低,9999999,false","低,10000000,true","高,1,true"})
    void contractRiskIsEvaluatedOnServer(String risk,long cents,boolean riskReview) {
        var contract=plan(form("contracts","category","合作协议","counterparty","供应商","revision","V2","risk",risk,
                "start","2026-12-01","end","2027-06-01","amount_cents",cents));
        assertThat(contract.route().contains("risk")).isEqualTo(riskReview);
    }

    @Test void travelSealAndOuting() {
        assertThat(plan(form("trip","destination","长沙","transport","高铁","start","2026-12-21","end","2026-12-22",
                "amount_cents",500000)).route()).containsExactly("manager","finance");
        assertThat(plan(form("seal","seal","财务章","document","票据","copies",1,"date","2026-12-21","direction","内部留存"))
                .route()).containsExactly("manager","finance");
        assertThat(plan(form("outing","date","2026-12-21","start_time","09:00","end_time","10:10",
                "destination","仓库")).route()).containsExactly("manager");
    }

    @Test void refusesForgedRouteMalformedMoneyAndInvalidCalendar() {
        var f=form("expenses","category","办公","date","2026-12-31","invoice","F","payee","小周","amount_cents",1);
        f.put("stage","approved");
        assertThatThrownBy(() -> plan(f)).isInstanceOf(Api.Error.class);
        f.remove("stage");
        f.put("amount_cents",1.1);
        assertThatThrownBy(() -> plan(f)).isInstanceOf(Api.Error.class);
        f.put("amount_cents",1);
        f.put("date","2026-02-29");
        assertThatThrownBy(() -> plan(f)).isInstanceOf(Api.Error.class);
    }

    @Test void originalApplicantAndOtherDepartmentsCannotApprove() {
        var row=map("applicant_id","u","city_id","c","department","运营","stage","manager","status",RUNNING);
        assertThat(new Staff("u","c","运营",Set.of("manager")).canReview(row)).isFalse();
        assertThat(new Staff("v","c","运营",Set.of("manager")).canReview(row)).isTrue();
        assertThat(new Staff("v","d","运营",Set.of("manager")).canReview(row)).isFalse();
        assertThat(new Staff("v","c","采购",Set.of("manager")).canReview(row)).isFalse();
        row.put("stage","finance");
        assertThat(new Staff("v","c","财务",Set.of("finance")).canReview(row)).isTrue();
        row.put("status",APPROVED);
        assertThat(new Staff("v","c","财务",Set.of("finance")).canReview(row)).isFalse();
    }

    @Test void comparesOnlyCoordinatesWithCompatibleDatum() {
        var point=map("latitude",29.117,"longitude",110.479,"coord_system","gcj02");
        assertThat(DeliveryPolicy.distance(point,point,500)).isZero();
        assertThat(DeliveryPolicy.distance(Map.of(),point,500)).isNull();
        var remote=map("latitude",29.123,"longitude",110.479,"coord_system","gcj02");
        assertThatThrownBy(() -> DeliveryPolicy.distance(point,remote,500)).isInstanceOf(Api.Error.class).hasMessageContaining("范围");
        remote.put("coord_system","wgs84");
        assertThatThrownBy(() -> DeliveryPolicy.distance(point,remote,500)).isInstanceOf(Api.Error.class).hasMessageContaining("坐标系");
        remote.put("latitude",92);
        assertThatThrownBy(() -> DeliveryPolicy.distance(point,remote,500)).isInstanceOf(Api.Error.class);
    }
}
