package cn.jianyun.mall.mapper;

import cn.jianyun.mall.model.TrackingCache;
import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import org.apache.ibatis.annotations.Insert;

@org.apache.ibatis.annotations.Mapper
public interface TrackingCacheMapper extends BaseMapper<TrackingCache> {
    @Insert("""
        INSERT INTO tracking_cache (order_id,carrier_code,tracking_no,response,fetched_at)
        VALUES (#{orderId},#{carrierCode},#{trackingNo},#{response},#{fetchedAt})
        ON DUPLICATE KEY UPDATE carrier_code=#{carrierCode}, tracking_no=#{trackingNo},
          response=#{response}, fetched_at=#{fetchedAt}
        """)
    int upsert(TrackingCache row);
}
