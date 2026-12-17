package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the cities table. */
@Getter
@Setter
@TableName("cities")
public class City {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String name;
    private Integer active;
}
