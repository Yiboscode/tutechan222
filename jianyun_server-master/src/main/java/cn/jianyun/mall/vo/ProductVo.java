package cn.jianyun.mall.vo;

import cn.jianyun.mall.vo.CatalogResponses.MediaVo;
import cn.jianyun.mall.vo.OrderVo.ReviewVo;
import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.databind.PropertyNamingStrategies.SnakeCaseStrategy;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

import java.util.List;

@JsonNaming(SnakeCaseStrategy.class)
public record ProductVo(String id, String name, String category, String cityId, String merchantId, String kind,
                        long priceCents, long stock, String status, String description, List<MediaVo> images,
                        String videoId, long salesCount, long createdAt, long updatedAt, String reviewNote,
                        MediaVo video, String merchantName,
                        @JsonInclude(JsonInclude.Include.NON_NULL) List<ReviewVo> reviews,
                        @JsonInclude(JsonInclude.Include.NON_NULL) Long quantity,
                        @JsonInclude(JsonInclude.Include.NON_NULL) String productId) implements AdminRowVo {}
