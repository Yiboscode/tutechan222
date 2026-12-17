package cn.jianyun.mall.vo;

import com.fasterxml.jackson.annotation.JsonValue;

import java.util.List;
import java.util.Map;

public record PermissionsVo(@JsonValue Map<String, List<String>> byTier) {}
