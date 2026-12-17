package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the addresses table. */
@Getter
@Setter
@TableName("addresses")
public class Address {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String userId;
    private String name;
    private String phone;
    private String cityId;
    private String communityId;
    private String detail;
    private Double latitude;
    private Double longitude;
    private String coordSystem;
    private Integer isDefault;
    private Integer active;
}
