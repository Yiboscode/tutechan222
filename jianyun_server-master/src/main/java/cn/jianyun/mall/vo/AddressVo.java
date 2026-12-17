package cn.jianyun.mall.vo;

import cn.jianyun.mall.model.Address;
import com.fasterxml.jackson.databind.PropertyNamingStrategies;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

@JsonNaming(PropertyNamingStrategies.SnakeCaseStrategy.class)
public record AddressVo(String id, String userId, String name, String phone, String cityId, String communityId, String detail,
                        Double latitude, Double longitude, String coordSystem, Integer isDefault, Integer active) {
    public static AddressVo from(Address address) {
        return new AddressVo(address.getId(), address.getUserId(), address.getName(), address.getPhone(), address.getCityId(),
                address.getCommunityId(), address.getDetail(), address.getLatitude(), address.getLongitude(),
                address.getCoordSystem(), address.getIsDefault(), address.getActive());
    }
}
