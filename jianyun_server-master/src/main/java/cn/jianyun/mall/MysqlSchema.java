package cn.jianyun.mall;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.InitializingBean;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.datasource.init.ScriptUtils;

import javax.sql.DataSource;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.Statement;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

@Configuration(proxyBeanMethods = false)
@ConditionalOnProperty(name = "mall.mysql-check-schema", havingValue = "true")
class MysqlSchema {
    private static final Set<String> WORK_TABLES = Set.of("work_staff", "work_budgets", "work_applications",
            "work_actions", "work_payment_drafts", "delivery_proofs", "work_attachments", "work_files");
    private static final Logger LOGGER = LoggerFactory.getLogger(MysqlSchema.class);
    private static final List<String> EXTENSIONS = List.of("wechat_login_tickets", "ticket_holder_codes",
            "ticket_redemption_staff", "ticket_voids", "bank_cards", "payment_challenges", "payment_trades");

    @Bean
    InitializingBean verifyMysqlSchema(DataSource dataSource, org.springframework.core.env.Environment environment) {
        return () -> {
            try (Connection connection = dataSource.getConnection(); Statement statement = connection.createStatement()) {
                String database = connection.getCatalog();
                LOGGER.info("MySQL connection established database={}", database);
                Set<String> tables = new HashSet<>();
                try (ResultSet result = statement.executeQuery("""
                        SELECT table_name FROM information_schema.tables
                        WHERE table_schema=DATABASE() AND table_type='BASE TABLE'
                        """)) {
                    while (result.next()) tables.add(result.getString(1));
                }
                if (environment.getProperty("liyun.preview.enabled",Boolean.class,false)) {
                    PreviewBootstrap.guard(environment,database);
                    if (!tables.isEmpty() && !tables.contains("ly_preview_marker"))
                        throw new IllegalStateException("Preview requires an empty or previously initialized preview database");
                    statement.execute("""
                        CREATE TABLE IF NOT EXISTS ly_preview_marker (
                            id TINYINT PRIMARY KEY, seeded_at BIGINT, sample_order VARCHAR(96), sample_form VARCHAR(96)
                        ) ENGINE=InnoDB
                        """);
                    statement.execute("INSERT IGNORE INTO ly_preview_marker(id) VALUES(1)");
                    if(!tables.contains("settings")) {
                        ScriptUtils.executeSqlScript(connection, new ClassPathResource("mall-db/001-schema.sql"));
                        tables.add("settings");
                        tables.addAll(EXTENSIONS);
                    }
                    // Only the guarded preview schema is migrated here. Other databases opt in explicitly.
                    boolean needsBrowseIndexes;
                    try (ResultSet result = statement.executeQuery("""
                            SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
                              AND table_name='products' AND column_name='ly_listed_good'
                            """)) {
                        needsBrowseIndexes = !result.next();
                    }
                    if (needsBrowseIndexes) {
                        ScriptUtils.executeSqlScript(connection, new ClassPathResource("mall-db/004-catalog.sql"));
                    }
                }
                if (!tables.contains("settings")) throw uninitialized();
                List<String> missing = EXTENSIONS.stream().filter(table -> !tables.contains(table)).toList();
                if (!missing.isEmpty()) {
                    try (InputStream input = new ClassPathResource("mall-db/001-schema.sql").getInputStream()) {
                        String schema = new String(input.readAllBytes(), StandardCharsets.UTF_8);
                        for (String table : missing) {
                            int start = schema.indexOf("CREATE TABLE IF NOT EXISTS " + table + " (");
                            int end = start < 0 ? -1 : schema.indexOf(';', start);
                            if (end < 0) throw new IllegalStateException("缺少 MySQL 扩展表定义 " + table);
                            statement.execute(schema.substring(start, end));
                        }
                    }
                }
                if (!tables.containsAll(WORK_TABLES)) {
                    ScriptUtils.executeSqlScript(connection, new ClassPathResource("mall-db/002-work.sql"));
                }
                if (!tables.containsAll(Set.of("ly_flow_rule","ly_flow_template","ly_flow_binding","ly_event","ly_order_message","ly_catalog_epoch","ly_catalog_change"))) {
                    ScriptUtils.executeSqlScript(connection, new ClassPathResource("mall-db/003-platform.sql"));
                }
                if (!tables.containsAll(Set.of("merchant_applications", "merchant_application_actions"))) {
                    ScriptUtils.executeSqlScript(connection, new ClassPathResource("mall-db/005-merchant-applications.sql"));
                }
                LOGGER.info("MySQL schema verified database={} extensions_created={}", database, missing.size());
            }
        };
    }

    private static IllegalStateException uninitialized() {
        return new IllegalStateException("MySQL schema is missing. Initialize it with the init-db command.");
    }
}
