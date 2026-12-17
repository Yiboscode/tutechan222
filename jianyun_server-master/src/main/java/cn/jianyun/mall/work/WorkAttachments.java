package cn.jianyun.mall.work;

import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.utils.Api.map;
import static cn.jianyun.mall.utils.Api.require;

/** Private evidence uses the existing image store. A link is committed in the business transaction. */
@Service
@RequiredArgsConstructor
public class WorkAttachments {
    public static final String FORM = "work_form";
    public static final String PHOTO = "work_photo";
    public static final String SIGNATURE = "work_signature";
    public static final Set<String> KINDS = Set.of(FORM, PHOTO, SIGNATURE);
    private final JdbcTemplate jdbc;
    private final WorkDirectory directory;

    public void requireUploader(Map<String,Object> user, String kind) {
        boolean permitted = FORM.equals(kind) ? directory.staff(user).active()
                : (PHOTO.equals(kind) || SIGNATURE.equals(kind)) && "rider".equals(user.get("role"));
        require(permitted, "FORBIDDEN", "当前岗位无法上传此类凭证", 403);
    }

    @Transactional(propagation = Propagation.MANDATORY)
    public void application(String actor, String id, List<String> files, boolean revision) {
        if (revision) {
            // Preserve history while revoking access to the images excluded from this revision.
            jdbc.update("UPDATE work_attachments SET active=0 WHERE application_id=?", id);
        }
        for (String file : new TreeSet<>(files)) bind(actor, file, FORM, id, null);
    }

    @Transactional(propagation = Propagation.MANDATORY)
    public void delivery(String rider, String order, String photo, String signature) {
        if (photo != null) bind(rider, photo, PHOTO, null, order);
        if (signature != null) bind(rider, signature, SIGNATURE, null, order);
    }

    private void bind(String actor, String file, String kind, String application, String order) {
        // Serialize competing documents on the upload itself. Use a current read on the link too.
        require(!jdbc.queryForList("""
                SELECT id FROM media WHERE id=? AND user_id=? AND kind=?
                  AND mime IN ('image/jpeg','image/png') FOR UPDATE
                """, file,actor,kind).isEmpty(), "MATERIAL", "仅能关联本人上传的对应类型凭证", 403);
        jdbc.update("""
                INSERT INTO work_attachments(media_id,application_id,order_id,purpose,created_at) VALUES(?,?,?,?,?)
                ON DUPLICATE KEY UPDATE media_id=media_id
                """,file,application,order,kind,now());
        var links = jdbc.queryForList("""
                SELECT application_id, order_id FROM work_attachments WHERE media_id=? FOR UPDATE
                """,file);
        require(links.size()==1 && java.util.Objects.equals(links.get(0).get("application_id"),application)
                && java.util.Objects.equals(links.get(0).get("order_id"),order),
                "MATERIAL_USED", "凭证已随另一份单据提交，请重新上传", 409);
        if (application != null) jdbc.update("UPDATE work_attachments SET active=1 WHERE media_id=?",file);
    }

    private Map<String,Object> signedOrder(Map<String,Object> user, String id) {
        var rows = jdbc.queryForList("""
                SELECT o.user_id,o.rider_id,o.city_id,p.receipt,p.returned_buckets,p.updated_at
                  FROM orders o JOIN delivery_proofs p ON o.id=p.order_id AND o.rider_id=p.rider_id
                 WHERE o.id=? AND p.phase='signed'
                """,id);
        require(!rows.isEmpty(), "NO_RECEIPT", "该订单暂无可查的签收回单",404);
        var row = rows.get(0);
        boolean own = user.get("id").equals(row.get("user_id"));
        boolean rider = "rider".equals(user.get("role")) && user.get("id").equals(row.get("rider_id"));
        boolean permitted = own || row.get("city_id").equals(user.get("city_id")) &&
                (rider || directory.staff(user).duties().contains("dispatcher"));
        require(permitted, "FORBIDDEN", "无权查看该签收回单",403);
        return row;
    }

    @Transactional(readOnly = true)
    public Map<String,Object> receipt(Map<String,Object> user, String id) {
        var row = signedOrder(user,id);
        var result = map("order_id",id,"receipt",row.get("receipt"),"returned_buckets",row.get("returned_buckets"),
                "signed_at",row.get("updated_at"));
        for (var file : jdbc.queryForList("SELECT media_id,purpose FROM work_attachments WHERE order_id=? AND active=1",id)) {
            result.put(PHOTO.equals(file.get("purpose")) ? "photo_id" : "signature_id",file.get("media_id"));
        }
        return result;
    }

    /** Never promote a work image to public media, even if another catalog object mentions its ID. */
    @Transactional(readOnly = true)
    public void requireViewer(Map<String,Object> user, String file) {
        var links = jdbc.queryForList("SELECT application_id,order_id FROM work_attachments WHERE media_id=? AND active=1", file);
        require(!links.isEmpty(), "FORBIDDEN", "凭证未关联或已被替换", 403);
        var link = links.get(0);
        if (link.get("order_id") != null) {
            signedOrder(user,link.get("order_id").toString());
            return;
        }
        var staff = directory.staff(user);
        var row = jdbc.queryForMap("""
                SELECT applicant_id,city_id,department,status,stage FROM work_applications WHERE id=?
                """,link.get("application_id"));
        boolean permitted = staff.active() && staff.city().equals(row.get("city_id")) &&
                (staff.id().equals(row.get("applicant_id")) || staff.canReview(row) ||
                        jdbc.queryForList("SELECT DISTINCT stage FROM work_actions WHERE application_id=? AND actor_id=?",
                                String.class,link.get("application_id"),staff.id()).stream()
                                .anyMatch(stage -> staff.holdsStage(stage) &&
                                        (!"manager".equals(stage) || staff.department().equals(row.get("department")))));
        require(permitted, "FORBIDDEN", "无权查看该审批凭证", 403);
    }
}
