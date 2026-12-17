package cn.jianyun.mall;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication;
import org.springframework.dao.DataAccessException;
import org.springframework.data.redis.connection.RedisConnection;
import org.springframework.data.redis.connection.RedisConnectionFactory;
import org.springframework.stereotype.Component;

@Component
@ConditionalOnWebApplication
@ConditionalOnProperty(name = "mall.redis-settings-cache", havingValue = "true")
final class RedisStartupCheck implements ApplicationRunner {
    private static final Logger LOGGER = LoggerFactory.getLogger(RedisStartupCheck.class);
    private final RedisConnectionFactory connectionFactory;

    RedisStartupCheck(RedisConnectionFactory connectionFactory) {
        this.connectionFactory = connectionFactory;
    }

    @Override
    public void run(ApplicationArguments args) {
        try (RedisConnection connection = connectionFactory.getConnection()) {
            if ("PONG".equals(connection.ping())) {
                LOGGER.info("Redis connection established purpose=settings-cache");
            } else {
                LOGGER.warn("Redis PING returned an unexpected response; settings remain available from MySQL");
            }
        } catch (DataAccessException error) {
            LOGGER.warn("Redis connection check failed ({}); settings remain available from MySQL",
                    error.getClass().getSimpleName());
        }
    }
}
