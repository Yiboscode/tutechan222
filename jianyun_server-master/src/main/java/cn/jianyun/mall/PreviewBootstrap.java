package cn.jianyun.mall;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.FulfillmentMapper;
import cn.jianyun.mall.service.OrderService;
import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.work.WorkDirectory;
import cn.jianyun.mall.work.WorkPolicy;
import cn.jianyun.mall.work.WorkService;
import lombok.RequiredArgsConstructor;
import org.slf4j.LoggerFactory;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.boot.autoconfigure.condition.*;
import org.springframework.context.annotation.DependsOn;
import org.springframework.core.env.Environment;
import org.springframework.core.env.Profiles;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;
import org.springframework.transaction.support.TransactionTemplate;

import java.io.*;
import java.nio.file.*;
import java.time.*;
import java.util.*;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.*;

/** One-time, transactional, synthetic fixtures for a dedicated IP preview. Never modifies an existing shop. */
@Component
@RequiredArgsConstructor
@ConditionalOnWebApplication
@ConditionalOnProperty(name="liyun.preview.enabled",havingValue="true")
@DependsOn("verifyMysqlSchema")
public class PreviewBootstrap implements ApplicationRunner {
    private final Environment env;
    private final JdbcTemplate jdbc;
    private final TransactionTemplate tx;
    private final DevelopmentSeed seed;
    private final WorkDirectory directory;
    private final WorkService work;
    private final DataStore db;
    private final OrderService orders;
    private final FulfillmentMapper fulfillment;

    static void guard(Environment env,String database) {
        if(!"liyun_preview_1215".equals(database)
                || !env.acceptsProfiles(Profiles.of("test & !prod"))
                || !env.getProperty("mall.sandbox-enabled",Boolean.class,false)
                || !"development".equals(env.getProperty("MALL_ENV"))
                || !"mock".equals(env.getProperty("MALL_LOGISTICS_PROVIDER"))
                || !"mock".equals(OrderService.profitsharingMode()))
            throw new IllegalStateException("Refusing to initialize a non-preview database or payment environment");
    }

    @Override public void run(ApplicationArguments args) {
        guard(env,jdbc.queryForObject("SELECT DATABASE()",String.class));
        tx.executeWithoutResult(status->{
            var marker=jdbc.queryForMap("SELECT * FROM ly_preview_marker WHERE id=1 FOR UPDATE");
            if(marker.get("seeded_at")!=null) return;
            String secret=env.getRequiredProperty("seed").strip();
            if(secret.length()<32) throw new IllegalStateException("Missing private preview seed");
            var info=seed.run(secret);
            var products=(List<?>)info.get("product_ids");
            var city=info.get("city_id").toString();
            var admin=user("demo_admin").get("id").toString();
            jdbc.update("UPDATE communities SET name='澧水花园' WHERE id=?",info.get("community_id"));
            jdbc.update("UPDATE stores SET name='永定社区服务站' WHERE city_id=?",city);
            jdbc.update("UPDATE addresses SET name='林悦',detail='模拟路 12 号 · 2 栋',coord_system='gcj02' WHERE id=?",info.get("customer_address_id"));
            for(var row:Map.of("demo_admin","运营管理员","demo_user","林悦","demo_rider","唐师傅",
                    "demo_merchant","湘西茶坊","demo_merchant_2","武陵蜂场","demo_store","永定社区服务站","demo_referrer","张琳").entrySet())
                jdbc.update("UPDATE users SET name=? WHERE username=?",row.getValue(),row.getKey());
            jdbc.update("UPDATE merchants SET name='湘西茶坊',source='模拟商家' WHERE id=?",user("demo_merchant").get("merchant_id"));
            jdbc.update("UPDATE merchants SET name='武陵蜂场',source='模拟商家' WHERE id=?",user("demo_merchant_2").get("merchant_id"));
            catalog(products);
            String form=staff(secret,city,admin);
            String order=sampleOrder(products.get(0),info.get("customer_address_id"));
            jdbc.update("UPDATE ly_preview_marker SET seeded_at=?,sample_form=?,sample_order=? WHERE id=1",now(),form,order);
            db.audit(admin,"preview.initialized","database",null,map("goods",100,"water",1,"mock",true));
        });
        LoggerFactory.getLogger(getClass()).info("Isolated preview data ready");
    }

    private Map<String,Object> user(String username) {
        return jdbc.queryForMap("SELECT id,role,city_id,merchant_id,store_id,name FROM users WHERE username=?",username);
    }

