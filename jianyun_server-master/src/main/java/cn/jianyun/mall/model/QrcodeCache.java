package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the qrcode_cache table. */
@Getter
@Setter
@TableName("qrcode_cache")
public class QrcodeCache {
    @TableId(value = "cache_key", type = IdType.INPUT)
    private String cacheKey;
    private String mime;
    private byte[] data;
    private String source;
    private Long createdAt;
}
