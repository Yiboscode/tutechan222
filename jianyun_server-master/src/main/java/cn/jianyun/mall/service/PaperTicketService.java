package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.AuditMapper;
import cn.jianyun.mall.mapper.PaperTicketBatchMapper;
import cn.jianyun.mall.mapper.PaperTicketMapper;
import cn.jianyun.mall.mapper.PaperTicketReadMapper;
import cn.jianyun.mall.model.Audit;
import cn.jianyun.mall.model.PaperTicket;
import cn.jianyun.mall.model.PaperTicketBatch;
import cn.jianyun.mall.model.PaperTicketBatchDetail;
import cn.jianyun.mall.model.PaperTicketDetail;
import cn.jianyun.mall.request.PaperTicketRequests;
import cn.jianyun.mall.utils.Api;
import cn.jianyun.mall.utils.CsvText;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.PaperTicketResponses.*;
import com.baomidou.mybatisplus.core.toolkit.Wrappers;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.web.util.HtmlUtils;
import org.springframework.core.io.ClassPathResource;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.*;

@Service
@RequiredArgsConstructor
public class PaperTicketService {
    private static final int MAX_BATCH = 500;
    private static final Pattern SERIAL = Pattern.compile("TY([0-9]{8,12})");
    private static final Map<String, String> STATUSES = Map.of("issued", "未使用", "redeemed", "已核销", "void", "已作废");
    private static final Map<String, String> ROLES = Map.of("admin", "管理员", "store", "门店", "rider", "送水员");
    private static final DateTimeFormatter STAMP = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm").withZone(ZoneOffset.ofHours(8));
    private static final String TERMS = """
            本票仅限兑换票面指定规格产品，一票一桶。
            送水时请将本票交给送水员扫码核销，核销后即失效，复印无效。
            请妥善保管本票。""";

    private final DataStore db;
    private final OrderService orders;
    private final PaperTicketReadMapper read;
    private final PaperTicketMapper tickets;
    private final PaperTicketBatchMapper batches;
    private final AuditMapper audit;
    private final PromotionCodes qr;

    public void requireStaff(Map<String, Object> user) {
        require(Set.of("store", "rider").contains(user.get("role")), "FORBIDDEN", "当前角色无权执行此操作", 403);
    }

    public Lookup lookup(Map<String, Object> user, String code) {
        requireStaff(user);
        query(SessionService.length(code) <= 64);
        PaperTicketDetail row = byCode(code, false);
        Api.Error error = problem(user, row);
        if (error != null && error.status() == 403) throw error;
        return new Lookup(view(row), error == null, error == null ? "" : error.getMessage());
    }

    public Redemption redeem(Map<String, Object> user, PaperTicketRequests.Redeem request) {
        requireStaff(user);
        request.validate();
        String note = request.note();
        String userId = PaymentService.userId(user);
        return db.transaction(() -> {
            PaperTicketDetail row = byCode(request.code(), true);
            if ("redeemed".equals(row.getStatus()) && userId.equals(row.getRedeemedBy())) {
                return new Redemption(view(row), true, used(row));
            }
            Api.Error error = problem(user, row);
            if (error != null) throw error;
            int changed = tickets.update(null, Wrappers.<PaperTicket>lambdaUpdate().eq(PaperTicket::getId, row.getId())
                    .eq(PaperTicket::getStatus, "issued").set(PaperTicket::getStatus, "redeemed").set(PaperTicket::getRedeemedAt, now())
                    .set(PaperTicket::getRedeemedBy, userId).set(PaperTicket::getRedeemNote, note));
            require(changed == 1, "PAPER_TICKET_USED", "这张水票刚刚已被核销", 409);
            db.audit(userId, "paper_ticket.redeem", "paper_ticket", row.getId(), map("serial", serial(row.getSeq()), "by", "code"));
            return new Redemption(view(byId(row.getId(), false)), false, null);
        });
    }

    public Options options() {
        return new Options(read.stores(), read.products(), MAX_BATCH, TERMS, qrStatus());
    }

