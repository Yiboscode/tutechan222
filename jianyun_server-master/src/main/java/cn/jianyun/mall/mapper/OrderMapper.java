package cn.jianyun.mall.mapper;

import cn.jianyun.mall.model.Order;
import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.baomidou.mybatisplus.core.toolkit.Wrappers;
import org.apache.ibatis.annotations.Mapper;

@Mapper
public interface OrderMapper extends BaseMapper<Order> {
    default int markRefundPending(String id, String refundId) {
        return update(Wrappers.<Order>lambdaUpdate().eq(Order::getId, id)
                .set(Order::getStatus, "refund_pending").set(Order::getRefundId, refundId));
    }
}
