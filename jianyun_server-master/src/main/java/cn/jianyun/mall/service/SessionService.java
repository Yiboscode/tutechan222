package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.SessionMapper;
import jakarta.servlet.http.Cookie;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.dao.DataAccessException;
import org.springframework.core.env.Environment;
import org.springframework.core.env.Profiles;
import org.springframework.http.HttpHeaders;
import org.springframework.http.ResponseCookie;
import org.springframework.stereotype.Service;

import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.Base64;
import java.util.HashMap;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.Set;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.PBEKeySpec;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.*;

@Service
public class SessionService {
    private static final HexFormat HEX = HexFormat.of();
    private static final SecureRandom RANDOM = new SecureRandom();
    private static final int ROUNDS = 600_000;
    public static final String DUMMY_HASH = "pbkdf2_sha256$" + ROUNDS + "$" + "00".repeat(16) + "$" + "00".repeat(32);
    private static final String COOKIE = "mall_session";
    private static final Set<String> PASSWORD_EXCEPTIONS = Set.of("/mall-api/auth/password", "/mall-api/auth/me",
            "/mall-api/auth/logout", "/mall-api/bootstrap", "/mall-api/health");

    private final SessionMapper mapper;
    private final DataStore db;
    private final boolean development;

    public SessionService(SessionMapper mapper, DataStore db, Environment environment) {
        this.db = db;
        this.mapper = mapper;
        this.development = environment.acceptsProfiles(Profiles.of("test & !prod"))
                && environment.getProperty("mall.sandbox-enabled", Boolean.class, false);
    }

    public boolean development() { return development; }

    public Map<String, Object> current(HttpServletRequest request, HttpServletResponse response) {
        String token = token(request);
        require(token != null && !token.isEmpty(), "UNAUTHENTICATED", "请先登录", 401);
        String hash = digest(token);
        Map<String, Object> session = mapper.findActiveSession(hash, now());
        require(session != null, "UNAUTHENTICATED", "登录已过期或已撤销", 401);
        checkSubject(session, false);
        String csrf = (String) session.get("csrf_token");
        if (!Set.of("GET", "HEAD", "OPTIONS").contains(request.getMethod()) && !bearer(request)) {
            String provided = request.getHeader("X-CSRF-Token");
            require(provided != null && MessageDigest.isEqual(provided.getBytes(StandardCharsets.UTF_8),
                    csrf.getBytes(StandardCharsets.UTF_8)), "CSRF", "请求验证失败，请刷新页面重试", 403);
        }
        request.setAttribute("csrf_token", csrf);
        long remaining = number(session.get("expires_at")) - now();
        boolean renew = remaining > 0 && remaining <= 3600;
        // Only tier permissions and an imminent renewal need the settings snapshot.
        Map<String, Object> config = renew || session.get("tier") != null ? db.settings() : Map.of();
        Map<String, Object> user = publicUser(session, config);
        if (renew) {
            long seconds = number(config.get("session_seconds"));
            try {
                mapper.renewSession(now() + seconds, hash, now());
                if (request.getHeader("Authorization") == null) cookie(response, token, seconds);
            } catch (DataAccessException ignored) {
                // A valid session can still be used if renewal fails.
            }
        }
        require(!flag(user.get("must_change_password")) || PASSWORD_EXCEPTIONS.contains(request.getRequestURI()),
                "MUST_CHANGE_PASSWORD", "临时密码须先修改密码后才能继续使用", 403);
        return user;
    }

    public void checkSubject(Map<String, Object> user, boolean login) {
        if ("merchant".equals(user.get("role"))) {
            require("approved".equals(mapper.merchantStatus(user.get("merchant_id"))),
                    "MERCHANT_INACTIVE", login ? "供应商尚未获批或已停用" : "供应商尚未通过审核或已停用", 403);
        }
        if ("store".equals(user.get("role"))) {
            require(flag(mapper.storeActive(user.get("store_id"))),
                    "STORE_INACTIVE", "门店已停用", 403);
        }
    }

    public Map<String, Object> admin(HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = current(request, response);
        require("admin".equals(user.get("role")), "FORBIDDEN", "当前角色无权执行此操作", 403);
        return user;
    }

