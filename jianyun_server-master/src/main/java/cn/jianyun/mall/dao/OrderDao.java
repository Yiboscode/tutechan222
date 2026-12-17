package cn.jianyun.mall.dao;

import cn.jianyun.mall.mapper.OrderMapper;
import cn.jianyun.mall.model.Order;
import org.springframework.stereotype.Repository;

@Repository
public class OrderDao {
    private final OrderMapper mapper;

    public OrderDao(OrderMapper mapper) {
        this.mapper = mapper;
    }

    public void insert(Order order) {
        mapper.insert(order);
    }
}
