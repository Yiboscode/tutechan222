package cn.jianyun.mall.mapper;

import cn.jianyun.mall.model.Media;
import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.baomidou.mybatisplus.core.toolkit.Wrappers;
import org.apache.ibatis.annotations.Mapper;

@Mapper
public interface MediaMapper extends BaseMapper<Media> {
    default boolean ownedBy(String mediaId, String userId) {
        return exists(Wrappers.<Media>lambdaQuery().eq(Media::getId, mediaId).eq(Media::getUserId, userId));
    }
}
