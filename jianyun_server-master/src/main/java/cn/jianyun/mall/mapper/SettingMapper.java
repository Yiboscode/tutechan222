package cn.jianyun.mall.mapper;

import cn.jianyun.mall.model.Setting;
import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Insert;
import org.apache.ibatis.annotations.Param;

@Mapper
public interface SettingMapper extends BaseMapper<Setting> {
    @Insert("""
            INSERT INTO settings (`key`, value) VALUES (#{key}, #{value})
            ON DUPLICATE KEY UPDATE value = #{value}
            """)
    void upsert(@Param("key") String key, @Param("value") String value);
}
