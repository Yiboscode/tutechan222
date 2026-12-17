package cn.jianyun.mall;

import cn.jianyun.mall.utils.Api;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.WebApplicationType;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.core.env.MapPropertySource;

import java.util.Arrays;
import java.util.Map;
import java.util.Set;

@SpringBootApplication
public class MallApplication {
    public static void main(String[] args) {
        Set<String> maintenance = Set.of("init-db", "init-admin", "expire-orders", "check-ledger", "worker", "seed");
        SpringApplication app = new SpringApplication(MallApplication.class);
        app.addInitializers(context -> {
            new DatabasePasswordFile().initialize(context);
            if (args.length == 0 || !"init-db".equals(args[0])) {
                context.getEnvironment().getPropertySources().addFirst(new MapPropertySource(
                        "mallMysqlStartup", Map.of("mall.mysql-check-schema", true)));
            }
        });
        if (args.length == 0 || !maintenance.contains(args[0])) {
            app.run(args);
            return;
        }
        app.setWebApplicationType(WebApplicationType.NONE);
        String[] properties = Arrays.stream(args, 1, args.length).filter(arg -> !arg.startsWith("--username") && !arg.startsWith("--name"))
                .toArray(String[]::new);
        int result;
        try (ConfigurableApplicationContext context = app.run(properties)) {
            result = MallMaintenance.run(context, args);
        } catch (Api.Error error) {
            System.err.println(error.getMessage());
            result = 1;
        }
        if (result != 0) System.exit(result);
    }
}
