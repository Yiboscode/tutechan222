package cn.jianyun.mall.vo;

import com.fasterxml.jackson.annotation.JsonProperty;

public final class ResponseFlags {
    private ResponseFlags() {}

    public record HealthVo(String status) {}
    public record DeletedVo(boolean deleted) {}
    public record LinkedVo(boolean linked) {}
    public record LogoutVo(@JsonProperty("logged_out") boolean loggedOut) {}
    public record PasswordVo(@JsonProperty("sessions_revoked") boolean sessionsRevoked) {}
}
