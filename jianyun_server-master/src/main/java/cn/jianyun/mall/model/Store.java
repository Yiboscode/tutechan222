package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the stores table. */
@Getter
@Setter
@TableName("stores")
public class Store {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String name;
    private String cityId;
    private String communityId;
    private Integer active;
    private String profile;
    private Double latitude;
    private Double longitude;
    private String coordSystem;
    private String buyoutStatus;
    private String ticketCode;
}
