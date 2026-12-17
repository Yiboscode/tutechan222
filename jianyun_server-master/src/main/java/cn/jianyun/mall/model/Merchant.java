package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the merchants table. */
@Getter
@Setter
@TableName("merchants")
public class Merchant {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String name;
    private String cityId;
    private String source;
    private String status;
    private String profile;
}
