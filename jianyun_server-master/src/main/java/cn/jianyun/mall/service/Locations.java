package cn.jianyun.mall.service;

import cn.jianyun.mall.model.City;
import cn.jianyun.mall.model.Community;
import cn.jianyun.mall.dao.LocationDao;
import org.springframework.stereotype.Service;

import java.util.Map;

import static cn.jianyun.mall.utils.Api.*;

@Service
public class Locations {
    private final LocationDao locations;

    public Locations(LocationDao locations) { this.locations = locations; }

    public void check(String city, String community) {
        City found = locations.city(city);
        require(found != null && flag(found.getActive()), "CITY", "城市不存在或未开通");
        if (community != null && !community.isEmpty()) {
            Community entry = locations.community(community);
            require(entry != null && city.equals(entry.getCityId()) && flag(entry.getActive()),
                    "COMMUNITY", "小区不属于该城市或未开通");
        }
    }

    public static void coordinates(Map<String, Object> data) {
        Object latitude = data.get("latitude");
        Object longitude = data.get("longitude");
        inRange(latitude, 90);
        inRange(longitude, 180);
        require((latitude == null) == (longitude == null), "COORDINATES", "经纬度必须成对提供");
    }

    private static void inRange(Object point, double maximum) {
        require(point == null || point instanceof Number n && Math.abs(n.doubleValue()) <= maximum,
                "COORDINATES", "坐标超出有效范围");
    }
}
