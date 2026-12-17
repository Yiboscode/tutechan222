package cn.jianyun.mall.service;

import java.util.Set;
import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.RegistrationMapper;
import cn.jianyun.mall.utils.Api;
import org.springframework.stereotype.Service;

import java.util.HashSet;
import java.util.Map;
import java.util.Objects;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.utils.Api.*;

@Service
public class RegistrationRelations {
    private final RegistrationMapper mapper;
    private final DataStore db;

    RegistrationRelations(RegistrationMapper mapper, DataStore db) {
        this.db = db;
        this.mapper = mapper;
    }

    public Object resolveReferrer(String code) {
        Map<String, Object> row = mapper.findActiveReferrer(code);
        require(row != null, "REFERRAL", "推荐码不存在或推荐人尚未加入营销体系");
        Set<Object> seen = new HashSet<>();
        for (Map<String, Object> cursor = row; cursor != null && cursor.get("referrer_id") != null;
                cursor = mapper.findReferrerLink(cursor.get("referrer_id"))) {
            require(seen.add(cursor.get("id")), "REFERRAL_CYCLE", "推荐关系不能形成循环");
        }
        return row.get("id");
    }

    public Map<String, Object> bindCustomer(Object user, String code, boolean strict) {
        if (code.isEmpty() && !strict) return null;
        Map<String, Object> buyer = mapper.lockCustomer(user);
        Map<String, Object> seller = code.matches("[A-Za-z0-9_-]{4,40}") ? mapper.findSalesperson(code) : null;
        try {
            require(buyer != null, "NOT_FOUND", "用户不存在", 404);
            require("user".equals(buyer.get("role")), "SALES_BIND_ROLE", "仅消费者账号可以绑定专属业务员", 403);
            require(seller != null, "SALES_CODE", "客户码无效或业务员尚未加入营销体系", 404);
            require(!Objects.equals(user, seller.get("id")), "SALES_SELF", "不能绑定自己的客户码", 409);
        } catch (Api.Error e) {
            if (strict) throw e;
            return null;
        }
        Object current = buyer.get("sales_user_id");
        if (current != null) {
            Map<String, Object> referrer = mapper.findSalespersonById(current);
            return map("status", current.equals(seller.get("id")) ? "already" : "kept", "changed", false, "sales_user", referrer);
        }
        mapper.bindSalesperson(seller.get("id"), now(), user);
        db.audit(user, "marketing.customer_bind", "user", user, map("sales_user_id", seller.get("id")));
        return map("status", "bound", "changed", true, "sales_user", seller);
    }
}
