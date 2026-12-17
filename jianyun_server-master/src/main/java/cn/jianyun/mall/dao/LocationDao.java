package cn.jianyun.mall.dao;

import cn.jianyun.mall.mapper.CityMapper;
import cn.jianyun.mall.mapper.CommunityMapper;
import cn.jianyun.mall.model.City;
import cn.jianyun.mall.model.Community;
import com.baomidou.mybatisplus.core.toolkit.Wrappers;
import org.springframework.stereotype.Repository;

import java.util.List;

@Repository
public class LocationDao {
    private final CityMapper cities;
    private final CommunityMapper communities;

    public LocationDao(CityMapper cities, CommunityMapper communities) {
        this.cities = cities;
        this.communities = communities;
    }

    public City city(String id) { return cities.selectById(id); }

    public Community community(String id) { return communities.selectById(id); }

    public List<City> activeCities() {
        return cities.selectList(Wrappers.<City>lambdaQuery().eq(City::getActive, 1).orderByAsc(City::getName));
    }

    public List<Community> activeCommunities(String city) {
        return communities.selectList(Wrappers.<Community>lambdaQuery().eq(Community::getActive, 1)
                .eq(!city.isEmpty(), Community::getCityId, city).orderByAsc(Community::getName));
    }

    public void insert(City city) { cities.insert(city); }

    public void insert(Community community) { communities.insert(community); }

    public void update(City city) { cities.updateById(city); }

    public void update(Community community) {
        communities.update(Wrappers.<Community>lambdaUpdate().eq(Community::getId, community.getId())
                .set(Community::getName, community.getName()).set(Community::getActive, community.getActive())
                .set(Community::getLatitude, community.getLatitude()).set(Community::getLongitude, community.getLongitude()));
    }
}
