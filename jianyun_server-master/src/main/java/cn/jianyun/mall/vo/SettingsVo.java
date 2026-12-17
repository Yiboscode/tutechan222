package cn.jianyun.mall.vo;

import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

import java.util.List;
import java.util.Map;

@JsonNaming(SnakeCaseStrategy.class)
public record SettingsVo(boolean rulesConfirmed, long merchantBps, long platformBps, long referralBps,
                         long storeBps, long counterfeitMultiplier, long waterGiftEvery, long sessionSeconds,
                         long paymentExpirySeconds, Long buyoutPriceCents, long videoMinSeconds, long videoMaxSeconds,
                         Map<String, List<String>> permissions) {}