    public Batch create(String admin, PaperTicketRequests.Batch request) {
        request.validate();
        String storeId = request.storeId();
        String productId = request.productId();
        long quantity = request.quantity();
        String hotline = request.hotline();
        String terms = request.terms(TERMS);
        String note = request.note();
        String key = request.idempotencyKey();
        String hash = key == null ? null : orders.payloadHash(map("store_id",storeId,"product_id",productId,
                "quantity",quantity,"hotline",hotline,"terms",terms,"note",note));
        return db.transaction(() -> {
            if (key != null) {
                var saved = orders.replay("paper_issue",admin,key,hash);
                if (saved != null) return view(batch((String) saved.get("id")),null);
            }
            StoreOption store = read.activeStore(storeId);
            require(store != null, "STORE", "门店不存在或已停用", 404);
            ProductOption product = read.approvedWater(productId);
            require(product != null, "PAPER_TICKET_PRODUCT", "请选择已上架的桶装水商品", 409);
            require(store.cityId().equals(product.cityId()), "CITY_SCOPE", "桶装水商品与门店不在同一城市", 409);
            long first = read.nextSequence();
            long time = now();
            PaperTicketBatch batch = new PaperTicketBatch();
            batch.setId(uid("ptb_"));
            batch.setStoreId(storeId);
            batch.setProductId(productId);
            batch.setStoreName(store.name());
            batch.setProductName(product.name());
            batch.setQuantity(quantity);
            batch.setFirstSeq(first);
            batch.setHotline(hotline);
            batch.setTerms(terms);
            batch.setNote(note);
            batch.setCreatedBy(admin);
            batch.setCreatedAt(time);
            batches.insert(batch);
            for (int index = 0; index < quantity; index++) {
                PaperTicket ticket = new PaperTicket();
                ticket.setId(uid("pt_"));
                ticket.setBatchId(batch.getId());
                ticket.setSeq(first + index);
                ticket.setCode(newCode());
                ticket.setStoreId(storeId);
                ticket.setProductId(productId);
                ticket.setCreatedAt(time);
                tickets.insert(ticket);
            }
            db.audit(admin, "paper_ticket.batch_create", "paper_ticket_batch", batch.getId(),
                    map("store_id", storeId, "product_id", productId, "quantity", quantity, "first_serial", serial(first)));
            if (key != null) orders.saveReplay("paper_issue",admin,key,hash,map("id",batch.getId()));
            return view(batch(batch.getId()), null);
        });
    }

    public PageVo<Batch> batches(String storeId, int page, int size) {
        pagination(page, size, 100);
        return new PageVo<>(read.batches(storeId, size, (long) (page - 1) * size).stream().map(row -> view(row, null)).toList(),
                read.countBatches(storeId), page, size);
    }

    public PageVo<Ticket> tickets(String batchId, String status, String search, int page, int size) {
        pagination(page, size, 200);
        query(SessionService.length(search) <= 40);
        Long number = null;
        if (!search.isEmpty()) {
            Matcher matcher = SERIAL.matcher(search.strip().toUpperCase(Locale.ROOT));
            require(matcher.matches(), "PAPER_TICKET_SERIAL", "请输入完整水票编号，例如 TY00000012");
            number = Long.valueOf(matcher.group(1));
        }
        return new PageVo<>(read.tickets(batchId, status, number, size, (long) (page - 1) * size).stream().map(PaperTicketService::view).toList(),
                read.countTickets(batchId, status, number), page, size);
    }

    public Ticket voidTicket(String admin, String id, String reason) {
        return db.transaction(() -> {
            PaperTicketDetail row = byId(id, true);
            if ("void".equals(row.getStatus())) return view(row);
            require("issued".equals(row.getStatus()), "PAPER_TICKET_USED",
                    "redeemed".equals(row.getStatus()) ? used(row) : "水票状态不能作废", 409);
            voidIssued(admin, reason, id, null);
            db.audit(admin, "paper_ticket.void", "paper_ticket", id, map("serial", serial(row.getSeq()), "reason", reason));
            return view(byId(id, false));
        });
    }

