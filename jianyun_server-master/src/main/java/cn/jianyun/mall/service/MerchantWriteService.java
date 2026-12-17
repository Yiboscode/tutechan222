package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.MediaMapper;
import cn.jianyun.mall.mapper.MerchantMapper;
import cn.jianyun.mall.mapper.ProductMapper;
import cn.jianyun.mall.mapper.UserMapper;
import cn.jianyun.mall.model.Media;
import cn.jianyun.mall.model.Merchant;
import cn.jianyun.mall.model.Product;
import cn.jianyun.mall.model.User;
import cn.jianyun.mall.request.MerchantWriteRequests.*;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.AdminRows.MerchantVo;
import cn.jianyun.mall.vo.ProductVo;
import com.baomidou.mybatisplus.core.toolkit.Wrappers;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.Map;
import java.util.Objects;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.*;

@Service
@RequiredArgsConstructor
public class MerchantWriteService {
    private final DataStore db;
    private final Locations locations;
    private final OrderService orders;
    private final ProductViews productViews;
    private final ResponseMapper response;
    private final ProductMapper products;
    private final MediaMapper media;
    private final MerchantMapper merchants;
    private final UserMapper users;

    public ProductVo save(Map<String, Object> user, String id, SaveProduct body) {
        requireMerchant(user);
        boolean create = id == null;
        body.validate(create);
        return db.transaction(() -> {
            String productId = create ? uid("p_") : id;
            String merchantId = (String) user.get("merchant_id");
            String userId = (String) user.get("id");
            Product row = create ? new Product() : products.selectById(id);
            require(create || row != null && merchantId.equals(row.getMerchantId()), "NOT_FOUND", "商品不存在或不属于当前供应商", 404);
            if (create) {
                row.setKind("goods");
                row.setDescription("");
            }
            String city = body.city(create ? (String) user.get("city_id") : row.getCityId());
            require(Objects.equals(user.get("city_id"), city), "CITY_SCOPE", "无权访问其他城市数据", 403);
            locations.check(city, null);
            String name = body.name(row);
            String category = body.category(row);
            long price = body.price(row);
            String description = body.description(row);
            String kind = body.kind(row);
            List<String> images = body.images(create ? List.of() : db.decode(row.getImages()));
            String video = body.video(row);
            images.forEach(image -> checkMedia(userId, image, "image"));
            if (video != null) checkMedia(userId, video, "video");

            long at = now();
            if (create) {
                row.setId(productId);
                row.setMerchantId(merchantId);
                row.setStock(0L);
                row.setCreatedAt(at);
                row.setName(name);
                row.setCategory(category);
                row.setCityId(city);
                row.setKind(kind);
                row.setPriceCents(price);
                row.setDescription(description);
                row.setImages(db.encode(images));
                row.setVideoId(video);
                row.setStatus("pending");
                row.setUpdatedAt(at);
                products.insert(row);
                long stock = body.stock();
                if (stock != 0) orders.inventory(productId, stock, "新建商品初始入库", userId, null);
            } else {
                products.update(null, Wrappers.<Product>lambdaUpdate().eq(Product::getId, productId)
                        .set(Product::getName, name).set(Product::getCategory, category).set(Product::getCityId, city)
                        .set(Product::getKind, kind).set(Product::getPriceCents, price).set(Product::getDescription, description)
                        .set(Product::getImages, db.encode(images)).set(Product::getVideoId, video)
                        .set(Product::getStatus, "pending").set(Product::getUpdatedAt, at));
            }
            db.audit(userId, create ? "product.create" : "product.update", "product", productId, Map.of());
            return response.toView(view(productId), ProductVo.class);
        });
    }

    public ProductVo adjust(Map<String, Object> user, String product, AdjustStock body) {
        requireMerchant(user);
        long delta = body.delta();
        String reason = body.reason();
        String key = body.key();
        return db.transaction(() -> {
            require(products.exists(Wrappers.<Product>lambdaQuery().eq(Product::getId, product)
                            .eq(Product::getMerchantId, user.get("merchant_id"))),
                    "FORBIDDEN", "无权调整此商品库存", 403);
            String digest = orders.payloadHash(body.snapshot(product));
            String userId = (String) user.get("id");
            Map<String, Object> cached = orders.replay("inventory", userId, key, digest);
            if (cached != null) return response.toView(cached, ProductVo.class);
            orders.inventory(product, delta, reason, userId, null);
            Map<String, Object> data = view(product);
            orders.saveReplay("inventory", userId, key, digest, data);
            db.audit(userId, "inventory.adjust", "product", product, map("delta", delta, "reason", reason));
            return response.toView(data, ProductVo.class);
        });
    }

    public MerchantVo profile(Map<String, Object> user, Profile body) {
        requireMerchant(user);
        body.validate();
        return db.transaction(() -> {
            String id = (String) user.get("merchant_id");
            String userId = (String) user.get("id");
            Merchant merchant = merchants.selectById(id);
            require(merchant != null, "NOT_FOUND", "供应商不存在", 404);
            Map<String, Object> profile = db.object(merchant.getProfile());
            for (String field : body.fields()) {
                String value = body.field(field);
                switch (field) {
                    case "phone" -> {
                        if (!value.isEmpty()) users.update(null, Wrappers.<User>lambdaUpdate().eq(User::getId, userId).set(User::getPhone, body.phone()));
                    }
                    case "name" -> {
                        require(!value.isEmpty(), "NAME", "店名不能为空");
                        merchant.setName(value);
                    }
                    case "source" -> merchant.setSource(value);
                    default -> profile.put(field, value);
                }
            }
            merchant.setProfile(db.encode(profile));
            merchants.updateById(merchant);
            db.audit(userId, "merchant.profile", "merchant", id, Map.of());
            profile.putAll(map("id", id, "name", merchant.getName(), "city_id", merchant.getCityId(),
                    "source", merchant.getSource(), "status", merchant.getStatus()));
            return response.merchant(profile);
        });
    }

    private Map<String, Object> view(String id) { return productViews.view(response.toDatabaseFields(products.selectById(id))); }

    private void checkMedia(String userId, String id, String kind) {
        Media row = media.selectById(id);
        require(row != null && kind.equals(row.getKind()), "MEDIA", "媒体不存在或类型不符");
        require(userId.equals(row.getUserId()), "MEDIA_OWNER", "不能使用其他账户的媒体", 403);
    }

    private static void requireMerchant(Map<String, Object> user) {
        require("merchant".equals(user.get("role")), "FORBIDDEN", "当前角色无权执行此操作", 403);
    }
}
