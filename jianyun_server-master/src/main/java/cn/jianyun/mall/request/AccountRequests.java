package cn.jianyun.mall.request;

import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.utils.Api;
import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.util.Collection;
import java.util.Map;

import static cn.jianyun.mall.utils.Api.require;

public final class AccountRequests {
    private AccountRequests() {}

    public static final class RegistrationRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public RegistrationRequest(ObjectNode fields) { super(fields); }

        public void validateFields() { allowOnly("username", "password", "name", "phone", "referral_code", "sales_code"); }
        public String username() { return text("username", 3, 64); }
        public String name() { return text("name", 1, 100); }
        public String phone() { return Api.phone(selectedFields("phone")); }
        public String referralCode() { return value("referral_code") == null ? "" : text("referral_code", 0, 128); }
        public String salesCode() { return value("sales_code") == null ? "" : text("sales_code", 0, 128); }
        public String passwordHash() { return SessionService.passwordHash(value("password")); }
    }

    public static final class LoginRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public LoginRequest(ObjectNode fields) { super(fields); }

        public String username() { return text("username", 3, 64); }
        public String password() {
            Object password = value("password");
            require(password instanceof String p && SessionService.length(p) >= 1 && SessionService.length(p) <= 128,
                    "CREDENTIALS", "账号或密码错误", 401);
            return (String) password;
        }
        public boolean bearer() { return "bearer".equals(value("client")); }
    }

    public static final class PasswordChangeRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public PasswordChangeRequest(ObjectNode fields) { super(fields); }

        public boolean matchesOldPassword(Object hash) { return SessionService.matches(value("old_password"), hash); }
        public String newPasswordHash() { return SessionService.passwordHash(value("new_password")); }
    }

    public static final class WechatLoginRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public WechatLoginRequest(ObjectNode fields) { super(fields); }

        public String code() {
            allowOnly("code");
            return text("code", 1, 512);
        }
    }

    public static final class WechatLinkRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public WechatLinkRequest(ObjectNode fields) { super(fields); }

        public String code() {
            Object code = value("code");
            Api.query(code instanceof String s && SessionService.length(s) >= 1 && SessionService.length(s) <= 512);
            return (String) code;
        }
    }

    public static final class WechatRegistrationRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public WechatRegistrationRequest(ObjectNode fields) { super(fields); }

        public void validateFields() { allowOnly("ticket", "name", "phone", "phone_code", "referral_code", "sales_code"); }
        public String ticket() { return text("ticket", 20, 128); }
        public String name() { return text("name", 1, 100); }
        public String phone() { return Api.phone(selectedFields("phone")); }
        public boolean hasPhoneCode() { return truthy(value("phone_code")); }
        public String phoneCode() {
            Object code = value("phone_code");
            require(code instanceof String s && SessionService.length(s) >= 1 && SessionService.length(s) <= 512,
                    "PHONE_CODE", "手机号授权凭证无效");
            return (String) code;
        }
        public String referralCode() { return truthy(value("referral_code")) ? text("referral_code", 0, 128) : ""; }
        public String salesCode() { return truthy(value("sales_code")) ? text("sales_code", 0, 128) : ""; }
        private boolean truthy(Object value) {
            return value != null && !Boolean.FALSE.equals(value) && !"".equals(value)
                    && !(value instanceof Number n && n.doubleValue() == 0)
                    && !(value instanceof Collection<?> c && c.isEmpty()) && !(value instanceof Map<?, ?> m && m.isEmpty());
        }
    }

    public static final class SalesBindingRequest extends JsonRequest {
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public SalesBindingRequest(ObjectNode fields) { super(fields); }

        public String code() {
            allowOnly("code");
            return text("code", 4, 40);
        }
    }
}
