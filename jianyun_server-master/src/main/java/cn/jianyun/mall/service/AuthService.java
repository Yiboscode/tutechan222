package cn.jianyun.mall.service;

import cn.jianyun.mall.request.AccountRequests.LoginRequest;
import cn.jianyun.mall.request.AccountRequests.PasswordChangeRequest;
import cn.jianyun.mall.request.AccountRequests.RegistrationRequest;
import cn.jianyun.mall.vo.AuthResponses.UserVo;
import cn.jianyun.mall.vo.AuthResponses.SalesBindingVo;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.AuthResponses.SessionVo;
import cn.jianyun.mall.vo.AuthResponses.RegisterVo;
import cn.jianyun.mall.vo.ResponseFlags.PasswordVo;
import cn.jianyun.mall.vo.ResponseFlags.LogoutVo;
import cn.jianyun.mall.vo.AuthResponses.LoginVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.UserLoginMapper;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Service;

import java.util.Map;
import java.util.Objects;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.service.SessionService.*;
import static cn.jianyun.mall.utils.Api.*;

@Service
public class AuthService {
    private final UserLoginMapper mapper;
    private final DataStore db;
    private final ResponseMapper responseMapper;
    private final SessionService auth;
    private final RegistrationRelations relations;

    public AuthService(UserLoginMapper mapper, DataStore db, SessionService auth, RegistrationRelations relations, ResponseMapper responseMapper) {
        this.db = db;
        this.responseMapper = responseMapper;
        this.mapper = mapper;
        this.auth = auth;
        this.relations = relations;
    }

    public ApiResponse<RegisterVo> register(RegistrationRequest body, HttpServletRequest request) {
        body.validateFields();
        String username = body.username();
        String name = body.name();
        String phone = body.phone();
        String referral = body.referralCode();
        String sales = body.salesCode();
        String ip = request.getRemoteAddr();
        db.transaction(() -> {
            long cutoff = now() - 3600;
            mapper.deleteExpiredRegistrationAttempts(cutoff);
            require(mapper.countRecentRegistrations(ip, cutoff) < 30,
                    "RATE_LIMIT", "注册尝试过多，请稍后再试", 429);
            mapper.insertLoginAttempt(ip, "register:", now());
            return null;
        });
        String hash = body.passwordHash();
        return db.transaction(() -> {
            Object referrer = referral.isEmpty() ? null : relations.resolveReferrer(referral);
            require(mapper.usernameExists(fold(username)) == null,
                    "USERNAME_EXISTS", "账号已存在", 409);
            String id = uid("u_");
            mapper.insertPasswordUser(id, username, hash, name, phone, referrer, random(9), now());
            Map<String, Object> user = auth.publicUser(mapper.findUser(id), db.settings());
            db.audit(id, "auth.register", "user", id, Map.of());
            Map<String, Object> binding = relations.bindCustomer(id, sales, false);
            return data(new RegisterVo(responseMapper.toView(user, UserVo.class), responseMapper.toView(binding, SalesBindingVo.class)));
        });
    }

    private void checkRate(String ip, String key) {
        long cutoff = now() - 900;
        long ipCount = mapper.countLoginIpAttempts(ip, cutoff);
        long accountCount = mapper.countLoginAccountAttempts(key, cutoff);
        require(ipCount < 20 && accountCount < 10, "RATE_LIMIT", "登录尝试过多，请15分钟后重试", 429);
    }

    private record Login(Session session, Map<String, Object> user) {}

    public ApiResponse<LoginVo> login(LoginRequest body, HttpServletRequest request, HttpServletResponse response) {
        String username = fold(body.username());
        String password = body.password();
        String ip = request.getRemoteAddr();
        String key = "login:" + username;
        checkRate(ip, key);
        Map<String, Object> initial = mapper.findActiveUsername(username);
        Object expected = initial == null ? null : initial.get("password_hash");
        boolean valid = matches(password, expected == null ? DUMMY_HASH : expected) && expected != null;
        Login login = db.transaction(() -> {
            checkRate(ip, key);
            mapper.deleteExpiredLoginAttempts(now() - 900);
            Map<String, Object> row = mapper.lockActiveUsername(username);
            if (!valid || row == null || !Objects.equals(row.get("password_hash"), expected)) {
                mapper.insertLoginAttempt(ip, key, now());
                return null;
            }
            auth.checkSubject(row, true);
            Map<String, Object> config = db.settings();
            SessionService.Session session = auth.issue(row.get("id"), config);
            mapper.clearLoginAttempts(ip, key);
            db.audit(row.get("id"), "auth.login", "user", row.get("id"), Map.of());
            return new Login(session, auth.publicUser(row, config));
        });
        require(login != null, "CREDENTIALS", "账号或密码错误", 401);
        auth.cookie(response, login.session().token(), login.session().seconds());
        String token = body.bearer() ? login.session().token() : null;
        return data(new LoginVo(responseMapper.toView(login.user(), UserVo.class), login.session().csrf(), token));
    }

    public ApiResponse<SessionVo> me(HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = auth.current(request, response);
        return data(new SessionVo(responseMapper.toView(user, UserVo.class), (String) request.getAttribute("csrf_token")));
    }

    public ApiResponse<LogoutVo> logout(HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = auth.current(request, response);
        db.transaction(() -> {
            mapper.deleteSession(digest(token(request)));
            db.audit(user.get("id"), "auth.logout", "user", user.get("id"), Map.of());
            return null;
        });
        auth.cookie(response, "", 0);
        return data(new LogoutVo(true));
    }

    public ApiResponse<PasswordVo> password(PasswordChangeRequest body, HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = auth.current(request, response);
        Object id = user.get("id");
        Object old = mapper.findPasswordHash(id);
        require(!hasPassword(old) || body.matchesOldPassword(old), "PASSWORD", "原密码错误", 403);
        String updated = body.newPasswordHash();
        return db.transaction(() -> {
            Object latest = mapper.lockPasswordHash(id);
            require(latest != null && Objects.equals(old, latest), "PASSWORD_CHANGED", "密码已被修改，请重新登录后重试", 409);
            mapper.updatePasswordHash(updated, id);
            mapper.revokeUserSessions(id);
            db.audit(id, "auth.password_changed", "user", id, Map.of());
            return data(new PasswordVo(true));
        });
    }
}
