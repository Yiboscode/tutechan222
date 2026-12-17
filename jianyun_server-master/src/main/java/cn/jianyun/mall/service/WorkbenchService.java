package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.WorkbenchMapper;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.AdminRows;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.ProductVo;
import cn.jianyun.mall.vo.WorkbenchVo;
import org.springframework.stereotype.Service;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static cn.jianyun.mall.utils.Api.*;

@Service
public class WorkbenchService {
    private final WorkbenchMapper mapper;
    private final ResponseMapper responses;
    private final DataStore db;
    private final ProductViews products;

    public WorkbenchService(WorkbenchMapper mapper, ResponseMapper responses, DataStore db, ProductViews products) {
        this.mapper = mapper;
        this.responses = responses;
        this.db = db;
        this.products = products;
    }

    public ApiResponse<PageVo<ProductVo>> products(Map<String, Object> user, String q, String status, int pageNumber, int size) {
        pagination(pageNumber, size, Integer.MAX_VALUE);
        query(SessionService.length(q) <= 100);
        String merchant = merchantId(user);
        String term = "%" + q + "%";
        long total = mapper.productCount(merchant, term, status);
        List<Map<String, Object>> rows = mapper.products(merchant, term, status, size, (long) (pageNumber - 1) * size);
        return page(responses.toViews(products.views(rows), ProductVo.class), total, pageNumber, size);
    }

    public ApiResponse<PageVo<WorkbenchVo.Inventory>> inventory(Map<String, Object> user) {
        return page(responses.toViews(mapper.inventory(merchantId(user)), WorkbenchVo.Inventory.class));
    }

    public AdminRows.MerchantVo profile(Map<String, Object> user) {
        Map<String, Object> merchant = mapper.merchant(merchantId(user));
        Map<String, Object> profile = db.object((String) merchant.remove("profile"));
        profile.putAll(merchant);
        profile.put("phone", user.get("phone"));
        return responses.merchant(profile);
    }

    public ApiResponse<PageVo<WorkbenchVo.Review>> reviews(Map<String, Object> user) {
        return page(mapper.reviews(merchantId(user)).stream().map(this::review).toList());
    }

    private WorkbenchVo.Review review(Map<String, Object> row) {
        Map<String, Object> review = db.object((String) row.get("review"));
        Map<Object, String> names = new LinkedHashMap<>();
        if (db.decode((String) row.get("items")) instanceof List<?> items) {
            for (Object item : items) {
                Map<?, ?> product = (Map<?, ?>) item;
                names.put(product.get("product_id"), (String) product.get("name"));
            }
        }
        review.put("order_id", row.get("id"));
        review.put("product_names", names.values());
        return responses.toView(review, WorkbenchVo.Review.class);
    }

    public WorkbenchVo.Overview overview(Map<String, Object> user) {
        Map<String, Object> row = mapper.merchantOverview(merchantId(user));
        return new WorkbenchVo.Overview(earnings(user), number(row.get("order_count")), number(row.get("pending_orders")),
                number(row.get("product_count")), number(row.get("revenue_cents")));
    }

    public WorkbenchVo.Earnings earnings(Map<String, Object> user) {
        Owner owner = owner(user);
        String referral = "referral".equals(owner.type()) ? null : (String) user.get("id");
        Map<String, Object> row = mapper.earnings(owner.type(), owner.id(), referral);
        long balance = number(row.get("balance_cents"));
        long held = number(row.get("held_cents"));
        return new WorkbenchVo.Earnings(balance, held, Math.max(0, balance - held), Math.max(0, -balance),
                number(row.get("paid_out_cents")), owner.type(), owner.id());
    }

    public ApiResponse<PageVo<WorkbenchVo.Ledger>> ledgers(Map<String, Object> user) {
        Owner owner = owner(user);
        return page(responses.toViews(mapper.ledgers(owner.type(), owner.id()), WorkbenchVo.Ledger.class));
    }

    public List<AdminRows.WithdrawalVo> withdrawals(Map<String, Object> user) {
        Owner owner = owner(user);
        List<Map<String, Object>> rows = mapper.withdrawals(owner.type(), owner.id(), (String) user.get("id"));
        rows.forEach(row -> { if (row.get("note") == null) row.put("note", ""); });
        return responses.toViews(rows, AdminRows.WithdrawalVo.class);
    }

    public ApiResponse<PageVo<WorkbenchVo.Compensation>> compensations() {
        return page(responses.toViews(mapper.compensations(), WorkbenchVo.Compensation.class));
    }

    private String merchantId(Map<String, Object> user) {
        require("merchant".equals(user.get("role")), "FORBIDDEN", "当前角色无权执行此操作", 403);
        return (String) user.get("merchant_id");
    }

    private Owner owner(Map<String, Object> user) {
        return switch ((String) user.get("role")) {
            case "merchant" -> new Owner("merchant", (String) user.get("merchant_id"));
            case "store" -> new Owner("store", (String) user.get("store_id"));
            default -> new Owner("referral", (String) user.get("id"));
        };
    }

    private record Owner(String type, String id) {}
}
