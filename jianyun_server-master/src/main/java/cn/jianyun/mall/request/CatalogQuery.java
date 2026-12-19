package cn.jianyun.mall.request;

import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.utils.Api;

public record CatalogQuery(String city, String category, String search, int page, int size) {
    public CatalogQuery {
        Api.pagination(page, size, 100000);
        Api.query(SessionService.length(search) <= 100);
    }

    public String term() { return "%" + search.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"; }

    public long offset() { return (long) (page - 1) * size; }
}
