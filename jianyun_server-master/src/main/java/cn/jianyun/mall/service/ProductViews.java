package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.CatalogMapper;
import org.springframework.stereotype.Service;

import java.util.*;
import java.util.stream.Collectors;

@Service
public class ProductViews {
    private final DataStore db;

    private final CatalogMapper catalog;

    public ProductViews(DataStore db, CatalogMapper catalog) {
        this.db = db;
        this.catalog = catalog;
    }

    public Map<String, Object> view(Map<String, Object> row) { return views(List.of(row)).get(0); }

    public List<Map<String, Object>> views(List<Map<String, Object>> rows) {
        if (rows.isEmpty()) return List.of();
        Set<Object> merchants = new LinkedHashSet<>();
        Set<Object> mediaIds = new LinkedHashSet<>();
        Map<Object, List<?>> images = new HashMap<>();
        for (Map<String, Object> row : rows) {
            merchants.add(row.get("merchant_id"));
            List<?> ids = (List<?>) db.decode((String) row.get("images"));
            images.put(row.get("id"), ids);
            mediaIds.addAll(ids);
            if (row.get("video_id") != null) mediaIds.add(row.get("video_id"));
        }
        Map<Object, Map<String, Object>> merchantRows = indexed(catalog.merchantNames(merchants));
        Map<Object, Map<String, Object>> mediaRows = indexed(mediaIds.isEmpty() ? List.of() : catalog.mediaByIds(mediaIds));
        for (Map<String, Object> asset : mediaRows.values()) {
            asset.remove("path");
            asset.put("url", "/mall-api/media/" + asset.get("id"));
        }
        return rows.stream().map(row -> {
            Map<String, Object> value = new LinkedHashMap<>(row);
            value.put("images", images.get(row.get("id")).stream().map(mediaRows::get).filter(Objects::nonNull).toList());
            value.put("video", mediaRows.get(row.get("video_id")));
            value.put("merchant_name", merchantRows.getOrDefault(row.get("merchant_id"), Map.of()).getOrDefault("name", ""));
            return value;
        }).toList();
    }

    private Map<Object, Map<String, Object>> indexed(List<Map<String, Object>> rows) {
        return rows.stream().collect(Collectors.toMap(row -> row.get("id"), row -> row));
    }
}
