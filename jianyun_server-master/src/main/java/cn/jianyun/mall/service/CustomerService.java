package cn.jianyun.mall.service;

import cn.jianyun.mall.model.Address;
import cn.jianyun.mall.request.AddressRequest;
import java.util.List;
import cn.jianyun.mall.request.CommerceRequests.AddressWriteRequest;
import cn.jianyun.mall.request.CommerceRequests.CartAddRequest;
import cn.jianyun.mall.request.CommerceRequests.CartQuantityRequest;
import cn.jianyun.mall.vo.ProductVo;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.PageVo;
import cn.jianyun.mall.vo.ResponseFlags.DeletedVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.dao.AddressDao;
import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.CartMapper;
import cn.jianyun.mall.vo.AddressVo;
import cn.jianyun.mall.vo.CartVo;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.annotation.Transactional;

import java.util.Map;

import static cn.jianyun.mall.dao.DataStore.uid;
import static cn.jianyun.mall.utils.Api.*;

@Service
public class CustomerService {
    private final CartMapper mapper;
    private final DataStore db;
    private final ResponseMapper responseMapper;
    private final AddressDao addresses;
    private final SessionService auth;
    private final Locations locations;
    private final ProductViews products;

    public CustomerService(CartMapper mapper, DataStore db, SessionService auth, Locations locations, ProductViews products, AddressDao addresses, ResponseMapper responseMapper) {
        this.db = db;
        this.responseMapper = responseMapper;
        this.mapper = mapper;
        this.addresses = addresses;
        this.auth = auth;
        this.locations = locations;
        this.products = products;
    }

    public ApiResponse<PageVo<AddressVo>> addresses(HttpServletRequest request, HttpServletResponse response) {
        return page(addresses.active(auth.current(request, response).get("id")).stream().map(AddressVo::from).toList());
    }

    public ApiResponse<AddressVo> addAddress(AddressWriteRequest body, HttpServletRequest request, HttpServletResponse response) {
        return saveAddress(null, body, auth.current(request, response).get("id"));
    }

    public ApiResponse<AddressVo> patchAddress(String id, AddressWriteRequest body,
                        HttpServletRequest request, HttpServletResponse response) {
        return saveAddress(id, body, auth.current(request, response).get("id"));
    }

    private ApiResponse<AddressVo> saveAddress(String id, AddressWriteRequest body, Object user) {
        body.validateFields();
        return db.transaction(() -> {
            Address saved = id == null ? null : addresses.findActive(id, user);
            require(id == null || saved != null, "NOT_FOUND", "地址不存在", 404);
            AddressRequest input = body.resolve(saved);
            locations.check(input.cityId(), input.communityId());
            if (input.preferred() == 1) addresses.clearDefaults(user);
            Address address = input.toModel(id == null ? uid("ad_") : id, (String) user);
            if (id == null) addresses.insert(address);
            else addresses.update(address);
            return data(AddressVo.from(addresses.find(address.getId())));
        });
    }

    public ApiResponse<DeletedVo> deleteAddress(String id, HttpServletRequest request, HttpServletResponse response) {
        Object user = auth.current(request, response).get("id");
        return db.transaction(() -> {
            require(addresses.deactivate(id, user),
                    "NOT_FOUND", "地址不存在", 404);
            return data(new DeletedVo(true));
        });
    }

    public ApiResponse<CartVo> cart(HttpServletRequest request, HttpServletResponse response) {
        return cartView(auth.current(request, response).get("id"));
    }

    private ApiResponse<CartVo> cartView(Object user) {
        List<Map<String, Object>> items = products.views(mapper.cartItems(user));
        long total = 0;
        for (Map<String, Object> item : items) {
            item.put("product_id", item.get("id"));
            total += number(item.get("price_cents")) * number(item.get("quantity"));
        }
        return data(new CartVo(responseMapper.toViews(items, ProductVo.class), total));
    }

    // Serialize only changes to one owner's basket. The owner lock precedes the product lock.
    // READ_COMMITTED also makes each addition observe the previous committed quantity after a wait.
    private Object cartOwner(HttpServletRequest request, HttpServletResponse response) {
        Object user = auth.current(request, response).get("id");
        require(mapper.lockOwner(user) != null, "UNAUTHENTICATED", "请重新登录", 401);
        return user;
    }

    @Transactional(isolation = Isolation.READ_COMMITTED)
    public ApiResponse<CartVo> addCart(CartAddRequest body, HttpServletRequest request, HttpServletResponse response) {
        Object user = cartOwner(request, response);
        String product = body.productId();
        Object stock = mapper.availableStock(product);
        require(stock != null, "PRODUCT_UNAVAILABLE", "商品当前不可购买", 409);
        Long old = mapper.findQuantity(user, product);
        long total = body.quantity() + (old == null ? 0 : old);
        require(total <= Math.min(number(stock), 10000), "OUT_OF_STOCK", "库存不足或商品数量超限", 409);
        mapper.saveQuantity(user, product, total);
        return cartView(user);
    }

    @Transactional(isolation = Isolation.READ_COMMITTED)
    public ApiResponse<CartVo> patchCart(String id, CartQuantityRequest body,
                     HttpServletRequest request, HttpServletResponse response) {
        Object user = cartOwner(request, response);
        long quantity = body.quantity();
        Object stock = mapper.availableStock(id);
        require(stock != null && number(stock) >= quantity, "OUT_OF_STOCK", "商品不可用或库存不足", 409);
        require(mapper.updateQuantity(quantity, user, id) != 0,
                "NOT_FOUND", "购物车项目不存在", 404);
        return cartView(user);
    }

    @Transactional(isolation = Isolation.READ_COMMITTED)
    public ApiResponse<CartVo> deleteCart(String id, HttpServletRequest request, HttpServletResponse response) {
        Object user = cartOwner(request, response);
        mapper.removeItem(user, id);
        return cartView(user);
    }
}
