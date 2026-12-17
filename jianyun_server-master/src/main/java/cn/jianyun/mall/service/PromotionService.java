package cn.jianyun.mall.service;

import cn.jianyun.mall.mapper.PromotionMapper;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.PromotionResponses.*;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.Collection;
import java.util.List;
import java.util.Map;
import java.util.Objects;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.utils.Api.*;

@Service
@RequiredArgsConstructor
public class PromotionService {
    private static final ZoneOffset CHINA = ZoneOffset.ofHours(8);
    private final PromotionCodes codes;
    private final PromotionMapper mapper;

    public Qr qrcode(Map<String, Object> user, String type) {
        query(List.of("company", "customer", "referral").contains(type));
        PromotionCodes.Kind kind;
        String code, owner = null;
        if ("company".equals(type)) {
            kind = PromotionCodes.Kind.COMPANY;
            code = "home";
        } else {
            require(user.get("tier") != null, "MARKETING_REQUIRED", "加入营销体系后才有个人推荐码与客户码", 403);
            requireMarketing(user);
            kind = "customer".equals(type) ? PromotionCodes.Kind.CUSTOMER : PromotionCodes.Kind.REFERRAL;
            code = (String) user.get("referral_code");
            owner = (String) user.get("name");
        }
        PromotionCodes.CodeImage image = codes.image(kind, code, true);
        return new Qr(type, kind.title, kind.note, kind.prefix + "=" + code, kind.page, image.source(), image.dataUrl(),
                "link".equals(image.source()) ? codes.link(kind, code) : null, owner);
    }

    public Performance performance(Map<String, Object> user) {
        requireMarketing(user);
        String id = (String) user.get("id");
        long monthStart = LocalDate.now(CHINA).withDayOfMonth(1).atStartOfDay().toEpochSecond(CHINA);
        Sales sales = mapper.sales(id, monthStart);
        List<Month> trend = mapper.trend(id, now() - 190L * 86400);
        return new Performance(mapper.customerCount(id), mapper.teamCount(id), sales.orderCount(), sales.salesCents(),
                sales.buyerCount(), sales.completedOrderCount(), sales.completedSalesCents(), sales.monthOrderCount(),
                sales.monthSalesCents(), mapper.commission(id), trend.subList(Math.max(0, trend.size() - 6), trend.size()));
    }

    public PageVo<Customer> customers(Map<String, Object> user, int page, int size) {
        requireMarketing(user);
        pagination(page, size, 100);
        String id = (String) user.get("id");
        List<Customer> items = mapper.customers(id, size, (long) (page - 1) * size).stream()
                .map(row -> new Customer(row.id(), maskName(row.name()), maskPhone(row.phone()), row.boundAt(),
                        row.orderCount(), row.salesCents())).toList();
        return new PageVo<>(items, mapper.customerCount(id), page, size);
    }

    public Redemptions redemptions(Map<String, Object> user, int page, int size) {
        requireStore(user);
        pagination(page, size, 100);
        String id = (String) user.get("store_id");
        long today = LocalDate.now(CHINA).atStartOfDay().toEpochSecond(CHINA);
        List<Redemption> items = mapper.redemptions(id, size, (long) (page - 1) * size).stream()
                .map(row -> new Redemption(row.batchId(), row.quantity(), row.createdAt(), maskName(row.name()), maskPhone(row.phone()),
                        Objects.toString(row.staffName(), ""), role(row.actorRole()))).toList();
        return new Redemptions(items, mapper.redemptionCount(id), page, size, mapper.redemptionStats(id, today));
    }

    public void requireStore(Map<String, Object> user) {
        require("store".equals(user.get("role")), "FORBIDDEN", "当前角色无权执行此操作", 403);
    }

    private static void requireMarketing(Map<String, Object> user) {
        require("admin".equals(user.get("role")) || user.get("permissions") instanceof Collection<?> list && list.contains("marketing.self"),
                "PERMISSION", "当前等级尚无此权限", 403);
    }

    private static String role(String value) {
        return switch (Objects.toString(value, "")) {
            case "store" -> "门店";
            case "rider" -> "送水员";
            default -> "客户自助（旧流程）";
        };
    }

    private static String maskName(String value) {
        if (value == null || value.isEmpty()) return "";
        return value.substring(0, value.offsetByCodePoints(0, 1))
                + "*".repeat(Math.max(1, value.codePointCount(0, value.length()) - 1));
    }

    private static String maskPhone(String value) {
        return value == null || value.length() < 7 ? "***" : value.substring(0, 3) + "****" + value.substring(value.length() - 4);
    }
}
