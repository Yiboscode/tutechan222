package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the communities table. */
@Getter
@Setter
@TableName("communities")
public class Community {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String cityId;
    private String name;
    private Double latitude;
    private Double longitude;
    private Integer active;
}
