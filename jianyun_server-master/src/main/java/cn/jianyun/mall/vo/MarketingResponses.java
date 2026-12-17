package cn.jianyun.mall.vo;

import cn.jianyun.mall.vo.AdminRows.LicenseVo;
import cn.jianyun.mall.vo.AuthResponses.UserVo;
import com.fasterxml.jackson.annotation.JsonUnwrapped;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

import java.util.List;

public final class MarketingResponses {
    private MarketingResponses() {}

    @JsonNaming(SnakeCaseStrategy.class)
    public record Requirements(int directRecruits, int individualLicenseAt, int companyLicenseAt) {}
    @JsonNaming(SnakeCaseStrategy.class)
    public record Me(UserVo user, Long tier, String tierName, long validRecruits, String referralCode,
                     List<String> permissions, List<LicenseVo> licenses, Requirements requirements) {}
    @JsonNaming(SnakeCaseStrategy.class)
    public record Member(String id, String name, Long tier, String cityId, Integer active) {}
    public sealed interface Report permits TeamReport, CityReport {}
    @JsonNaming(SnakeCaseStrategy.class)
    public record TeamReport(long teamCount, @JsonUnwrapped WorkbenchVo.Earnings earnings) implements Report {}
    @JsonNaming(SnakeCaseStrategy.class)
    public record CityReport(String cityId, long completedOrderCount, long revenueCents) implements Report {}
}
