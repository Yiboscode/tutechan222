package cn.jianyun.mall;

import org.springframework.context.ApplicationContextInitializer;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.core.env.ConfigurableEnvironment;
import org.springframework.core.env.MapPropertySource;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.InvalidPathException;
import java.nio.file.Path;
import java.util.Map;

final class DatabasePasswordFile implements ApplicationContextInitializer<ConfigurableApplicationContext> {
    @Override
    public void initialize(ConfigurableApplicationContext context) {
        ConfigurableEnvironment environment = context.getEnvironment();
        String filename = environment.getProperty("mall.mysql-password-file", "");
        if (filename.isBlank() || !environment.getProperty("spring.datasource.password", "").isEmpty()) {
            return;
        }

        String password;
        try {
            password = Files.readString(Path.of(filename)).strip();
        } catch (IOException | InvalidPathException exception) {
            throw new IllegalStateException("无法读取 MySQL 密码文件，请检查 MALL_MYSQL_PASSWORD_FILE 和服务账号的读取权限");
        }
        if (password.isEmpty()) {
            throw new IllegalStateException("MySQL 密码文件为空，请检查 MALL_MYSQL_PASSWORD_FILE");
        }
        environment.getPropertySources().addFirst(new MapPropertySource("mallMysqlPasswordFile",
                Map.of("spring.datasource.password", password)));
    }
}