    public Batch voidBatch(String admin, String id, String reason) {
        return db.transaction(() -> {
            batch(id);
            int count = voidIssued(admin, reason, null, id);
            db.audit(admin, "paper_ticket.batch_void", "paper_ticket_batch", id, map("count", count, "reason", reason));
            return view(batch(id), count);
        });
    }

    private int voidIssued(String admin, String reason, String id, String batch) {
        return tickets.update(null, Wrappers.<PaperTicket>lambdaUpdate()
                .eq(id != null, PaperTicket::getId, id).eq(batch != null, PaperTicket::getBatchId, batch)
                .eq(PaperTicket::getStatus, "issued").set(PaperTicket::getStatus, "void").set(PaperTicket::getVoidedAt, now())
                .set(PaperTicket::getVoidedBy, admin).set(PaperTicket::getVoidReason, reason));
    }

    public PromotionCodes.CodeImage image(String id) {
        PaperTicket row = tickets.selectById(id);
        require(row != null, "PAPER_TICKET_NOT_FOUND", "水票不存在", 404);
        return qr.image(PromotionCodes.Kind.PAPER, row.getCode(), true);
    }

    public record Export(String name, String csv) {}

    public Export export(String batchId) {
        Batch batch = view(batch(batchId), null);
        List<PaperTicketDetail> rows = read.tickets(batchId, "", null, null, 0);
        PromotionCodes.Kind kind = PromotionCodes.Kind.PAPER;
        boolean link = "link".equals(qr.source());
        StringBuilder csv = new StringBuilder("\ufeff");
        CsvText.row(csv, "编号", "二维码内容", "小程序页面", "普通二维码链接", "门店", "商品", "状态");
        for (PaperTicketDetail row : rows) {
            CsvText.row(csv, serial(row.getSeq()), kind.prefix + "=" + row.getCode(), kind.page, link ? qr.link(kind, row.getCode()) : "",
                    CsvText.safeCell(row.getStoreName()), CsvText.safeCell(row.getProductName()), status(row.getStatus()));
        }
        return new Export("paper-tickets-" + batch.firstSerial() + "-" + batch.lastSerial() + ".csv", csv.toString());
    }

    public record PrintPage(String html, String nonce) {}
    private record PrintData(Batch batch, List<PaperTicketDetail> rows, long opened) {}

    public PrintPage print(String admin, String batchId, String layout) throws IOException {
        query(Set.of("ticket", "label").contains(layout));
        QrStatus status = qrStatus();
        PrintData data = db.transaction(() -> {
            Batch batch = view(batch(batchId), null);
            List<PaperTicketDetail> rows = read.tickets(batchId, "issued", null, null, 0);
            long opened = audit.selectCount(Wrappers.<Audit>lambdaQuery()
                    .eq(Audit::getAction, "paper_ticket.print").eq(Audit::getEntityId, batchId));
            db.audit(admin, "paper_ticket.print", "paper_ticket_batch", batchId, map("layout", layout, "tickets", rows.size()));
            return new PrintData(batch, rows, opened);
        });
        String nonce = SessionService.random(16);
        String css = new ClassPathResource("paper-tickets/print.css").getContentAsString(StandardCharsets.UTF_8);
        Batch batch = data.batch();
        String base = "/mall-api/admin/paper-tickets/batches/" + esc(batchId) + "/print?layout=";
        StringBuilder notes = new StringBuilder();
        if (!status.warning().isEmpty()) notes.append("<p class=\"warn\" role=\"alert\">").append(esc(status.warning())).append("</p>");
        if (data.opened() > 0) notes.append("<p class=\"warn\">本批次此前已打开打印页 ").append(data.opened())
                .append(" 次。重复印刷会产生同号水票，先核销的一张有效，另一张会被拒绝。</p>");
        if (!status.hint().isEmpty()) notes.append("<p class=\"hint\">").append(esc(status.hint())).append("</p>");
        String summary = "%s · %s · %s 至 %s，可打印 %d 张".formatted(
                esc(batch.storeName()), esc(batch.productName()), batch.firstSerial(), batch.lastSerial(), data.rows().size());
        long skipped = batch.quantity() - data.rows().size();
        if (skipped != 0) summary += "（已核销或作废的 " + skipped + " 张不再打印）";
        String current = " aria-current=\"page\"";
        boolean label = "label".equals(layout);
        String html = """
                <!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
                <title>纸质水票 %s-%s</title><style>%s</style></head><body>
                <header class="bar"><h1>纸质水票打印</h1><p>%s</p>
                <a href="%sticket"%s>整张水票</a><a href="%slabel"%s>只打二维码标签</a>
                <button type="button" id="print"%s>打印</button>%s</header>%s
                <script nonce="%s">document.getElementById("print").addEventListener("click",function(){window.print()})</script></body></html>
                """.formatted(batch.firstSerial(), batch.lastSerial(), css, summary, base, label ? "" : current,
                base, label ? current : "", status.source() == null || data.rows().isEmpty() ? " disabled" : "",
                notes, printTickets(data, status, label), nonce);
        return new PrintPage(html, nonce);
    }

