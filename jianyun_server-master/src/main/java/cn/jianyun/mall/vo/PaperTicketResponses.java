package cn.jianyun.mall.vo;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

import java.util.List;

public final class PaperTicketResponses {
    private PaperTicketResponses() {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Ticket(String id, String serial, String batchId, String status, String statusText, String storeId,
                         String storeName, String productId, String productName, Long redeemedAt, String redeemedByName,
                         String redeemedByRole, String redeemNote, Long voidedAt, String voidReason, long createdAt) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Batch(String id, String storeId, String productId, String storeName, String productName, long quantity,
                        long firstSeq, String hotline, String terms, String note, String createdBy, long createdAt,
                        String createdByName, long redeemedCount, long voidCount, String firstSerial, String lastSerial,
                        long issuedCount, @JsonInclude(JsonInclude.Include.NON_NULL) Integer voided) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Lookup(Ticket ticket, boolean canRedeem, String reason) {}

    public record Redemption(Ticket ticket, boolean already, @JsonInclude(JsonInclude.Include.NON_NULL) String message) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record StoreOption(String id, String name, String cityId, String cityName, String communityName) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record ProductOption(String id, String name, String cityId, long priceCents, String merchantName) {}

    public record QrStatus(String source, String env, boolean printable, String warning, String hint) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Options(List<StoreOption> stores, List<ProductOption> products, int maxBatch, String defaultTerms, QrStatus qrcode) {}
}
