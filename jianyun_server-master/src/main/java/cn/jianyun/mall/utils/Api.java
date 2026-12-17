package cn.jianyun.mall.utils;

import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.PageVo;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;

public final class Api {
    private Api() {}

    public static Map<String, Object> map(Object... pairs) {
        Map<String, Object> result = new LinkedHashMap<>();
        for (int i = 0; i < pairs.length; i += 2) result.put((String) pairs[i], pairs[i + 1]);
        return result;
    }

    public static <T> ApiResponse<T> data(T value) {
        return new ApiResponse<>(value);
    }

    public static <T> ApiResponse<PageVo<T>> page(List<T> items) {
        return page(items, items.size(), 1, 100);
    }

    public static <T> ApiResponse<PageVo<T>> page(List<T> items, long total, int page, int size) {
        return data(new PageVo<>(items, total, page, size));
    }

    public static void require(boolean condition, String code, String message) {
        require(condition, code, message, 400);
    }

    public static void require(boolean condition, String code, String message, int status) {
        if (!condition) throw new Error(code, message, status);
    }

    public static void allowed(Map<String, Object> body, String... names) {
        Set<String> unknown = new TreeSet<>(body.keySet());
        unknown.removeAll(Set.of(names));
        require(unknown.isEmpty(), "UNKNOWN_FIELDS", "请求包含未支持字段: " + String.join(",", unknown));
    }

    public static String string(Map<String, Object> body, String key, int min, int max) {
        return textValue(body.get(key), key, min, max);
    }

    public static String textValue(Object value, String key, int min, int max) {
        require(value instanceof String, "VALIDATION", key + "须为文本");
        String text = ((String) value).strip();
        int length = text.codePointCount(0, text.length());
        require(length >= min && length <= max, "VALIDATION", key + "长度须为" + min + "至" + max);
        return text;
    }

    public static long integer(Map<String, Object> body, String key, long min, long max) {
        return integerValue(body.get(key), key, min, max);
    }

    public static long integerValue(Object value, String key, long min, long max) {
        require((value instanceof Integer || value instanceof Long) && number(value) >= min && number(value) <= max,
                "VALIDATION", key + "须为" + min + "至" + max + "的整数");
        return number(value);
    }

    public static boolean bool(Map<String, Object> body, String key, boolean fallback) {
        Object value = body.getOrDefault(key, fallback);
        require(value instanceof Boolean, "VALIDATION", key + "须为布尔值");
        return (boolean) value;
    }

    public static String phone(Map<String, Object> body) {
        String value = string(body, "phone", 1, 30);
        require(value.matches("[+0-9 ()-]{5,30}"), "PHONE", "联系电话格式无效");
        return value;
    }

    public static void pagination(int page, int size, int maxPage) {
        require(page >= 1 && page <= maxPage && size >= 1 && size <= 100,
                "VALIDATION", "请求字段类型或格式无效", 422);
    }

    public static void query(boolean condition) {
        require(condition, "VALIDATION", "请求字段类型或格式无效", 422);
    }

    public static long number(Object value) {
        return ((Number) value).longValue();
    }

    public static boolean flag(Object value) {
        return Boolean.TRUE.equals(value) || value instanceof Number n && n.longValue() != 0;
    }

    public static final class Error extends RuntimeException {
        private final String code;
        private final int status;

        public Error(String code, String message, int status) {
            super(message);
            this.code = code;
            this.status = status;
        }

        public String code() { return code; }
        public int status() { return status; }
    }
}