    public Map<String, Object> publicUser(Map<String, Object> row, Map<String, Object> config) {
        Map<String, Object> user = new HashMap<>(row);
        if (user.containsKey("password_hash")) user.put("has_password", hasPassword(user.remove("password_hash")));
        user.remove("username_fold");
        user.remove("csrf_token");
        user.remove("expires_at");
        if (user.containsKey("session_created_at")) user.put("created_at", user.remove("session_created_at"));
        user.put("active", flag(user.get("active")));
        user.put("must_change_password", flag(user.get("must_change_password")));
        Object tier = user.get("tier");
        Object permissions = tier == null ? null : ((Map<?, ?>) config.get("permissions")).get(tier.toString());
        user.put("permissions", "admin".equals(user.get("role")) ? List.of("*") : permissions == null ? List.of() : permissions);
        return user;
    }

    public record Session(String token, String csrf, long seconds) {}

    public Session issue(Object userId, Map<String, Object> config) {
        String token = random(40);
        String csrf = random(32);
        long seconds = number(config.get("session_seconds"));
        mapper.deleteExpiredSessions(now());
        mapper.insertSession(digest(token), userId, csrf, now() + seconds, now());
        return new Session(token, csrf, seconds);
    }

    public static String token(HttpServletRequest request) {
        if (bearer(request)) return request.getHeader("Authorization").substring(7).strip();
        if (request.getCookies() != null) {
            for (Cookie item : request.getCookies()) {
                if (COOKIE.equals(item.getName())) return item.getValue();
            }
        }
        return null;
    }

    private static boolean bearer(HttpServletRequest request) {
        String header = request.getHeader("Authorization");
        return header != null && header.startsWith("Bearer ");
    }

    public void cookie(HttpServletResponse response, String token, long seconds) {
        response.addHeader(HttpHeaders.SET_COOKIE, ResponseCookie.from(COOKIE, token).httpOnly(true)
                .secure(!development() || "1".equals(System.getenv("MALL_SECURE_COOKIE")))
                .sameSite("Lax").path("/mall-api").maxAge(seconds).build().toString());
    }

    public static String fold(String username) {
        return username.chars().collect(StringBuilder::new,
                (builder, c) -> builder.append((char) (c >= 'A' && c <= 'Z' ? c + ('a' - 'A') : c)),
                StringBuilder::append).toString();
    }

    public static boolean hasPassword(Object value) {
        return value instanceof String s && !s.startsWith("wechat$");
    }

    public static String passwordHash(Object value) {
        require(value instanceof String s && length(s) >= 10 && length(s) <= 128,
                "PASSWORD_POLICY", "密码须为10至128个字符");
        String password = (String) value;
        require(StandardCharsets.UTF_8.newEncoder().canEncode(password), "PASSWORD_POLICY", "密码含无效字符");
        byte[] salt = new byte[16];
        RANDOM.nextBytes(salt);
        return "pbkdf2_sha256$" + ROUNDS + "$" + HEX.formatHex(salt) + "$" + HEX.formatHex(derive(password, salt, ROUNDS));
    }

    public static boolean matches(Object password, Object hash) {
        if (!(password instanceof String s) || length(s) > 128 || !(hash instanceof String h)) return false;
        try {
            String[] fields = h.split("\\$", -1);
            if (fields.length != 4 || !fields[0].equals("pbkdf2_sha256")) return false;
            int rounds = Integer.parseInt(fields[1]);
            byte[] salt = HEX.parseHex(fields[2]);
            byte[] digest = HEX.parseHex(fields[3]);
            return rounds >= 1 && rounds <= 2_000_000 && salt.length == 16 && digest.length == 32
                    && StandardCharsets.UTF_8.newEncoder().canEncode(s)
                    && MessageDigest.isEqual(derive(s, salt, rounds), digest);
        } catch (IllegalArgumentException e) {
            return false;
        }
    }

    public static int length(String value) { return value.codePointCount(0, value.length()); }

    public static String random(int bytes) {
        byte[] value = new byte[bytes];
        RANDOM.nextBytes(value);
        return Base64.getUrlEncoder().withoutPadding().encodeToString(value);
    }

    private static byte[] derive(String password, byte[] salt, int rounds) {
        PBEKeySpec key = new PBEKeySpec(password.toCharArray(), salt, rounds, 256);
        try {
            return SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(key).getEncoded();
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        } finally {
            key.clearPassword();
        }
    }
}
