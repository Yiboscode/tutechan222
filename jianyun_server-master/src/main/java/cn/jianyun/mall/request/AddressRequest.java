package cn.jianyun.mall.request;

import cn.jianyun.mall.model.Address;
import cn.jianyun.mall.utils.Api;
import cn.jianyun.mall.service.Locations;

import java.util.Map;

import static cn.jianyun.mall.utils.Api.*;

public record AddressRequest(String name, String phone, String cityId, String communityId, String detail,
                             Double latitude, Double longitude, String coordSystem, int preferred) {
    public static void validateFields(Map<String, Object> body) {
        allowed(body, "name", "phone", "city_id", "community_id", "detail", "latitude", "longitude", "coord_system", "is_default");
    }

    public static AddressRequest from(Map<String, Object> body, Address saved) {
        Map<String, Object> values = saved == null ? map() : map("name", saved.getName(), "phone", saved.getPhone(),
                "city_id", saved.getCityId(), "community_id", saved.getCommunityId(), "detail", saved.getDetail(),
                "latitude", saved.getLatitude(), "longitude", saved.getLongitude(), "coord_system", saved.getCoordSystem());
        values.putAll(body);
        String name = string(values, "name", 1, 100);
        String city = string(values, "city_id", 1, 100);
        String community = string(values, "community_id", 1, 100);
        String detail = string(values, "detail", 1, 500);
        String phone = Api.phone(values);
        Locations.coordinates(values);
        Object system = values.get("coord_system");
        require(system == null || "".equals(system) || "wgs84".equals(system) || "gcj02".equals(system),
                "COORD_SYSTEM", "坐标系只能是 wgs84 或 gcj02");
        int preferred = bool(body, "is_default", saved != null && flag(saved.getIsDefault())) ? 1 : 0;
        return new AddressRequest(name, phone, city, community, detail, coordinate(values.get("latitude")),
                coordinate(values.get("longitude")), "".equals(system) ? null : (String) system, preferred);
    }

    private static Double coordinate(Object value) {
        return value == null ? null : ((Number) value).doubleValue();
    }

    public Address toModel(String id, String user) {
        Address address = new Address();
        address.setId(id);
        address.setUserId(user);
        address.setName(name);
        address.setPhone(phone);
        address.setCityId(cityId);
        address.setCommunityId(communityId);
        address.setDetail(detail);
        address.setLatitude(latitude);
        address.setLongitude(longitude);
        address.setCoordSystem(coordSystem);
        address.setIsDefault(preferred);
        return address;
    }
}
