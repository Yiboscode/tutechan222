package cn.jianyun.mall.mapper;

import cn.jianyun.mall.model.WechatToken;
import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import org.apache.ibatis.annotations.Mapper;

@Mapper
public interface WechatTokenMapper extends BaseMapper<WechatToken> {
    java.util.Map<String, Object> findToken(@org.apache.ibatis.annotations.Param("appId") String appId);
    int saveToken(@org.apache.ibatis.annotations.Param("appId") String appId,
                  @org.apache.ibatis.annotations.Param("token") Object token,
                  @org.apache.ibatis.annotations.Param("expiry") long expiry);
}
