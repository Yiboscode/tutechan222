package cn.jianyun.mall.dao;

import cn.jianyun.mall.mapper.AuditMapper;
import cn.jianyun.mall.model.Audit;
import cn.jianyun.mall.mapper.SettingMapper;
import cn.jianyun.mall.model.Setting;
import com.baomidou.mybatisplus.core.toolkit.Wrappers;
import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.Resource;
import org.springframework.dao.DataAccessException;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Component;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Duration;
import java.time.Instant;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.Supplier;

@Component
public class DataStore {
    private final AuditMapper auditMapper;
    private final org.springframework.jdbc.core.JdbcTemplate catalogChanges;
    private final MysqlWriteLock writeLock;
    private final SettingMapper settingsMapper;
    private final ObjectMapper json;
    private final TransactionTemplate transaction;
    private final StringRedisTemplate redis;
    private final boolean cacheSettings;
    private static final long RETRY_NANOS = Duration.ofSeconds(3).toNanos();
    private final AtomicLong redisRetryAt = new AtomicLong();
    private final Map<String, Object> defaultSettings;
    private final String defaultSettingsDigest;

    public DataStore(org.springframework.jdbc.core.JdbcTemplate catalogChanges, AuditMapper auditMapper, MysqlWriteLock writeLock, SettingMapper settingsMapper, ObjectMapper json,
                     PlatformTransactionManager manager, StringRedisTemplate redis,
                     @Value("${mall.redis-settings-cache}") boolean cacheSettings,
                     @Value("classpath:mall-db/settings-defaults.json") Resource defaults) throws IOException {
        this.auditMapper = auditMapper;
        this.catalogChanges = catalogChanges;
        this.writeLock = writeLock;
        this.settingsMapper = settingsMapper;
        this.json = json;
        this.transaction = new TransactionTemplate(manager);
        this.redis = redis;
        this.cacheSettings = cacheSettings;
        try (InputStream input = defaults.getInputStream()) {
            defaultSettings = json.readValue(input, new TypeReference<>() {});
        }
        defaultSettingsDigest = digest(encode(defaultSettings));
    }

    public <T> T transaction(Supplier<T> work) {
        return transaction.execute(status -> {
            writeLock.acquire();
            return work.get();
        });
    }

    public Map<String, Object> settings() {
        List<Setting> rows = settingsMapper.selectList(Wrappers.<Setting>lambdaQuery().orderByAsc(Setting::getKey));
        if (!cacheSettings) return decodeSettings(rows);

        // Each request reads its current MySQL view first. During an outage only one caller
        // per retry interval probes Redis; all others decode their own rows without waiting.
        long retryAt = redisRetryAt.get();
        long probe = 0;
        if (retryAt != 0) {
            long now = System.nanoTime();
            if (now - retryAt < 0) return decodeSettings(rows);
            probe = now + RETRY_NANOS;
            if (!redisRetryAt.compareAndSet(retryAt, probe)) return decodeSettings(rows);
        }
        String key = "jianyun:settings:" + digest(defaultSettingsDigest + encode(rows));
        try {
            String cached = redis.opsForValue().get(key);
            if (cached != null) {
                Map<String, Object> settings = object(cached);
                if (settings != null && settings.keySet().containsAll(defaultSettings.keySet())
                        && rows.stream().allMatch(row -> settings.containsKey(row.getKey()))) {
                    if (probe != 0) redisRetryAt.compareAndSet(probe, 0);
                    return settings;
                }
            }
        } catch (DataAccessException ignored) {
            // A failed GET must not incur a second network timeout on SET.
            redisRetryAt.set(System.nanoTime() + RETRY_NANOS);
            return decodeSettings(rows);
        } catch (IllegalArgumentException ignored) {
            // Replace an incompatible cached document with a freshly decoded copy.
        }
        Map<String, Object> settings = decodeSettings(rows);
        try {
            redis.opsForValue().set(key, encode(settings), Duration.ofMinutes(5));
            if (probe != 0) redisRetryAt.compareAndSet(probe, 0);
        } catch (DataAccessException ignored) {
            redisRetryAt.set(System.nanoTime() + RETRY_NANOS);
        }
        return settings;
    }

    private Map<String, Object> decodeSettings(List<Setting> rows) {
        Map<String, Object> settings = new LinkedHashMap<>(defaultSettings);
        for (Setting row : rows) settings.put(row.getKey(), decode(row.getValue()));
        return settings;
    }

    public void updateSetting(String key, Object value) {
        settingsMapper.upsert(key, encode(value));
    }

    public void audit(Object actor, String action, String type, Object id, Object details) {
        Audit entry = new Audit();
        entry.setId(uid("au_"));
        entry.setActorId((String) actor);
        entry.setAction(action);
        entry.setEntityType(type);
        entry.setEntityId((String) id);
        entry.setDetails(encode(details));
        entry.setCreatedAt(now());
        auditMapper.insert(entry);
        if (action.startsWith("product.") || action.equals("merchant.update") || action.equals("city.update")) {
            catalogChanges.update("UPDATE ly_catalog_epoch SET revision=revision+1 WHERE id=1");
            catalogChanges.update("INSERT INTO ly_catalog_change(revision,entity) SELECT revision,? FROM ly_catalog_epoch WHERE id=1",
                    action.startsWith("product.") ? id.toString() : "*");
        }
    }

    public String encode(Object value) {
        try {
            return json.writeValueAsString(value);
        } catch (JsonProcessingException e) {
            throw new IllegalArgumentException("Cannot encode JSON", e);
        }
    }

    public Object decode(String value) {
        try {
            return json.readValue(value, Object.class);
        } catch (JsonProcessingException e) {
            throw new IllegalArgumentException("Cannot decode JSON", e);
        }
    }

    public Map<String, Object> object(String value) {
        try {
            return json.readValue(value, new TypeReference<>() {});
        } catch (JsonProcessingException e) {
            throw new IllegalArgumentException("Cannot decode JSON object", e);
        }
    }

    public static String uid(String prefix) {
        return prefix + UUID.randomUUID().toString().replace("-", "");
    }

    public static long now() {
        return Instant.now().getEpochSecond();
    }

    public static String digest(String value) {
        return HexFormat.of().formatHex(sha256(value));
    }

    private static byte[] sha256(String value) {
        try {
            return MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }
}
