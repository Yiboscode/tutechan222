package cn.jianyun.mall.dao;

import cn.jianyun.mall.mapper.AddressMapper;
import cn.jianyun.mall.model.Address;
import com.baomidou.mybatisplus.core.toolkit.Wrappers;
import org.springframework.stereotype.Repository;

import java.util.List;

@Repository
public class AddressDao {
    private final AddressMapper mapper;

    public AddressDao(AddressMapper mapper) { this.mapper = mapper; }

    public List<Address> active(Object user) {
        return mapper.selectList(Wrappers.<Address>lambdaQuery().eq(Address::getUserId, user).eq(Address::getActive, 1)
                .orderByDesc(Address::getIsDefault).orderByAsc(Address::getId));
    }

    public Address findActive(String id, Object user) {
        return mapper.selectOne(Wrappers.<Address>lambdaQuery().eq(Address::getId, id).eq(Address::getUserId, user)
                .eq(Address::getActive, 1));
    }

    public void clearDefaults(Object user) {
        mapper.update(Wrappers.<Address>lambdaUpdate().eq(Address::getUserId, user).set(Address::getIsDefault, 0));
    }

    public void insert(Address address) { mapper.insert(address); }

    public void update(Address address) {
        mapper.update(Wrappers.<Address>lambdaUpdate().eq(Address::getId, address.getId())
                .set(Address::getName, address.getName()).set(Address::getPhone, address.getPhone())
                .set(Address::getCityId, address.getCityId()).set(Address::getCommunityId, address.getCommunityId())
                .set(Address::getDetail, address.getDetail()).set(Address::getLatitude, address.getLatitude())
                .set(Address::getLongitude, address.getLongitude()).set(Address::getCoordSystem, address.getCoordSystem())
                .set(Address::getIsDefault, address.getIsDefault()));
    }

    public Address find(String id) { return mapper.selectById(id); }

    public boolean deactivate(String id, Object user) {
        return mapper.update(Wrappers.<Address>lambdaUpdate().eq(Address::getId, id).eq(Address::getUserId, user)
                .set(Address::getActive, 0)) != 0;
    }
}
