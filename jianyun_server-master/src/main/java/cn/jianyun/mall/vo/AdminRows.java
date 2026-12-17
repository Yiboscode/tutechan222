package cn.jianyun.mall.vo;

import com.fasterxml.jackson.annotation.JsonAnyGetter;
import com.fasterxml.jackson.annotation.JsonIgnore;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

import java.util.List;
import java.util.Map;

public final class AdminRows {
    private AdminRows() {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record MerchantVo(String id, String name, String cityId, String source, String status, @JsonIgnore
                             Map<String, JsonNode> profileFields) implements AdminRowVo {
        @JsonAnyGetter
        public Map<String, JsonNode> fields() { return profileFields; }
    }

    @JsonNaming(SnakeCaseStrategy.class)
    public record StoreVo(String id, String name, String cityId, String communityId, Integer active, Double
                          latitude, Double longitude, String coordSystem, String buyoutStatus, String ticketCode,
                          @JsonIgnore Map<String, JsonNode> profileFields) implements AdminRowVo {
        @JsonAnyGetter
        public Map<String, JsonNode> fields() { return profileFields; }
    }

    @JsonNaming(SnakeCaseStrategy.class)
    public record LicenseVo(String id, String userId, String kind, String mediaId, String number, String status,
                            String note, Long createdAt, Long reviewedAt) implements AdminRowVo {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record SettlementVo(String orderId, List<List<JsonNode>> allocations, Long totalCents, Integer reversed,
                               Long createdAt) implements AdminRowVo {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record WithdrawalVo(String id, String userId, String ownerType, String ownerId, Long amountCents, String
                               status, String note, Long createdAt, Long decidedAt, String paidReference) implements AdminRowVo {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record AuditVo(String id, String actorId, String action, String entityType, String entityId, JsonNode
                          details, Long createdAt) implements AdminRowVo {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record OutboxVo(String id, String operation, String entityId, JsonNode payload, String status, Long
                           createdAt) implements AdminRowVo {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record RefundVo(String id, String orderId, String reason, String type, List<String> evidenceMediaIds,
                           String status, String originalStatus, Long originalTotalCents, Long
                           approvedCompensationCents, String note, Long createdAt, Long decidedAt, String
                           providerReference) implements AdminRowVo {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record LedgerVo(String id, String eventKey, String orderId, String ownerType, String ownerId, Long
                           amountCents, String kind, String note, Long createdAt) implements AdminRowVo {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record TicketRedemptionVo(String id, String batchId, String orderId, String userId, String storeId, Long
                                     quantity, Long createdAt) implements AdminRowVo {}
}
