package cn.jianyun.mall.platform;

import cn.jianyun.mall.mapper.CatalogMapper;
import cn.jianyun.mall.request.CatalogQuery;
import com.fasterxml.jackson.databind.*;
import io.micrometer.core.instrument.MeterRegistry;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;

import java.net.URI;
import java.net.http.*;
import java.time.Duration;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * This index contains only public goods. A committed catalog change invalidates it before any
 * subsequent read. Checkout, stock, prices, scope and the final page always come from MySQL.
 */
@Service
@ConditionalOnWebApplication
@ConditionalOnProperty(name="liyun.search.enabled",havingValue="true")
public class CatalogIndex {
    public record Page(List<Map<String,Object>> rows, long total) {}
    private record Snapshot(long revision,String generation) {}
    private final AtomicInteger ready=new AtomicInteger();
    private static final Logger LOG=LoggerFactory.getLogger(CatalogIndex.class);
    private static final String SELECT="""
        SELECT p.id,p.name,p.city_id,p.category,p.created_at
        FROM products p JOIN merchants m ON m.id=p.merchant_id JOIN cities c ON c.id=p.city_id
        WHERE p.kind='goods' AND p.status='approved' AND m.status='approved' AND c.active=1
        """;
    private static final String MAPPING="""
        {"settings":{"number_of_shards":1,"number_of_replicas":0},
         "mappings":{"dynamic":"strict","properties":{
            "id":{"type":"keyword"},"name":{"type":"wildcard"},"city_id":{"type":"keyword"},
            "category":{"type":"keyword"},"created_at":{"type":"long"},"generation":{"type":"keyword"}
         }}}
        """;
    private final HttpClient http=HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).build();
    private final ObjectMapper json;
    private final JdbcTemplate jdbc;
    private final String endpoint;
    private final String authorization;
    private final CatalogMapper catalog;
    private final MeterRegistry metrics;
    private volatile Snapshot current;
    private long lastRebuild;
    public CatalogIndex(JdbcTemplate jdbc,CatalogMapper catalog,ObjectMapper json,MeterRegistry metrics,
                        @Value("${liyun.search.url}") String url,
                        @Value("${liyun.search.password:}") String password) {
        this.authorization=password.isBlank()?null:"Basic "+Base64.getEncoder().encodeToString(
                ("liyun_indexer:"+password).getBytes(java.nio.charset.StandardCharsets.UTF_8));
        this.jdbc=jdbc;this.catalog=catalog;this.json=json;this.metrics=metrics;
        this.endpoint=url.replaceAll("/+$","")+"/liyun-goods-v1";
        metrics.gauge("liyun.search.ready",ready);
    }
    private JsonNode call(String method,String path,String body) throws Exception {
        HttpRequest.Builder b=HttpRequest.newBuilder(URI.create(endpoint+path))
                .timeout(Duration.ofMillis(path.equals("/_search")?1250:18000))
                .header("Content-Type",path.startsWith("/_bulk")?"application/x-ndjson":"application/json");
        if(authorization!=null) b.header("Authorization",authorization);
        HttpResponse<String> response=http.send(b.method(method,body==null?HttpRequest.BodyPublishers.noBody():
                HttpRequest.BodyPublishers.ofString(body)).build(),HttpResponse.BodyHandlers.ofString());
        if("HEAD".equals(method) && response.statusCode()==404) return null;
        if(response.statusCode()/100!=2) throw new IllegalStateException("Elasticsearch HTTP "+response.statusCode());
        return "HEAD".equals(method) ? json.createObjectNode() : json.readTree(response.body());
    }
    private long revision() {
        return jdbc.queryForObject("SELECT revision FROM ly_catalog_epoch WHERE id=1",Long.class);
    }
    private void bulk(List<Map<String,Object>> products,Set<String> ids,String generation) throws Exception {
        var lines=new StringBuilder();
        for(var row:products) {
            String id=row.get("id").toString();
            ids.remove(id);
            row.put("generation",generation);
            lines.append(json.writeValueAsString(Map.of("index",Map.of("_id",id)))).append('\n')
                    .append(json.writeValueAsString(row)).append('\n');
        }
        // A product can be withdrawn between the review and the poll.
        for(String hidden:ids) {
            lines.append(json.writeValueAsString(Map.of("index",Map.of("_id",hidden)))).append('\n')
                 .append("{}\n");
        }
        if(!lines.isEmpty() && call("POST","/_bulk",lines.toString()).path("errors").asBoolean(true))
            throw new IllegalStateException("Bulk index failure");
    }

    @Scheduled(initialDelay=1500,fixedDelayString="${liyun.search.refresh-ms:4000}")
    public synchronized void refresh() {
        try {
            long revision=revision();
            Snapshot prior=current;
            boolean full=prior==null || System.nanoTime()-lastRebuild>Duration.ofHours(6).toNanos();
            if(!full && revision==prior.revision()) return;
            ready.set(0);
            if(call("HEAD","",null)==null) {
                call("PUT","",MAPPING);
                full=true;
            }
            Set<String> ids=new LinkedHashSet<>();
            if(!full) {
                var changes=jdbc.queryForList("""
                    SELECT entity FROM ly_catalog_change WHERE revision>? AND revision<=? ORDER BY revision LIMIT 251
                    """,String.class,prior.revision(),revision);
                full=changes.size()!=revision-prior.revision() || changes.size()>250 || changes.contains("*");
                ids.addAll(changes);
            }
            String generation=full ? UUID.randomUUID().toString() : prior.generation();
            // Keep requests on the SQL path until the entire batch has been made visible.
            current=null;
            if(full) {
                String last="";
                while(true) {
                    var batch=jdbc.queryForList(SELECT+" AND p.id>? ORDER BY p.id LIMIT 300",last);
                    if(batch.isEmpty()) break;
                    bulk(batch,new HashSet<>(),generation);
                    last=batch.get(batch.size()-1).get("id").toString();
                    if(batch.size()<300) break;
                }
                lastRebuild=System.nanoTime();
            } else if(!ids.isEmpty()) {
                String placeholders=String.join(",",Collections.nCopies(ids.size(),"?"));
                bulk(jdbc.queryForList(SELECT+" AND p.id IN ("+placeholders+")",ids.toArray()),ids,generation);
            }
            JsonNode refresh = call("POST","/_refresh",null).path("_shards");
            if (refresh.path("failed").asInt(-1) != 0 || refresh.path("successful").asInt(0) < 1)
                throw new IllegalStateException("Incomplete index refresh");
            // A write during a bulk rebuild must be picked up before this snapshot is advertised.
            if (revision() != revision) {
                current = null;
                return;
            }
            current=new Snapshot(revision,generation);
            ready.set(1);
            metrics.counter("liyun.search.indexed","mode",full?"full":"incremental").increment();
            jdbc.update("DELETE FROM ly_catalog_change WHERE revision<=?",revision-1000);
        } catch(Exception e) {
            if(e instanceof InterruptedException) Thread.currentThread().interrupt();
            current=null;
            ready.set(0);
            metrics.counter("liyun.search.failures","phase","index").increment();
            LOG.warn("Search unavailable, using MySQL ({})",e.getClass().getSimpleName());
        }
    }
    static String literal(String term) {
        return "*"+term.replace("\\","\\\\").replace("*","\\*").replace("?","\\?")+"*";
    }
    public Optional<Page> find(CatalogQuery q) {
        Snapshot index=current;
        if(index==null || q.offset()+q.size()>10000) return Optional.empty();
        try {
            if(revision()!=index.revision()) return Optional.empty();
            var filters=new ArrayList<Object>();
            filters.add(Map.of("term",Map.of("generation",index.generation())));
            if(!q.city().isBlank()) filters.add(Map.of("term",Map.of("city_id",q.city())));
            if(!q.category().isBlank()) filters.add(Map.of("term",Map.of("category",q.category())));
            filters.add(Map.of("wildcard",Map.of("name",Map.of("value",literal(q.search())))));
            var params=Map.of("query",Map.of("bool",Map.of("filter",filters)),
                    "from",q.offset(),"size",q.size(),"track_total_hits",true,"_source",false,
                    "sort",List.of(Map.of("created_at","desc"),Map.of("id","asc")));
            var response=call("POST","/_search",json.writeValueAsString(params));
            if(response.path("timed_out").asBoolean(true) || response.path("_shards").path("failed").asInt(-1)!=0)
                throw new IllegalStateException("Incomplete search");
            var hits=response.path("hits");
            if (!"eq".equals(hits.path("total").path("relation").asText()) || !hits.path("hits").isArray())
                throw new IllegalStateException("Missing exact result count");
            long total=hits.path("total").path("value").asLong(-1);
            List<String> ids=new ArrayList<>();
            hits.path("hits").forEach(hit->ids.add(hit.path("_id").asText()));
            if(total<0 || ids.size()!=Math.min(q.size(),Math.max(0,total-q.offset()))) return Optional.empty();
            List<Map<String,Object>> rows=ids.isEmpty()?List.of():catalog.searchPage(q.city(),q.category(),q.term(),ids);
            if (index != current || revision() != index.revision()) return Optional.empty();
            if (!rows.stream().map(row -> String.valueOf(row.get("id"))).toList().equals(ids))
                throw new IllegalStateException("Search page no longer matches visible goods");
            return Optional.of(new Page(rows,total));
        } catch(Exception e) {
            if(e instanceof InterruptedException) Thread.currentThread().interrupt();
            current=null;
            ready.set(0);
            metrics.counter("liyun.search.failures","phase","query").increment();
            return Optional.empty();
        }
    }
}