    private String printTickets(PrintData data, QrStatus status, boolean label) {
        if (status.source() == null) return "<div class=\"empty\">二维码服务未配置，暂时无法打印。</div>";
        if (data.rows().isEmpty()) return "<div class=\"empty\">本批次没有未使用的水票。</div>";
        StringBuilder html = new StringBuilder(label ? "<main class=\"labels\">" : "<main class=\"sheet\">");
        Batch batch = data.batch();
        String store = esc(batch.storeName());
        String product = esc(batch.productName());
        for (PaperTicketDetail row : data.rows()) {
            String number = serial(row.getSeq());
            String image = "<img src=\"/mall-api/admin/paper-tickets/" + esc(row.getId()) + "/qr\" alt=\"水票二维码 " + number + "\">";
            if (label) {
                html.append("<div class=\"label\">").append(image).append("<b>").append(number).append("</b><span>")
                        .append(store).append("</span></div>");
            } else {
                html.append("""
                        <article class="ticket"><section class="customer">
                        <div class="head"><b>%s</b><span>客户联</span></div>
                        <div class="main"><div class="product">%s</div><div class="face">一票壹桶</div>
                        <p class="terms">%s</p></div><div class="foot"><b class="serial">%s</b><span>%s</span></div></section>
                        <section class="verify"><h2>核销联</h2><div class="serial">%s</div>
                        <div class="qr">%s</div><small>核对两联票号一致后扫码</small>
                        <div class="line">送水员<i></i>日期<i></i></div><div class="line">管理员<i></i></div></section></article>
                        """.formatted(store, product, esc(batch.terms()), number,
                        batch.hotline().isEmpty() ? "" : "订水热线 " + esc(batch.hotline()), number, image));
            }
        }
        return html.append("</main>").toString();
    }

    private QrStatus qrStatus() {
        String source = qr.source();
        String env = "wxacode".equals(source) ? qr.wxEnvironment() : null;
        String warning = "";
        String hint = "";
        if (source == null) {
            warning = "二维码服务未配置：请在服务器配置小程序 AppID/AppSecret，或配置 MALL_PUBLIC_BASE_URL 并安装 qrcode 组件。";
        } else if (env != null && !"release".equals(env)) {
            warning = "当前生成的是" + ("trial".equals(env) ? "体验" : "开发") + "版小程序码，小程序正式发布后扫码会打不开。正式印刷前请发布小程序、删除 WECHAT_WXACODE_ENV（或设为 release），再重新打开打印页。";
        } else if ("link".equals(source)) {
            hint = "当前为普通链接二维码：员工在小程序里点“扫码核销纸质水票”即可识别；若希望用微信扫一扫直接打开小程序，需在微信公众平台配置“扫普通链接二维码打开小程序”。";
        }
        return new QrStatus(source, env, source != null && warning.isEmpty(), warning, hint);
    }

    private PaperTicketBatchDetail batch(String id) {
        PaperTicketBatchDetail row = read.batch(id);
        require(row != null, "NOT_FOUND", "水票批次不存在", 404);
        return row;
    }

