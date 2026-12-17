package cn.jianyun.mall.service;

import cn.jianyun.mall.request.AccountRequests.WechatLinkRequest;
import cn.jianyun.mall.request.AccountRequests.WechatLoginRequest;
import cn.jianyun.mall.request.AccountRequests.WechatRegistrationRequest;
import cn.jianyun.mall.vo.AuthResponses.WechatSignedInVo;
import cn.jianyun.mall.vo.AuthResponses.WechatRegistrationRequiredVo;
import cn.jianyun.mall.vo.AuthResponses.UserVo;
import cn.jianyun.mall.vo.AuthResponses.SalesBindingVo;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.AuthResponses.WechatRegisterVo;
import cn.jianyun.mall.vo.AuthResponses.WechatLoginVo;
import cn.jianyun.mall.vo.ResponseFlags.LinkedVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.WechatMapper;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Service;

import java.security.SecureRandom;
import java.util.*;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.service.SessionService.*;
import static cn.jianyun.mall.utils.Api.*;

@Service
public class WechatService {
    private static final int TICKET_TTL = 600;
    private static final SecureRandom RANDOM = new SecureRandom();
    private final WechatMapper mapper;
    private final DataStore db;
    private final ResponseMapper responseMapper;
    private final SessionService sessions;
    private final WechatIdentity wechat;
    private final RegistrationRelations relations;

    public WechatService(WechatMapper mapper, DataStore db, SessionService sessions, WechatIdentity wechat, RegistrationRelations relations, ResponseMapper responseMapper) {
        this.db = db;
        this.responseMapper = responseMapper;
        this.mapper = mapper;
        this.sessions = sessions;
        this.wechat = wechat;
        this.relations = relations;
    }

    public ApiResponse<WechatLoginVo> login(WechatLoginRequest body, HttpServletRequest request, HttpServletResponse response) {
        String code = body.code();
        throttle(request.getRemoteAddr(), "login");
        WechatIdentity.Identity identity = wechat.identity(code);
        Login<WechatLoginVo> result = db.transaction(() -> {
            Map<String, Object> user = mapper.boundUser(identity.appId(), identity.openId());
            if (user != null) {
                require(flag(user.get("active")), "ACCOUNT_DISABLED", "该微信绑定的账号已停用，请联系客服", 403);
                Login<WechatSignedInVo> signedIn = signedIn(user);
                return new Login<>(signedIn.body(), signedIn.session());
            }
            mapper.deleteExpiredTickets(now());
            String ticket = random(32);
            mapper.insertLoginTicket(digest(ticket), identity.appId(), identity.openId(), now() + TICKET_TTL, now());
            return new Login<>(new WechatRegistrationRequiredVo("need_register", ticket, TICKET_TTL), null);
        });
        return respond(result, response);
    }

    public ApiResponse<WechatRegisterVo> register(WechatRegistrationRequest body, HttpServletRequest request, HttpServletResponse response) {
        body.validateFields();
        String ticket = body.ticket();
        String name = body.name();
        boolean verified = body.hasPhoneCode();
        String phone = verified ? wechat.phone(body.phoneCode()) : body.phone();
        String referral = body.referralCode();
        String sales = body.salesCode();
        throttle(request.getRemoteAddr(), "register");
        Login<WechatRegisterVo> result = db.transaction(() -> {
            String tokenHash = digest(ticket);
            Map<String, Object> row = mapper.lockLoginTicket(tokenHash);
            require(row != null && number(row.get("expires_at")) > now(),
                    "WECHAT_TICKET", "微信授权已过期，请重新点击「微信一键登录」", 409);
            mapper.deleteLoginTicket(tokenHash);
            Object app = row.get("app_id");
            Object open = row.get("openid");
            require(binding(app, open) == null, "WECHAT_BOUND", "此微信已注册或已关联账号，请直接使用微信登录", 409);
            Object referrer = referral.isEmpty() ? null : relations.resolveReferrer(referral);
            String username;
            do { username = "wx_" + hex(5); }
            while (mapper.usernameExists(username) != null);
            String id = uid("u_");
            mapper.insertWechatUser(id, username, "wechat$" + hex(16), name, phone, referrer, random(9), now());
            writeBinding(id, app, open);
            db.audit(id, "auth.register", "user", id, map("method", "wechat", "phone_verified", verified));
            SalesBindingVo salesBinding = responseMapper.toView(relations.bindCustomer(id, sales, false), SalesBindingVo.class);
            Login<WechatSignedInVo> login = signedIn(mapper.findUser(id));
            WechatSignedInVo member = login.body();
            return new Login<>(new WechatRegisterVo(member.status(), member.user(), member.csrfToken(), member.token(),
                    salesBinding), login.session());
        });
        return respond(result, response);
    }

    public ApiResponse<LinkedVo> link(WechatLinkRequest body, HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = sessions.current(request, response);
        WechatIdentity.Identity identity = wechat.identity(body.code());
        Object userId = user.get("id");
        return db.transaction(() -> {
            Object current = binding(identity.appId(), identity.openId());
            require(current == null || current.equals(userId), "WECHAT_BOUND", "此微信身份已绑定其他账号", 409);
            writeBinding(userId, identity.appId(), identity.openId());
            return data(new LinkedVo(true));
        });
    }

    private void throttle(String ip, String kind) {
        db.transaction(() -> {
            String key = "wechat:" + kind;
            long cutoff = now() - 900;
            mapper.deleteExpiredAttempts(cutoff, key);
            require(mapper.countRecentAttempts(ip, key, cutoff) < 30,
                    "RATE_LIMIT", "微信登录尝试过多，请15分钟后重试", 429);
            mapper.insertLoginAttempt(ip, key, now());
            return null;
        });
    }

    private Object binding(Object app, Object open) {
        return mapper.findLinkedUser(app, open);
    }

    private void writeBinding(Object id, Object app, Object open) {
        long timestamp = now();
        mapper.saveBinding(id, app, open, timestamp);
    }

    private record Login<T>(T body, Session session) {}

    private Login<WechatSignedInVo> signedIn(Map<String, Object> row) {
        sessions.checkSubject(row, true);
        Map<String, Object> config = db.settings();
        SessionService.Session session = sessions.issue(row.get("id"), config);
        db.audit(row.get("id"), "auth.login", "user", row.get("id"), map("method", "wechat"));
        return new Login<>(new WechatSignedInVo("logged_in",
                responseMapper.toView(sessions.publicUser(row, config), UserVo.class), session.csrf(), session.token()), session);
    }

    private <T> ApiResponse<T> respond(Login<T> login, HttpServletResponse response) {
        SessionService.Session session = login.session();
        if (session != null) sessions.cookie(response, session.token(), session.seconds());
        return data(login.body());
    }

    private static String hex(int size) {
        byte[] bytes = new byte[size];
        RANDOM.nextBytes(bytes);
        return HexFormat.of().formatHex(bytes);
    }

}
