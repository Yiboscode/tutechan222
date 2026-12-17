package cn.jianyun.mall.front;

import cn.jianyun.mall.vo.CatalogResponses.PublicStoreVo;
import cn.jianyun.mall.vo.ProductVo;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.ResponseFlags.HealthVo;
import cn.jianyun.mall.vo.CommunityVo;
import cn.jianyun.mall.vo.CityVo;
import cn.jianyun.mall.vo.CatalogResponses.CategoryVo;
import cn.jianyun.mall.vo.CatalogResponses.BootstrapVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.service.CatalogService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/mall-api")
public class CatalogController {
    private final CatalogService service;

    public CatalogController(CatalogService service) {
        this.service = service;
    }

    @GetMapping("/health")
    ApiResponse<HealthVo> health() {
        return service.health();
    }

    @GetMapping("/bootstrap")
    ApiResponse<BootstrapVo> bootstrap(HttpServletRequest request, HttpServletResponse response) {
        return service.bootstrap(request, response);
    }

    @GetMapping("/cities")
    ApiResponse<PageVo<CityVo>> cities() {
        return service.cities();
    }

    @GetMapping("/communities")
    ApiResponse<PageVo<CommunityVo>> communities(@RequestParam(name = "city_id", defaultValue = "") String city) {
        return service.communities(city);
    }

    @GetMapping("/stores")
    ApiResponse<PageVo<PublicStoreVo>> stores(@RequestParam(name = "city_id", defaultValue = "") String city,
                  @RequestParam(name = "community_id", defaultValue = "") String community) {
        return service.stores(city, community);
    }

    @GetMapping("/catalog/products")
    ApiResponse<PageVo<ProductVo>> products(@RequestParam(name = "city_id", defaultValue = "") String city,
                    @RequestParam(defaultValue = "") String category, @RequestParam(defaultValue = "") String q,
                    @RequestParam(defaultValue = "1") int page, @RequestParam(name = "page_size", defaultValue = "20") int size) {
        return service.products(city, category, q, page, size);
    }

    @GetMapping("/catalog/categories")
    ApiResponse<PageVo<CategoryVo>> categories(@RequestParam(name = "city_id", defaultValue = "") String city) {
        return service.categories(city);
    }

    @GetMapping("/catalog/products/{id}")
    ApiResponse<ProductVo> product(@PathVariable String id) {
        return service.product(id);
    }
}
