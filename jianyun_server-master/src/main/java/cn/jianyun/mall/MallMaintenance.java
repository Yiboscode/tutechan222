package cn.jianyun.mall;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.ReportingMapper;
import cn.jianyun.mall.mapper.UserMapper;
import cn.jianyun.mall.model.User;
import cn.jianyun.mall.service.MallWorker;
import cn.jianyun.mall.service.OrderService;
import cn.jianyun.mall.service.SessionService;
import com.baomidou.mybatisplus.core.toolkit.Wrappers;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.datasource.init.ResourceDatabasePopulator;

import javax.sql.DataSource;
import java.io.Console;
import java.util.Arrays;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.*;

final class MallMaintenance {
    private MallMaintenance() {}

    static int run(ConfigurableApplicationContext app, String[] args) {
        return switch (args[0]) {
            case "init-db" -> {
                new ResourceDatabasePopulator(new ClassPathResource("mall-db/001-schema.sql"),
                        new ClassPathResource("mall-db/002-work.sql"),
                        new ClassPathResource("mall-db/003-platform.sql"),
                        new ClassPathResource("mall-db/005-merchant-applications.sql"))
                        .execute(app.getBean(DataSource.class));
                System.out.println("MySQL schema initialized");
                yield 0;
            }
            case "init-admin" -> {
                bootstrap(app, args);
                yield 0;
            }
            case "expire-orders" -> {
                app.getBean(OrderService.class).expirePending();
                System.out.println("Expired reservations processed");
                yield 0;
            }
            case "check-ledger" -> {
                ReportingMapper reports = app.getBean(ReportingMapper.class);
                var checks = reports.ledgerDiscrepancies();
                checks.put("ledger_balance_cents", reports.ledgerBalance());
                System.out.println(app.getBean(DataStore.class).encode(checks));
                yield checks.values().stream().allMatch(amount -> number(amount) == 0) ? 0 : 1;
            }
            case "worker" -> {
                MallWorker.Result result = app.getBean(MallWorker.class).runOnce();
                System.out.println(app.getBean(DataStore.class).encode(result));
                yield result.failed() ? 1 : 0;
            }
            case "seed" -> {
                System.out.println(app.getBean(DataStore.class).encode(app.getBean(DevelopmentSeed.class).run()));
                yield 0;
            }
            default -> throw new IllegalArgumentException("Unsupported maintenance command");
        };
    }

    private static void bootstrap(ConfigurableApplicationContext app, String[] args) {
        String username = option(args, "--username", "").strip();
        String name = option(args, "--name", "平台管理员");
        require(SessionService.length(username) >= 3 && SessionService.length(username) <= 64,
                "USERNAME", "账号须为3至64个字符");
        Console console = System.console();
        require(console != null, "CONSOLE", "请使用终端交互输入初始管理员密码");
        char[] password = console.readPassword("Initial administrator password (10+ characters): ");
        require(password != null, "PASSWORD_POLICY", "密码须为10至128个字符");
        String hash;
        try {
            hash = SessionService.passwordHash(new String(password));
        } finally {
            Arrays.fill(password, '\0');
        }
        DataStore db = app.getBean(DataStore.class);
        UserMapper mapper = app.getBean(UserMapper.class);
        User user = db.transaction(() -> {
            require(!mapper.exists(Wrappers.<User>lambdaQuery().eq(User::getUsernameFold, SessionService.fold(username))),
                    "USERNAME_EXISTS", "账号已存在", 409);
            User row = new User();
            row.setId(uid("u_"));
            row.setUsername(username);
            row.setName(name);
            row.setPasswordHash(hash);
            row.setRole("admin");
            row.setPhone("");
            row.setReferralCode(SessionService.random(9));
            row.setCreatedAt(now());
            mapper.insert(row);
            db.audit(row.getId(), "system.admin_bootstrap", "user", row.getId(), java.util.Map.of());
            return row;
        });
        System.out.println(db.encode(map("id", user.getId(), "username", user.getUsername())));
    }

    private static String option(String[] args, String name, String fallback) {
        for (int index = 1; index < args.length; index++) {
            if (args[index].equals(name) && index + 1 < args.length) return args[index + 1];
            if (args[index].startsWith(name + "=")) return args[index].substring(name.length() + 1);
        }
        return fallback;
    }
}
