package cn.jianyun.mall.platform;

import cn.jianyun.mall.mapper.CatalogMapper;
import cn.jianyun.mall.request.CatalogQuery;
import cn.jianyun.mall.utils.Api;
import com.alibaba.csp.sentinel.*;
import com.alibaba.csp.sentinel.slots.block.*;
import com.alibaba.csp.sentinel.slots.block.flow.*;
import io.micrometer.core.instrument.MeterRegistry;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import java.util.*;

@Service
public class CatalogRead {
    private static final String RESOURCE="liyun.catalog.search";
    private final ObjectProvider<CatalogIndex> index;
    private final CatalogMapper catalog;
    private final MeterRegistry meters;
    private final boolean protect;
    private volatile Boolean indexedBrowse;

    // Detect this optional migration once, after schema bootstrap. Existing databases retain the old query.
    private boolean indexedBrowse() {
        Boolean result = indexedBrowse;
        if (result == null) indexedBrowse = result = catalog.hasBrowseIndexes();
        return result;
    }

    public CatalogRead(ObjectProvider<CatalogIndex> index,CatalogMapper catalog,MeterRegistry meters,
                       @Value("${spring.cloud.sentinel.enabled:true}") boolean protect,
                       @Value("${liyun.search.qps:80}") int qps) {
        this.index=index;this.catalog=catalog;this.meters=meters;this.protect=protect&&qps>0;
        if(this.protect) {
            var rules=new ArrayList<>(FlowRuleManager.getRules());
            rules.removeIf(r->RESOURCE.equals(r.getResource()));
            var rule=new FlowRule(RESOURCE);
            rule.setGrade(RuleConstant.FLOW_GRADE_QPS);
            rule.setCount(qps);
            rules.add(rule);
            FlowRuleManager.loadRules(rules);
        }
    }
    public CatalogIndex.Page read(CatalogQuery query) {
        boolean search=!query.search().isBlank();
        Entry entry=null;
        try {
            if(search && protect) entry=SphU.entry(RESOURCE);
            CatalogIndex es=search?index.getIfAvailable():null;
            var hit=es==null?Optional.<CatalogIndex.Page>empty():es.find(query);
            if(search) meters.counter("liyun.search.requests","engine",hit.isPresent()?"elasticsearch":"mysql").increment();
            if (query.search().isEmpty() && query.category().codePointCount(0,query.category().length()) <= 100 && indexedBrowse()) {
                return new CatalogIndex.Page(
                        catalog.browseGoods(query.city(), query.category(), query.size(), query.offset()),
                        catalog.countVisibleGoods(query.city(), query.category()));
            }
            return hit.orElseGet(()->new CatalogIndex.Page(
                    catalog.goods(query.city(),query.category(),query.term(),query.size(),query.offset()),
                    catalog.countGoods(query.city(),query.category(),query.term())));
        } catch(BlockException blocked) {
            meters.counter("liyun.search.blocked").increment();
            throw new Api.Error("SEARCH_BUSY","搜索繁忙，请稍后重试",429);
        } finally {
            if(entry!=null) entry.exit();
        }
    }
}
