package cn.jianyun.mall.vo;

import cn.jianyun.mall.model.Community;
import com.fasterxml.jackson.databind.PropertyNamingStrategies;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

@JsonNaming(PropertyNamingStrategies.SnakeCaseStrategy.class)
public record CommunityVo(String id, String cityId, String name, Double latitude, Double longitude, Integer active) implements AdminRowVo {
    public static CommunityVo from(Community community) {
        return new CommunityVo(community.getId(), community.getCityId(), community.getName(), community.getLatitude(),
                community.getLongitude(), community.getActive());
    }
}
