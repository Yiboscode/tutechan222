package cn.jianyun.mall.vo;

import cn.jianyun.mall.vo.CatalogResponses.CapabilitiesVo;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;
import java.util.List;

public record IntegrationStatusVo(CapabilitiesVo capabilities, List<Job> jobs) {
    @JsonNaming(SnakeCaseStrategy.class)
    public record Job(String id, String operation, String entityId, String status, long createdAt, Long attempts, String lastError) {}
}
