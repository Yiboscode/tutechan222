package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.SessionMapper;
import org.junit.jupiter.api.Test;
import org.springframework.mock.env.MockEnvironment;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class SessionReadTest {
    private final SessionMapper mapper = mock(SessionMapper.class);
    private final DataStore db = mock(DataStore.class);
    private final SessionService sessions = new SessionService(mapper, db, new MockEnvironment());

    private Map<String, Object> current(long remaining, String tier) {
        var request = new MockHttpServletRequest("GET", "/mall-api/auth/me");
        request.addHeader("Authorization", "Bearer local-test-session");
        var row = new HashMap<String, Object>();
        row.put("role", "user");
        row.put("tier", tier);
        row.put("csrf_token", "local-csrf");
        row.put("expires_at", DataStore.now() + remaining);
        when(mapper.findActiveSession(anyString(), anyLong())).thenReturn(row);
        return sessions.current(request, new MockHttpServletResponse());
    }

    @Test void regularBuyerSkipsSettings() {
        var user = current(7200, null);
        assertEquals(List.of(), user.get("permissions"));
        assertFalse(user.containsKey("csrf_token"));
        verifyNoInteractions(db);
        verify(mapper, never()).renewSession(anyLong(), anyString(), anyLong());
    }

    @Test void tierStillRequiresCurrentPermissions() {
        when(db.settings()).thenReturn(Map.of("permissions", Map.of("gold", List.of("read"))));
        assertEquals(List.of("read"), current(7200, "gold").get("permissions"));
        verify(db).settings();
    }

    @Test void renewalLoadsTheConfiguredDurationForOrdinaryBuyers() {
        when(db.settings()).thenReturn(Map.of("session_seconds", 86400));
        long start = DataStore.now();
        current(300, null);
        verify(db).settings();
        verify(mapper).renewSession(longThat(t -> t >= start + 86400 && t <= DataStore.now() + 86400),
                anyString(), anyLong());
    }
}
