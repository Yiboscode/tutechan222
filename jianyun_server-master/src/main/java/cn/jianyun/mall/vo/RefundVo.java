package cn.jianyun.mall.vo;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

@JsonNaming(SnakeCaseStrategy.class)
public record RefundVo(String id, String orderId, String reason, String type, String evidenceMediaIds, String status,
                       String originalStatus, long originalTotalCents, long approvedCompensationCents, String note,
                       long createdAt, Long decidedAt, String providerReference,
                       @JsonInclude(JsonInclude.Include.NON_NULL) Long amountCents,
                       @JsonInclude(JsonInclude.Include.NON_NULL) Long expectedCompensationCents,
                       @JsonInclude(JsonInclude.Include.NON_NULL) String orderNumber) {}
