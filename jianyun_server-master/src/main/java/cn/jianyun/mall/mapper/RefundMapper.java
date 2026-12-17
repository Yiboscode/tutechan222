package cn.jianyun.mall.mapper;

import cn.jianyun.mall.model.Refund;
import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.baomidou.mybatisplus.core.toolkit.Wrappers;
import org.apache.ibatis.annotations.Mapper;

@Mapper
public interface RefundMapper extends BaseMapper<Refund> {
    default Refund findByOrderId(String orderId) {
        return selectOne(Wrappers.<Refund>lambdaQuery().eq(Refund::getOrderId, orderId));
    }

    default int reopen(Refund refund) {
        return update(Wrappers.<Refund>lambdaUpdate().eq(Refund::getId, refund.getId())
                .set(Refund::getReason, refund.getReason()).set(Refund::getType, refund.getType())
                .set(Refund::getEvidenceMediaIds, refund.getEvidenceMediaIds()).set(Refund::getStatus, "requested")
                .set(Refund::getOriginalStatus, refund.getOriginalStatus()).set(Refund::getNote, "")
                .set(Refund::getCreatedAt, refund.getCreatedAt()).set(Refund::getDecidedAt, null));
    }
}
