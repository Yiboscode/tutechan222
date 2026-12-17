package cn.jianyun.mall.vo;

import com.fasterxml.jackson.annotation.JsonProperty;

import java.util.List;

public record CartVo(List<ProductVo> items, @JsonProperty("total_cents") long totalCents) {}
