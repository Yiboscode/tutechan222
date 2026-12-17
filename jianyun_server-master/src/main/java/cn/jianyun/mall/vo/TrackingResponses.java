package cn.jianyun.mall.vo;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

import java.util.List;

public final class TrackingResponses {
    private TrackingResponses() {}

    public sealed interface TrackingVo permits Community, Mock, Express {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Community(String source, List<OrderVo.DeliveryEventVo> events, String status, String riderId)
            implements TrackingVo {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Mock(String source, boolean simulated, String message, String trackingNo, String carrierCode,
                       String status, List<OrderVo.DeliveryEventVo> events, long queriedAt) implements TrackingVo {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Express(String source, boolean simulated, String trackingNo, String carrierCode, String state,
                          List<ExpressEvent> events, long queriedAt, @JsonInclude(JsonInclude.Include.NON_NULL) Boolean cached)
            implements TrackingVo {
        public Express cacheHit() {
            return new Express(source, simulated, trackingNo, carrierCode, state, events, queriedAt, true);
        }
    }

    @JsonInclude(JsonInclude.Include.NON_NULL)
    @JsonNaming(SnakeCaseStrategy.class)
    public record ExpressEvent(String time, String ftime, String context, String areaCode, String areaName,
                               String status, String statusCode, String location, String areaCenter,
                               String areaPinYin, String number, String courierName, String courierMobile) {}
}
