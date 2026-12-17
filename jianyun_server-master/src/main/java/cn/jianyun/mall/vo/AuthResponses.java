package cn.jianyun.mall.vo;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

import java.util.List;

public final class AuthResponses {
    private AuthResponses() {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record UserVo(String id, String username, String name, String phone, String role, String cityId,
                         String merchantId, String storeId, Long tier, String referrerId, String referralCode,
                         boolean active, long createdAt, boolean mustChangePassword, String salesUserId,
                         Long salesBoundAt, boolean hasPassword, List<String> permissions,
                         @JsonInclude(JsonInclude.Include.NON_NULL) String userId) implements AdminRowVo {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record RegisterVo(UserVo user, SalesBindingVo salesBinding) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record LoginVo(UserVo user, String csrfToken, @JsonInclude(JsonInclude.Include.NON_NULL) String token) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record SessionVo(UserVo user, String csrfToken) {}

    public sealed interface WechatLoginVo permits WechatRegistrationRequiredVo, WechatSignedInVo {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record WechatRegistrationRequiredVo(String status, String ticket, int expiresIn) implements WechatLoginVo {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record WechatSignedInVo(String status, UserVo user, String csrfToken, String token) implements WechatLoginVo {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record WechatRegisterVo(String status, UserVo user, String csrfToken, String token, SalesBindingVo salesBinding) {}

    public record SalesUserVo(String id, String name) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record SalesBindingVo(String status, boolean changed, SalesUserVo salesUser) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record CurrentSalesBindingVo(boolean bound, SalesUserVo salesUser, Long boundAt) {}
}
