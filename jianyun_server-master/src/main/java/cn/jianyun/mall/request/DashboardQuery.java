package cn.jianyun.mall.request;

import cn.jianyun.mall.utils.Api;

import java.time.LocalDate;
import java.time.ZoneOffset;
import java.time.format.DateTimeParseException;
import java.time.temporal.ChronoUnit;

public record DashboardQuery(LocalDate from, LocalDate to, long lower, long upper, String city) {
    private static final ZoneOffset CHINA = ZoneOffset.ofHours(8);

    public static DashboardQuery from(String from, String to, String city) {
        try {
            LocalDate end = to.isEmpty() ? LocalDate.now(CHINA) : LocalDate.parse(to);
            LocalDate start = from.isEmpty() ? end.minusDays(29) : LocalDate.parse(from);
            Api.require(!start.isAfter(end), "DATE", "开始日期不得晚于结束日期");
            Api.require(ChronoUnit.DAYS.between(start, end) < 366, "DATE", "图表统计区间最长366天");
            return new DashboardQuery(start, end, start.atStartOfDay().toEpochSecond(CHINA),
                    end.plusDays(1).atStartOfDay().toEpochSecond(CHINA), city);
        } catch (DateTimeParseException e) {
            throw new Api.Error("DATE", "日期须为YYYY-MM-DD", 400);
        }
    }
}