    private String staff(String password,String city,String admin) {
        var people=Map.ofEntries(
            Map.entry("employee","陈悦"),Map.entry("manager","周宁"),Map.entry("city_lead","高晴"),
            Map.entry("finance","程敏"),Map.entry("hr","吴林"),Map.entry("buyer","唐湘"),
            Map.entry("legal","罗黎"),Map.entry("risk","李欣"),Map.entry("budget","何宁"),
            Map.entry("dispatcher","朱颖"),Map.entry("warehouse","杨建"),Map.entry("channel","曹越"),
            Map.entry("observer","秦阳"));
        for(var entry:people.entrySet()) {
            String id=uid("u_"), role=entry.getKey();
            String department=switch(role){
                case "finance","budget" -> "财务部";
                case "legal","risk" -> "法务部";
                case "hr" -> "人事部";
                case "buyer" -> "采购部";
                case "dispatcher","warehouse" -> "仓储物流部";
                default -> "运营部";
            };
            jdbc.update("""
                INSERT INTO users(id,username,password_hash,name,role,city_id,created_at,referral_code)
                VALUES(?,?,?,?,'user',?,?,?)
                """,id,"preview_"+role,SessionService.passwordHash(password),entry.getValue(),city,now(),SessionService.random(9));
            directory.assign(admin,id,map("department",department,"duties",List.of(role)));
        }
        var date=LocalDate.now(ZoneId.of("Asia/Shanghai")).plusDays(1).toString();
        var item=work.submit(user("preview_employee"),map("idempotency_key","preview-oa-first",
                "form",map("kind","outing","title","社区站点巡检","reason","现场核对水票和配送记录",
                        "date",date,"start_time","09:00","end_time","11:00","destination","永定社区服务站")));
        String id=item.get("id").toString();
        var result=work.decide(user("preview_manager"),id,map("version",1,"action","approve","note","同意外出巡检"));
        if(number(result.get("status"))!=WorkPolicy.APPROVED) throw new IllegalStateException("Preview approval incomplete");
        return id;
    }

    private String sampleOrder(Object product,Object address){
        var customer=user("demo_user");
        var sale=orders.checkout(customer,map("idempotency_key","preview-order-1215",
                "items",List.of(map("product_id",product,"quantity",1)),"address_id",address),"goods");
        String id=((Map<?,?>)((List<?>)sale.get("orders")).get(0)).get("id").toString();
        orders.sandbox(customer,id);
        fulfillment.markCarrierShipped("MOCK12150001","mock",id);
        db.audit(user("demo_merchant").get("id"),"order.ship","order",id,map("simulated",true));
        orders.receive(customer,id);
        return id;
    }

    private void catalog(List<?> ids) {
        var samples=List.of("tea-product.jpg","honey-bottle-display.jpg","water-refill-display.jpg");
        for(int i=0;i<3;i++){
            var product=jdbc.queryForMap("""
                SELECT p.id,p.images,p.merchant_id,p.city_id,m.path,m.id media,m.user_id
                FROM products p JOIN media m ON m.id=JSON_UNQUOTE(JSON_EXTRACT(p.images,'$[0]')) WHERE p.id=?
                """,ids.get(i));
            replacePicture(product,samples.get(i));
            if(i==2){
                jdbc.update("UPDATE products SET name=?,description=? WHERE id=?","森林岩隙水 · 15L","社区配送，模拟商品",ids.get(i));
                continue;
            }
            String category=i==0?"高山茶叶":"山野蜂蜜";
            String[] varieties=i==0?new String[]{"张家界莓茶","武陵山绿茶","湘西黄金茶","云雾毛尖","桑植白茶"}:
                    new String[]{"武陵山百花蜜","湘西土蜂蜜","山野槐花蜜","野桂花蜜","山花蜜"};
            String[] packs=i==0?new String[]{"春芽 100g","新茶 150g","原叶 200g","轻享装 80g","分享装 300g"}:
                    new String[]{"原蜜 500g","小罐装 250g","家庭装 750g","便携装 100g","礼盒装 1kg"};
            for(int n=0;n<50;n++) {
                String name=varieties[n/10]+" · "+packs[n%5]+(n%10>=5?" × 2":"");
                int cents=((i==0?6800:12800)+(n/10)*500+(n%5)*300)*(n%10>=5?2:1);
                String description="模拟商品 · "+category+" · 张家界产地直供";
                if(n==0){
                    jdbc.update("UPDATE products SET name=?,category=?,description=? WHERE id=?",name,category,description,ids.get(i));
                    continue;
                }
                String id=uid("p_");
                jdbc.update("""
                    INSERT INTO products(id,name,category,city_id,merchant_id,kind,price_cents,stock,status,
                                         description,images,created_at,updated_at)
                    VALUES(?,?,?,?,?,'goods',?,0,'approved',?,?,?,?)
                    """,id,name,category,product.get("city_id"),product.get("merchant_id"),cents,description,
                        product.get("images"),now(),now());
                orders.inventory(id,80+n,"模拟入库",product.get("user_id"),null);
            }
        }
        // The scheduled indexer may already be warming up. A revision barrier forces an authoritative rebuild.
        jdbc.update("UPDATE ly_catalog_epoch SET revision=revision+1 WHERE id=1");
    }

    private void replacePicture(Map<String,Object> row,String file) {
        try {
            var root=Path.of(env.getRequiredProperty("MALL_MEDIA_ROOT")).toRealPath();
            var dest=Path.of((String)row.get("path")).toRealPath();
            if(!dest.getParent().equals(root) || !dest.getFileName().toString().equals(row.get("media")))
                throw new IllegalStateException("Invalid preview picture path");
            var src=Path.of(env.getRequiredProperty("LIYUN_PREVIEW_PICTURES"),file);
            Files.copy(src,dest,StandardCopyOption.REPLACE_EXISTING);
            jdbc.update("UPDATE media SET mime='image/jpeg',size_bytes=? WHERE id=?",Files.size(dest),row.get("media"));
        } catch(IOException ex) { throw new UncheckedIOException("Preview pictures unavailable",ex); }
    }
}
