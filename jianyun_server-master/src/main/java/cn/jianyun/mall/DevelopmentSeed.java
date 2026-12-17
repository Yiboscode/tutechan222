package cn.jianyun.mall;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.service.OrderService;
import cn.jianyun.mall.service.SessionService;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;

import javax.imageio.ImageIO;
import java.awt.Color;
import java.awt.Graphics2D;
import java.awt.image.BufferedImage;
import java.io.IOException;
import java.io.OutputStream;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.dao.DataStore.uid;
import static cn.jianyun.mall.utils.Api.map;
import static cn.jianyun.mall.utils.Api.require;

@Component
@RequiredArgsConstructor
final class DevelopmentSeed {
    private static final double LATITUDE = 29.117;
    private static final double LONGITUDE = 110.479;
    private final JdbcTemplate jdbc;
    private final DataStore db;
    private final OrderService orders;
    private final SessionService sessions;

    Map<String, Object> run() {
        return run(System.getenv("MALL_SEED_PASSWORD"));
    }

    Map<String, Object> run(String password) {
        require(sessions.development(), "SEED_DISABLED", "模拟数据只允许在 test 环境初始化", 403);
        require(password != null && SessionService.length(password) >= 10, "SEED_PASSWORD",
                "请显式设置至少10字符的MALL_SEED_PASSWORD");
        Path root = Path.of(System.getenv().getOrDefault("MALL_MEDIA_ROOT", "../runtime/media")).toAbsolutePath();
        return db.transaction(() -> {
            require(jdbc.queryForObject("SELECT COUNT(*) FROM users", Long.class) == 0,
                    "SEED_EXISTS", "数据库已有用户；不覆盖现有数据", 409);
            String city = uid("city_");
            String community = uid("com_");
            jdbc.update("INSERT INTO cities(id,name,active) VALUES(?,?,1)", city, "张家界");
            jdbc.update("INSERT INTO communities(id,city_id,name,latitude,longitude,active) VALUES(?,?,?,?,?,1)",
                    community, city, "开发示例社区", LATITUDE, LONGITUDE);
            Account admin = user("demo_admin", "开发管理员", "admin", city, null, null, null, "", password);
            String firstMerchant = merchant(city, 1);
            String secondMerchant = merchant(city, 2);
            Account first = user("demo_merchant", "开发商家1", "merchant", city, firstMerchant, null, null, "", password);
            Account second = user("demo_merchant_2", "开发商家2", "merchant", city, secondMerchant, null, null, "", password);
            String store = uid("st_");
            jdbc.update("INSERT INTO stores(id,name,city_id,community_id,latitude,longitude) VALUES(?,?,?,?,?,?)",
                    store, "开发示例门店", city, community, LATITUDE, LONGITUDE);
            Account manager = user("demo_store", "开发店长", "store", city, null, store, null, "", password);
            Account rider = user("demo_rider", "开发配送员", "rider", city, null, null, null, "", password);
            Account referral = user("demo_referrer", "开发推广员", "user", city, null, null, null, "", password);
            jdbc.update("UPDATE users SET tier=0 WHERE id=?", referral.id());
            Account customer = user("demo_user", "开发消费者", "user", city, null, null, referral.id(),
                    "13800000001", password);
            String address = uid("ad_");
            jdbc.update("""
                    INSERT INTO addresses(id,user_id,name,phone,city_id,community_id,detail,latitude,longitude,is_default)
                    VALUES(?,?,?,?,?,?,?,?,?,1)
                    """, address, customer.id(), "开发消费者", "13800000001", city, community,
                    "开发示例地址（非真实订单）", LATITUDE, LONGITUDE);

            List<Path> created = new ArrayList<>();
            TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
                @Override
                public void afterCompletion(int status) {
                    if (status == STATUS_ROLLED_BACK) created.forEach(DevelopmentSeed::removeImage);
                }
            });
            List<String> products = List.of(
                    product(city, firstMerchant, first, "开发示例莓茶", "goods", 6800, root, created),
                    product(city, secondMerchant, second, "开发示例蜂蜜", "goods", 12800, root, created),
                    product(city, firstMerchant, first, "开发示例饮用水", "water", 1600, root, created));
            List<Account> accounts = List.of(admin, first, second, customer, manager, rider, referral);
            db.audit(admin.id(), "system.development_seed", "database", null,
                    map("account_count", accounts.size(), "production", false));
            return map("development_only", true, "accounts", accounts, "city_id", city, "community_id", community,
                    "product_ids", products, "customer_address_id", address,
                    "password_source", "MALL_SEED_PASSWORD environment variable (not printed)");
        });
    }

    private String merchant(String city, int index) {
        String id = uid("mer_");
        jdbc.update("INSERT INTO merchants(id,name,city_id,source,status) VALUES(?,?,?,?,'approved')",
                id, "开发示例供应商" + index, city, "开发本地数据，不代表真实资质");
        return id;
    }

    private Account user(String username, String name, String role, String city, String merchant, String store,
                         String referrer, String phone, String password) {
        String id = uid("u_");
        jdbc.update("""
                INSERT INTO users(id,username,password_hash,name,phone,role,city_id,merchant_id,store_id,
                                  referrer_id,referral_code,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                """, id, username, SessionService.passwordHash(password), name, phone, role,
                city, merchant, store, referrer, SessionService.random(9), now());
        return new Account(username, role, id);
    }

    private String product(String city, String merchant, Account owner, String name, String kind, int cents,
                           Path root, List<Path> created) {
        boolean water = "water".equals(kind);
        String mediaId = uid("m_");
        Path image = root.resolve(mediaId);
        try {
            Files.createDirectories(root);
            image = root.toRealPath().resolve(mediaId);
            BufferedImage bitmap = new BufferedImage(640, 480, BufferedImage.TYPE_INT_RGB);
            Graphics2D graphics = bitmap.createGraphics();
            try {
                graphics.setColor(water ? new Color(58, 126, 155) : new Color(31, 77, 60));
                graphics.fillRect(0, 0, 640, 480);
                graphics.setColor(Color.WHITE);
                graphics.drawString("DEVELOPMENT SAMPLE - NOT FOR SALE", 30, 40);
            } finally {
                graphics.dispose();
            }
            try (OutputStream stream = Files.newOutputStream(image, StandardOpenOption.CREATE_NEW)) {
                created.add(image);
                if (!ImageIO.write(bitmap, "PNG", stream)) throw new IOException("PNG writer is unavailable");
            }
            jdbc.update("INSERT INTO media(id,user_id,kind,mime,path,size_bytes,created_at) VALUES(?,?,'image','image/png',?,?,?)",
                    mediaId, owner.id(), image.toString(), Files.size(image), now());
        } catch (IOException error) {
            throw new UncheckedIOException("无法生成开发示例图片", error);
        }
        String id = uid("p_");
        jdbc.update("""
                INSERT INTO products(id,name,category,city_id,merchant_id,kind,price_cents,stock,status,
                                     description,images,created_at,updated_at) VALUES(?,?,?,?,?,?,?,0,'approved',?,?,?,?)
                """, id, name, water ? "饮水" : "特产", city, merchant, kind, cents,
                "仅限development验收，使用真实服务端会话与数据库；不是生产商品。",
                db.encode(List.of(mediaId)), now(), now());
        orders.inventory(id, 100, "显式开发种子入库", owner.id(), null);
        return id;
    }

    private static void removeImage(Path image) {
        try {
            Files.deleteIfExists(image);
        } catch (IOException error) {
            org.slf4j.LoggerFactory.getLogger(DevelopmentSeed.class).warn("无法清理已回滚的示例图片 {}", image, error);
        }
    }

    public record Account(String username, String role, String id) {}
}
