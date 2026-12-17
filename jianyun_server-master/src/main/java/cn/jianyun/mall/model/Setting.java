package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the settings table. */
@Getter
@Setter
@TableName("settings")
public class Setting {
    @TableId(value = "`key`", type = IdType.INPUT)
    private String key;
    private String value;
}
