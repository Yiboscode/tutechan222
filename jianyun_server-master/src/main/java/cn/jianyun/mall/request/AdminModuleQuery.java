package cn.jianyun.mall.request;

import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.utils.Api;

public record AdminModuleQuery(String module, String search, String status, String city, String tier, int page, int size) {
    public AdminModuleQuery {
        Api.pagination(page, size, Integer.MAX_VALUE);
        Api.query(SessionService.length(search) <= 100 && tier.matches("|[0-5]|set"));
    }

    public String term() { return "%" + search + "%"; }

    public long offset() { return (long) (page - 1) * size; }
}