    private PaperTicketDetail byId(String id, boolean lock) {
        PaperTicketDetail row = read.find(id, null, lock);
        require(row != null, "PAPER_TICKET_NOT_FOUND", "水票不存在", 404);
        return row;
    }

    private PaperTicketDetail byCode(String code, boolean lock) {
        require(PromotionCodes.valid(code), "PAPER_TICKET_CODE", "二维码内容无效，请扫描本平台打印的纸质水票");
        PaperTicketDetail row = read.find(null, code, lock);
        require(row != null, "PAPER_TICKET_NOT_FOUND", "没有找到这张水票，请确认是本平台打印的纸质水票", 404);
        return row;
    }

    private static Api.Error problem(Map<String, Object> user, PaperTicketDetail row) {
        if ("store".equals(user.get("role")) && !Objects.equals(row.getStoreId(), user.get("store_id"))) {
            return new Api.Error("PAPER_TICKET_STORE", "这张水票由「" + row.getStoreName() + "」发放，只能由该门店或本城送水员核销", 403);
        }
        if ("rider".equals(user.get("role")) && !Objects.equals(row.getCityId(), user.get("city_id"))) {
            return new Api.Error("PAPER_TICKET_CITY", "这张水票不属于您所在城市的门店，不能核销", 403);
        }
        if ("void".equals(row.getStatus())) {
            String reason = Objects.toString(row.getVoidReason(), "");
            return new Api.Error("PAPER_TICKET_VOID", "这张水票已作废" + (reason.isEmpty() ? "" : "：" + reason), 409);
        }
        if ("redeemed".equals(row.getStatus())) return new Api.Error("PAPER_TICKET_USED", used(row), 409);
        if (!row.isStoreActive()) return new Api.Error("PAPER_TICKET_STORE_INACTIVE", "发放门店已停用，这张水票暂不能核销，请联系平台处理", 409);
        return null;
    }

    private static String used(PaperTicketDetail row) {
        String time = row.getRedeemedAt() == null ? "" : STAMP.format(Instant.ofEpochSecond(row.getRedeemedAt()));
        String role = ROLES.getOrDefault(Objects.toString(row.getRedeemedByRole(), ""), "");
        String name = Objects.toString(row.getRedeemedByName(), "");
        return "这张水票已于 " + time + " 由" + role + "「" + (name.isEmpty() ? "未知" : name) + "」核销，不能重复使用";
    }

    private static Ticket view(PaperTicketDetail row) {
        return new Ticket(row.getId(), serial(row.getSeq()), row.getBatchId(), row.getStatus(), status(row.getStatus()), row.getStoreId(),
                row.getStoreName(), row.getProductId(), row.getProductName(), row.getRedeemedAt(), row.getRedeemedByName(), row.getRedeemedByRole(),
                row.getRedeemNote(), row.getVoidedAt(), row.getVoidReason(), row.getCreatedAt());
    }

    private static Batch view(PaperTicketBatchDetail row, Integer voided) {
        return new Batch(row.getId(), row.getStoreId(), row.getProductId(), row.getStoreName(), row.getProductName(), row.getQuantity(), row.getFirstSeq(),
                row.getHotline(), row.getTerms(), row.getNote(), row.getCreatedBy(), row.getCreatedAt(), row.getCreatedByName(), row.getRedeemedCount(),
                row.getVoidCount(), serial(row.getFirstSeq()), serial(row.getFirstSeq() + row.getQuantity() - 1),
                row.getQuantity() - row.getRedeemedCount() - row.getVoidCount(), voided);
    }

    private static String newCode() {
        String code;
        do {
            code = SessionService.random(12);
        } while (!Character.isLetterOrDigit(code.charAt(0)));
        return code;
    }

    private static String serial(long sequence) { return String.format(Locale.ROOT, "TY%08d", sequence); }
    private static String status(String status) { return STATUSES.getOrDefault(status, status); }
    private static String esc(String value) { return HtmlUtils.htmlEscape(Objects.toString(value, ""), "UTF-8"); }
}
