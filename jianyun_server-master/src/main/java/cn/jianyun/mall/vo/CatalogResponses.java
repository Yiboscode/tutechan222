package cn.jianyun.mall.vo;

import cn.jianyun.mall.vo.AuthResponses.UserVo;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

import java.util.List;

public final class CatalogResponses {
    private CatalogResponses() {}

    public record CategoryVo(String name, long count) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record PublicStoreVo(String id, String name, String cityId, String communityId, Double latitude,
                                Double longitude, String buyoutStatus) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record BootstrapVo(UserVo user, List<CityVo> cities, List<CommunityVo> communities,
                              PublicConfigVo config, CapabilitiesVo capabilities) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record PublicConfigVo(boolean rulesConfirmed, long merchantBps, long platformBps, long referralBps,
                                 long storeBps, long counterfeitMultiplier, long waterGiftEvery, Long buyoutPriceCents,
                                 long videoMinSeconds, long videoMaxSeconds) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record CapabilitiesVo(boolean payments, String paymentProvider, List<PaymentMethodVo> paymentMethods,
                                  boolean onlinePayment, String alipay, String bankcard, boolean wechatLogin,
                                  boolean paymentConfigured, boolean rulesConfirmed, boolean logistics, String logisticsMode,
                                  boolean maps, boolean sandbox, boolean videoUpload, boolean payouts, String profitsharingMode,
                                  String paymentNote, String payoutNote, String qrcode) {}

    public record PaymentMethodVo(String id, String name, String mode,
                                  @com.fasterxml.jackson.annotation.JsonInclude(com.fasterxml.jackson.annotation.JsonInclude.Include.NON_NULL) Boolean sandbox,
                                  @com.fasterxml.jackson.annotation.JsonInclude(com.fasterxml.jackson.annotation.JsonInclude.Include.NON_EMPTY) List<String> channels) {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record MediaVo(String id, String userId, String kind, String mime, long sizeBytes, Double durationSeconds,
                          long createdAt, String url) {}
}
