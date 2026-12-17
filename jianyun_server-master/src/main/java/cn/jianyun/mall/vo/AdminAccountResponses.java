package cn.jianyun.mall.vo;

import cn.jianyun.mall.vo.AdminRows.MerchantVo;
import cn.jianyun.mall.vo.AdminRows.StoreVo;
import cn.jianyun.mall.vo.AuthResponses.UserVo;
import com.fasterxml.jackson.annotation.JsonUnwrapped;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

public final class AdminAccountResponses {
    private AdminAccountResponses() {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record MerchantCreated(@JsonUnwrapped MerchantVo merchant, UserVo user, String temporaryPassword) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record StoreCreated(@JsonUnwrapped StoreVo store, UserVo user, String temporaryPassword) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record UserCreated(@JsonUnwrapped UserVo user, String temporaryPassword) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Reset(String userId, String temporaryPassword, boolean sessionsRevoked, boolean mustChangePassword) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Buyout(String id, String storeId, Long amountCents, String status, String proofMediaId, String note, long createdAt) {}
}
