package cn.jianyun.mall.model;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Getter;
import lombok.Setter;

/** Maps the products table. */
@Getter
@Setter
@TableName("products")
public class Product {
    @TableId(value = "id", type = IdType.INPUT)
    private String id;
    private String name;
    private String category;
    private String cityId;
    private String merchantId;
    private String kind;
    private Long priceCents;
    private Long stock;
    private String status;
    private String description;
    private String images;
    private String videoId;
    private Long salesCount;
    private Long createdAt;
    private Long updatedAt;
    private String reviewNote;
}
