package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the licenses table. */
@Getter
@Setter
@TableName("licenses")
public class License {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String userId;
    private String kind;
    private String mediaId;
    private String number;
    private String status;
    private String note;
    private Long createdAt;
    private Long reviewedAt;
}
