package cn.jianyun.mall.request;

import cn.jianyun.mall.utils.Api;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;

import java.util.Map;
import java.util.Set;
import java.util.TreeSet;

import static cn.jianyun.mall.utils.Api.require;

/** Keeps on-wire JSON types and distinguishes omitted fields from explicit nulls for PATCH. */
public abstract class JsonRequest {
    private static final ObjectMapper JSON = new ObjectMapper();
    private final ObjectNode fields;

    protected JsonRequest(ObjectNode fields) {
        this.fields = fields;
    }

    protected String text(String key, int min, int max) {
        return Api.textValue(value(key), key, min, max);
    }

    protected long integer(String key, long min, long max) {
        return Api.integerValue(value(key), key, min, max);
    }

    protected Object value(String key) {
        return JSON.convertValue(fields.get(key), Object.class);
    }

    protected Object valueOr(String key, Object fallback) {
        return fields.has(key) ? value(key) : fallback;
    }

    protected boolean supplied(String key) {
        return fields.has(key);
    }

    protected void allowOnly(String... names) {
        Set<String> unknown = new TreeSet<>();
        fields.fieldNames().forEachRemaining(unknown::add);
        unknown.removeAll(Set.of(names));
        require(unknown.isEmpty(), "UNKNOWN_FIELDS", "请求包含未支持字段: " + String.join(",", unknown));
    }

    protected Map<String, Object> selectedFields(String... keys) {
        Map<String, Object> selected = Api.map();
        for (String key : keys) {
            if (supplied(key)) selected.put(key, value(key));
        }
        return selected;
    }

    protected Map<String, Object> suppliedFields() {
        return JSON.convertValue(fields, new TypeReference<>() {});
    }

    protected JsonNode node(String key) {
        return fields.get(key);
    }
}
