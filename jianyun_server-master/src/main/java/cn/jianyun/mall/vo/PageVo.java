package cn.jianyun.mall.vo;

import com.fasterxml.jackson.annotation.JsonProperty;

import java.util.List;

public record PageVo<T>(List<T> items, long total, int page, @JsonProperty("page_size") int pageSize) {}
