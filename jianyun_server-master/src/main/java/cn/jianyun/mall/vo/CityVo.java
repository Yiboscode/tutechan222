package cn.jianyun.mall.vo;

import cn.jianyun.mall.model.City;

public record CityVo(String id, String name, Integer active) implements AdminRowVo {
    public static CityVo from(City city) {
        return new CityVo(city.getId(), city.getName(), city.getActive());
    }
}
