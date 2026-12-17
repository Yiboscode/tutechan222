package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the media table. */
@Getter
@Setter
@TableName("media")
public class Media {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String userId;
    private String kind;
    private String mime;
    private String path;
    private Long sizeBytes;
    private Double durationSeconds;
    private Long createdAt;
}
