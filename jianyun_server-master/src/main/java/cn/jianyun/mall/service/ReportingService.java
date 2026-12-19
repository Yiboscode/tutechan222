package cn.jianyun.mall.service;

import java.util.List;
import java.util.Map;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.ReportResponses.ReportVo;
import cn.jianyun.mall.vo.ReportResponses.OverviewVo;
import cn.jianyun.mall.vo.ReportResponses.FinanceVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.mapper.ReportingMapper;
import cn.jianyun.mall.utils.Api;
import cn.jianyun.mall.utils.CsvText;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Service;

import java.time.*;
import java.time.format.DateTimeParseException;
import cn.jianyun.mall.vo.ReportResponses.DailyVo;
import cn.jianyun.mall.vo.ReportResponses.ProductSalesVo;
import cn.jianyun.mall.vo.ReportResponses.SummaryVo;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.utils.Api.*;

@Service
public class ReportingService {
    private static final ZoneOffset REPORT_ZONE = ZoneOffset.ofHours(8);
    private final ReportingMapper mapper;
    private final ResponseMapper responseMapper;
    private final SessionService auth;

    public ReportingService(ReportingMapper mapper, SessionService auth, ResponseMapper responseMapper) {
        this.responseMapper = responseMapper;
        this.mapper = mapper;
        this.auth = auth;
    }

    public ApiResponse<ReportVo> reports(String from, String to,
                   String city,
                   HttpServletRequest request, HttpServletResponse response) {
        auth.admin(request, response);
        return data(report(from, to, city));
    }

    public ApiResponse<OverviewVo> overview(HttpServletRequest request, HttpServletResponse response) {
        auth.admin(request, response);
        return data(new OverviewVo(report("", "", ""), mapper.productCount(),
                mapper.merchantCount(),
                mapper.pendingProductCount(),
                mapper.pendingRefundCount()));
    }

    public ApiResponse<FinanceVo> finance(HttpServletRequest request, HttpServletResponse response) {
        auth.admin(request, response);
        return data(new FinanceVo(
                mapper.platformBalance(),
                mapper.heldWithdrawals(),
                mapper.unallocatedBalance(),
                mapper.totalPaid(),
                mapper.totalRefunded(),
                mapper.ledgerBalance()));
    }

    public String export(String module, String from, String to, String city, String query, String status,
                         HttpServletRequest request, HttpServletResponse response) {
        auth.admin(request, response);
        StringBuilder csv = new StringBuilder("\ufeff");
        switch (module) {
            case "reports", "users-report" -> {
                SummaryVo summary = report(from, to, city).summary();
                CsvText.row(csv, "order_count", "paid_cents", "revenue_cents", "refunded_cents", "purchasing_users",
                        "user_count", "active_users", "sales_count");
                CsvText.row(csv, summary.orderCount(), summary.paidCents(), summary.revenueCents(), summary.refundedCents(),
                        summary.purchasingUsers(), summary.userCount(), summary.activeUsers(), summary.salesCount());
            }
            case "sales" -> {
                List<ProductSalesVo> rows = report(from, to, city).products();
                if (rows.isEmpty()) {
                    CsvText.row(csv, "no_matching_records");
                } else {
                    CsvText.row(csv, "id", "name", "category", "quantity", "revenue_cents");
                    for (ProductSalesVo row : rows) {
                        CsvText.row(csv, safe(row.id()), safe(row.name()), safe(row.category()), row.quantity(), row.revenueCents());
                    }
                }
            }
            case "products" -> rows(csv, mapper.exportProducts(city, query, status),
                    "id", "name", "category", "city_id", "merchant_id", "price_cents", "stock", "status", "sales_count");
            case "orders" -> {
                ReportRange range = range(from, to);
                rows(csv, mapper.exportOrders(range.lower(), range.upper(), city, status),
                        "number", "kind", "city_id", "merchant_id", "store_id", "total_cents", "paid_cents", "status", "created_at");
            }
            case "finance" -> {
                ReportRange range = range(from, to);
                rows(csv, mapper.exportFinance(range.lower(), range.upper(), city),
                        "id", "event_key", "order_id", "owner_type", "owner_id", "amount_cents", "kind", "note", "created_at");
            }
            case "users" -> rows(csv, mapper.exportUsers(city, query), "id", "name", "role", "city_id", "tier", "active", "created_at");
            default -> throw new Api.Error("EXPORT_MODULE", "不支持的导出模块", 404);
        }
        return csv.toString();
    }

    private static String safe(String value) { return value == null ? "" : CsvText.safeCell(value, "=+-@＝＋－＠"); }

    private static void rows(StringBuilder csv, List<Map<String, Object>> rows, String... columns) {
        if (rows.isEmpty()) {
            CsvText.row(csv, "no_matching_records");
            return;
        }
        CsvText.row(csv, (Object[]) columns);
        for (Map<String, Object> row : rows) {
            Object[] fields = new Object[columns.length];
            for (int index = 0; index < fields.length; index++) {
                Object field = row.get(columns[index]);
                fields[index] = field instanceof String text ? safe(text) : field;
            }
            CsvText.row(csv, fields);
        }
    }

    record ReportRange(long lower, long upper) {}

    static ReportRange range(String from, String to) {
        long lower = from.isEmpty() ? 0 : boundary(from, false);
        long upper = to.isEmpty() ? now() + 1 : boundary(to, true);
        require(lower < upper, "DATE", "开始日期不得晚于结束日期");
        return new ReportRange(lower, upper);
    }

    private ReportVo report(String from, String to, String city) {
        ReportRange range = range(from, to);
        long lower = range.lower();
        long upper = range.upper();
        Map<String, Object> summary = mapper.orderSummary(lower, upper, city);
        summary.put("user_count", mapper.createdUsers(lower, upper, city));
        summary.put("active_users", mapper.activeUsers(lower, upper, city));
        List<Map<String, Object>> daily = mapper.dailyOrders(lower, upper, city);
        List<Map<String, Object>> products = mapper.productSales(lower, upper, city);
        summary.put("sales_count", products.stream().mapToLong(p -> number(p.get("quantity"))).sum());
        SummaryVo totals = responseMapper.toView(summary, SummaryVo.class);
        return new ReportVo(totals, totals, responseMapper.toViews(daily, DailyVo.class),
                responseMapper.toViews(products, ProductSalesVo.class), from, to, city);
    }

    // A date includes its entire local day. Explicit timestamps delimit [from, to).
    private static long boundary(String input, boolean upper) {
        try {
            if (input.length() == 10) {
                LocalDate day = LocalDate.parse(input);
                return (upper ? day.plusDays(1) : day).atStartOfDay().toEpochSecond(REPORT_ZONE);
            }
            String normalized = input.replace(' ', 'T');
            Instant instant;
            try {
                instant = OffsetDateTime.parse(normalized).toInstant();
            } catch (DateTimeParseException e) {
                instant = LocalDateTime.parse(normalized).toInstant(REPORT_ZONE);
            }
            // Event times are stored as whole Unix seconds.
            return instant.getEpochSecond() + (instant.getNano() == 0 ? 0 : 1);
        } catch (DateTimeException e) {
            throw new Api.Error("DATE", "请输入 YYYY-MM-DD 或 ISO 日期时间", 400);
        }
    }
}
