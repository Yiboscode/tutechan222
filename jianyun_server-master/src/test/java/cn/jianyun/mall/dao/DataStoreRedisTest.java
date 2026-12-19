package cn.jianyun.mall.dao;

import cn.jianyun.mall.mapper.SettingMapper;
import cn.jianyun.mall.model.Setting;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.core.io.ByteArrayResource;
import org.springframework.data.redis.RedisConnectionFailureException;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.ValueOperations;
import org.springframework.transaction.PlatformTransactionManager;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.*;

class DataStoreRedisTest {
    private final SettingMapper mapper = mock(SettingMapper.class);
    private final StringRedisTemplate redis = mock(StringRedisTemplate.class);
    @SuppressWarnings("unchecked")
    private final ValueOperations<String, String> values = mock(ValueOperations.class);

    private DataStore fixture(boolean enabled) throws IOException {
        when(redis.opsForValue()).thenReturn(values);
        when(mapper.selectList(any())).thenReturn(List.of(row(40))).thenReturn(List.of(row(90)));
        var defaults = new ByteArrayResource("{\"enabled\":true}".getBytes(StandardCharsets.UTF_8));
        return new DataStore(null, null, null, mapper, new ObjectMapper(), mock(PlatformTransactionManager.class),
                redis, enabled, defaults);
    }

    private static Setting row(int seconds) {
        Setting setting = new Setting();
        setting.setKey("video_max_seconds");
        setting.setValue(Integer.toString(seconds));
        return setting;
    }

    @Test void connectionFailureSkipsSetWithoutReusingOldMysqlValues() throws IOException {
        DataStore store = fixture(true);
        when(values.get(anyString())).thenThrow(new RedisConnectionFailureException("Redis unavailable"));
        assertThat(store.settings()).containsEntry("video_max_seconds", 40);
        assertThat(store.settings()).containsEntry("video_max_seconds", 90);
        verify(values, times(1)).get(anyString());
        verifyNoMoreInteractions(values);
        verify(mapper, times(2)).selectList(any());
    }

    @Test void failedPopulationAlsoStartsCooldown() throws IOException {
        DataStore store = fixture(true);
        doThrow(new RedisConnectionFailureException("Redis unavailable"))
                .when(values).set(anyString(), anyString(), any(Duration.class));
        assertThat(store.settings()).containsEntry("video_max_seconds", 40);
        assertThat(store.settings()).containsEntry("video_max_seconds", 90);
        verify(values, times(1)).get(anyString());
        verify(values, times(1)).set(anyString(), anyString(), eq(Duration.ofMinutes(5)));
    }

    @Test void nullAndIncompleteDocumentsAreReplacedWithAuthoritativeSettings() throws IOException {
        DataStore store = fixture(true);
        when(values.get(anyString())).thenReturn("null", "{}", "{\"enabled\":true}");
        assertThat(store.settings()).containsEntry("video_max_seconds", 40).containsEntry("enabled", true);
        assertThat(store.settings()).containsEntry("video_max_seconds", 90).containsEntry("enabled", true);
        assertThat(store.settings()).containsEntry("video_max_seconds", 90).containsEntry("enabled", true);
        verify(values, times(3)).set(anyString(), anyString(), eq(Duration.ofMinutes(5)));
    }

    @Test void disabledCacheDoesNotTouchRedis() throws IOException {
        DataStore store = fixture(false);
        assertThat(store.settings()).containsEntry("video_max_seconds", 40);
        assertThat(store.settings()).containsEntry("video_max_seconds", 90);
        verifyNoInteractions(redis);
    }
}
