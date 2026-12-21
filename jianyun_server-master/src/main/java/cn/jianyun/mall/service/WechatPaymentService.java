package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.dao.PaymentDao;
import cn.jianyun.mall.mapper.IntegrationEventMapper;
import cn.jianyun.mall.mapper.PaymentIntegrationMapper;
import cn.jianyun.mall.mapper.RefundMapper;
import cn.jianyun.mall.mapper.WechatMapper;
import cn.jianyun.mall.model.IntegrationAttempt;
import cn.jianyun.mall.model.IntegrationEvent;
import cn.jianyun.mall.model.Order;
import cn.jianyun.mall.model.Refund;
import cn.jianyun.mall.request.WechatPaymentRequest;
import cn.jianyun.mall.utils.Api;
import cn.jianyun.mall.utils.QrImage;
import cn.jianyun.mall.vo.OrderVo;
import cn.jianyun.mall.vo.WechatPaymentResponses.*;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.io.IOException;
import java.io.InputStream;
import java.time.Instant;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Set;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.*;

@Service
@RequiredArgsConstructor
public class WechatPaymentService {
    private final WechatPayGateway gateway;
    private final PaymentChannels channels;
    private final PaymentDao paymentDao;
    private final ProfitSharingService shares;
    private final WechatIdentity identity;
    private final OrderService orders;
    private final RefundDecisionService refunds;
    private final RefundMapper refundMapper;
    private final PaymentIntegrationMapper mapper;
    private final IntegrationEventMapper events;
    private final WechatMapper bindings;
    private final DataStore db;
    private final ObjectMapper json;

    public Prepay create(Map<String, Object> user, String id, WechatPaymentRequest body, String ip) {
        String mode = body == null ? "native" : body.mode();
        String code = body == null ? null : body.wxCode();
        Order order = orders.requireOrder(id, false);
        orders.access(user, order, true);
        require("pending_payment".equals(order.getStatus()) && order.getTotalCents() > 0, "ORDER_STATE", "订单当前无需付款", 409);
        require(order.getExpiresAt() != null && order.getExpiresAt() > now(), "ORDER_EXPIRED", "订单已过付款期限，请重新下单", 409);
        require(flag(db.settings().get("rules_confirmed")), "RULES_UNCONFIRMED", "平台尚未确认分账与赔付规则，暂不能启用真实支付", 503);
        gateway.requireConfigured();
        require(channels.wechatProducts().contains(mode), "PAYMENT_MODE", "商户尚未开通该微信支付方式", 409);
        Payee payee = recipient(order, "app".equals(mode));
        if (payee.app()) {
            require(code == null || code.isEmpty(), "PAYMENT_MODE", "APP 支付无需小程序登录凭证");
            require("disabled".equals(OrderService.profitsharingMode()), "PAYMENT_MODE", "APP 支付暂不支持自动分账", 409);
        }
        String userId = (String) user.get("id");
        String openid = null;
        if ("jsapi".equals(mode)) {
            openid = code == null || code.isEmpty() ? mapper.openid(userId, gateway.appId()) : link(userId, code);
            require(openid != null && !openid.isEmpty(), "WECHAT_BINDING", "请先关联当前微信身份", 409);
        }
        IntegrationAttempt attempt = db.transaction(() -> {
            Order locked = orders.requireOrder(id, true);
            orders.access(user, locked, true);
            require("pending_payment".equals(locked.getStatus()) && locked.getExpiresAt() != null && locked.getExpiresAt() > now()
                            && order.getTotalCents().equals(locked.getTotalCents()) && order.getMerchantId().equals(locked.getMerchantId()),
                    "ORDER_STATE", "请重新确认订单状态", 409);
            require(paymentDao.latestAlipay(id, false) == null, "PAYMENT_STARTED", "订单已发起支付宝支付，请先查询原支付结果", 409);
            String number = orderNumber(locked, payee);
            mapper.ensure("payment", id, number, now());
            var current = mapper.attempt("payment", id);
            require(isAppPayment(current) == payee.app(), "PAYMENT_STARTED", "请回到原发起支付的应用继续付款或查询结果", 409);
            require(current != null && number.equals(current.getExternalNo()),
                    "PAYMENT_CHANGED", "订单原收款配置不一致，请联系商家核实", 409);
            // The existing sharing policy binds receivers to the mini-program AppID.
            if (payee.app()) require(!shares.prepare(locked), "PAYMENT_MODE", "APP 支付暂不支持自动分账", 409);
            return current;
        });
        Prepay payment;
        try {
            payment = prepay(order, attempt, mode, ip, openid, payee);
        } catch (RuntimeException exception) {
            db.transaction(() -> mapper.updateAttempt("payment", id, db.encode(Map.of("provider_state", "PREPAY_UNCERTAIN")), null, now()));
            throw exception;
        }
        db.transaction(() -> {
            Map<String, Object> fields = map("provider", payment.provider(), "mode", mode, "order_id", id, "status", payment.status());
            mapper.updateAttempt("payment", id, db.encode(fields), null, now());
            db.audit(userId, "payment.created", "order", id, Map.of("mode", mode));
            return null;
        });
        return payment;
    }

    private String link(String user, String code) {
        WechatIdentity.Identity value = identity.identity(code);
        return db.transaction(() -> {
            String other = bindings.findLinkedUser(value.appId(), value.openId());
            require(other == null || user.equals(other), "WECHAT_BOUND",
                    "当前微信已绑定其他平台账号，无法用于本账号付款。请改用已绑定本账号的微信，或先在原账号解绑后再试。", 409);
            bindings.saveBinding(user, value.appId(), value.openId(), now());
            return (String) value.openId();
        });
    }

    private record Payee(String sub, String appId, boolean app) {}

    private Payee recipient(Order order, boolean app) {
        String sub = order.getMerchantId() == null ? null : channels.wechatRoutes().get(order.getMerchantId());
        require(sub != null && !sub.equals(gateway.merchantId()), "PAYMENT_MERCHANT", "此商户尚未开通微信支付", 409);
        String appId = app ? gateway.androidAppId() : gateway.appId();
        require(!app || (!channels.partner() && sub.isEmpty() && appId != null && !appId.isBlank()
                        && !appId.equals(gateway.appId())), "PAYMENT_CHANGED", "APP 收款配置不一致，请联系商家核实", 409);
        return new Payee(sub, appId, app);
    }

    // This immutable number is reserved before contacting WeChat. A timeout or an early
    // callback cannot erase the application binding. Existing P numbers are unchanged.
    static boolean isAppPayment(IntegrationAttempt attempt) {
        return attempt != null && attempt.getExternalNo() != null && attempt.getExternalNo().startsWith("A");
    }

    private String orderNumber(Order order, Payee payee) {
        String identity = order.getId() + "|" + order.getMerchantId() + "|" + gateway.merchantId()
                + "|" + payee.appId() + "|" + payee.sub();
        return (payee.app() ? "A" : "P") + digest(identity).substring(0, 31);
    }

    private Payee verifyRecipient(Order order, IntegrationAttempt attempt) {
        Payee payee = recipient(order, isAppPayment(attempt));
        require(attempt != null && orderNumber(order, payee).equals(attempt.getExternalNo()),
                "PAYMENT_CHANGED", "订单原收款配置不一致，请联系商家核实", 409);
        return payee;
    }

    private Prepay prepay(Order order, IntegrationAttempt attempt, String mode, String ip, String openid, Payee payee) {
        require(Set.of("native", "h5", "jsapi", "app").contains(mode), "PAYMENT_MODE", "不支持的支付方式");
        Map<String, Object> payload = map("description", "澧沄臻品商城订单 " + order.getNumber(), "out_trade_no", attempt.getExternalNo(),
                "notify_url", gateway.origin() + "/mall-api/payments/wechat/notify",
                "amount", map("total", order.getTotalCents(), "currency", "CNY"));
        if (channels.partner()) {
            payload.putAll(map("sp_mchid", gateway.merchantId(), "sp_appid", payee.appId(), "sub_mchid", payee.sub()));
        } else {
            payload.putAll(map("mchid", gateway.merchantId(), "appid", payee.appId()));
            if (!payee.app() && db.transaction(() -> shares.prepare(orders.requireOrder(order.getId(), true))))
                payload.put("settle_info", map("profit_sharing", true));
        }
        payload.put("time_expire", DateTimeFormatter.ISO_OFFSET_DATE_TIME.format(Instant.ofEpochSecond(order.getExpiresAt()).atOffset(ZoneOffset.UTC)));
        if ("jsapi".equals(mode)) payload.put("payer", map(channels.partner() ? "sp_openid" : "openid", openid));
        if ("h5".equals(mode)) payload.put("scene_info", map("payer_client_ip", ip, "h5_info", map("type", "Wap")));
        JsonNode result = gateway.request("POST", (channels.partner() ? "/v3/pay/partner/transactions/" : "/v3/pay/transactions/") + mode, payload);
        String nativeUrl = null;
        String qr = null;
        String h5Url = null;
        PaymentParams params = null;
        switch (mode) {
            case "native" -> {
                nativeUrl = field(result, "code_url", "PAYMENT_PROVIDER", "支付服务未返回付款二维码", 502);
                qr = QrImage.dataUrl(nativeUrl);
            }
            case "h5" -> h5Url = field(result, "h5_url", "PAYMENT_PROVIDER", "支付服务未返回付款链接", 502);
            case "jsapi", "app" -> {
                String prepayId = field(result, "prepay_id", "PAYMENT_PROVIDER", "支付服务未返回预支付单", 502);
                require(!prepayId.isBlank() && prepayId.length() <= 64 && prepayId.chars().noneMatch(Character::isWhitespace),
                        "PAYMENT_PROVIDER", "支付服务返回的预支付单无效", 502);
                String packageValue = payee.app() ? prepayId : "prepay_id=" + prepayId;
                String timestamp = Long.toString(now());
                String nonce = SessionService.random(24);
                String signature = gateway.sign(payee.appId() + "\n" + timestamp + "\n" + nonce + "\n" + packageValue + "\n");
                params = payee.app()
                        ? new AppParams(payee.appId(), gateway.merchantId(), prepayId, "Sign=WXPay", nonce, timestamp, signature)
                        : new Jsapi(payee.appId(), timestamp, nonce, packageValue, "RSA", signature);
            }
        }
        return new Prepay("wechatpay", mode, order.getId(), "pending_payment", nativeUrl, qr, h5Url, h5Url, params,
                payee.app() ? order.getTotalCents() : null);
    }

    public OrderVo refresh(Map<String, Object> user, String id) {
        Order order = orders.requireOrder(id, false);
        orders.access(user, order, true);
        if (order.getPaidAt() != null) return orders.view(order);
        IntegrationAttempt attempt = mapper.attempt("payment", id);
        require(attempt != null, "PAYMENT_TRADE", "尚未发起微信付款", 404);
        JsonNode reply = query(order, attempt);
        if (!"SUCCESS".equals(reply.path("trade_state").textValue())) return orders.paymentView(id, reply.path("trade_state").textValue());
        return db.transaction(() -> orders.view(accept(reply, ReplyKind.QUERY)));
    }

    public Reconcile reconcile() {
        List<String> recovered = new ArrayList<>();
        List<ReconcileError> errors = new ArrayList<>();
        if (gateway.configured()) {
            for (IntegrationAttempt attempt : mapper.awaitingPayment(20)) {
                String id = attempt.getEntityId();
                try {
                    JsonNode status = query(orders.requireOrder(id, false), attempt);
                    String accepted = db.transaction(() -> {
                        Order order = "SUCCESS".equals(status.path("trade_state").textValue()) ? accept(status, ReplyKind.QUERY) : null;
                        Map<String, Object> updated = db.object(attempt.getResponse());
                        updated.put("provider_state", status.path("trade_state").textValue());
                        mapper.updateAttempt("payment", id, db.encode(updated), null, now());
                        return order == null ? null : order.getId();
                    });
                    if (accepted != null) recovered.add(accepted);
                } catch (RuntimeException exception) {
                    db.transaction(() -> mapper.updateAttempt("payment", id, null, null, now()));
                    errors.add(new ReconcileError(id, errorCode(exception)));
                }
            }
        }
        orders.expirePending();
        return new Reconcile(recovered, errors);
    }

    private JsonNode query(Order order, IntegrationAttempt attempt) {
        Payee payee = verifyRecipient(order, attempt);
        String trade = attempt.getExternalNo();
        JsonNode reply = channels.partner()
                ? gateway.request("GET", "/v3/pay/partner/transactions/out-trade-no/" + trade
                        + "?sp_mchid=" + gateway.merchantId() + "&sub_mchid=" + payee.sub(), null)
                : gateway.query(trade);
        // Keep the original attempt and its APP binding. A retry always uses the same merchant order number.
        if (payee.app() && reply.isMissingNode()) return json.createObjectNode().put("trade_state", "NOT_FOUND");
        require(!"NOT_FOUND".equals(reply.path("trade_state").textValue())
                        && trade.equals(reply.path("out_trade_no").textValue()) && subject(reply, ReplyKind.QUERY, payee),
                "PAYMENT_QUERY_MISMATCH", "支付查询响应主体或订单不一致", 502);
        if (payee.app()) {
            require(reply.path("trade_state").isTextual() && !reply.path("trade_state").textValue().isBlank(),
                    "PAYMENT_QUERY_MISMATCH", "支付查询缺少交易状态", 502);
            // An unpaid query can omit amount or its components. Never accept conflicting values.
            JsonNode amount = reply.path("amount");
            if (!amount.isMissingNode()) {
                require(amount.isObject() && (!amount.has("currency") || "CNY".equals(amount.path("currency").textValue()))
                                && (!amount.has("total") || cents(amount.path("total"))
                                && amount.path("total").longValue() == order.getTotalCents()),
                        "PAYMENT_QUERY_MISMATCH", "支付查询币种或金额与订单不一致", 502);
            }
        }
        return reply;
    }

    private enum ReplyKind { QUERY, NOTIFICATION, REFUND }

    private boolean subject(JsonNode reply, ReplyKind kind, Payee payee) {
        boolean payment = kind != ReplyKind.REFUND;
        // WeChat makes trade_type optional on queries but mandatory on APP payment notifications.
        if (payment && (kind == ReplyKind.NOTIFICATION || reply.has("trade_type"))
                && payee.app() != "APP".equals(reply.path("trade_type").textValue())) return false;
        if (channels.partner()) {
            return gateway.merchantId().equals(reply.path("sp_mchid").textValue())
                    && payee.sub().equals(reply.path("sub_mchid").textValue())
                    && (!payment && !reply.hasNonNull("sp_appid") || payee.appId().equals(reply.path("sp_appid").textValue()));
        }
        return gateway.merchantId().equals(reply.path("mchid").textValue()) && !reply.hasNonNull("sub_mchid")
                && (!payment && !reply.hasNonNull("appid") || payee.appId().equals(reply.path("appid").textValue()));
    }

    private Order accept(JsonNode result, ReplyKind kind) {
        String number = result.path("out_trade_no").textValue();
        IntegrationAttempt attempt = mapper.byNumber("payment", number);
        require(attempt != null && number != null && number.equals(attempt.getExternalNo()), "PAYMENT_ORDER", "支付商户订单号未登记", 400);
        Order order = orders.requireOrder(attempt.getEntityId(), true);
        require(subject(result, kind, verifyRecipient(order, attempt)), "PAYMENT_SUBJECT", "支付商户或应用不匹配", 400);
        JsonNode amount = result.path("amount");
        require("CNY".equals(amount.path("currency").textValue()) && cents(amount.path("total")),
                "PAYMENT_CURRENCY", "支付币种或金额格式不匹配", 400);
        require(amount.path("total").longValue() == order.getTotalCents(), "PAYMENT_AMOUNT", "微信支付金额不一致", 409);
        require("SUCCESS".equals(result.path("trade_state").textValue()), "PAYMENT_STATE", "支付尚未成功", 409);
        String reference = field(result, "transaction_id", "PAYMENT_REFERENCE", "支付流水号缺失", 400);
        return orders.markPaid(attempt.getEntityId(), reference, "wechat", amount.path("total").longValue(), false);
    }

    public Acknowledgement notify(WechatPayGateway.MessageHeaders headers, InputStream input, boolean refund) throws IOException {
        byte[] body = input.readNBytes(65537);
        require(body.length <= 65536, "WEBHOOK_SIZE", "支付通知过大", 413);
        gateway.requireConfigured();
        gateway.verify(headers, body);
        JsonNode event;
        try {
            event = json.readTree(body);
        } catch (IOException exception) {
            throw new Api.Error("WEBHOOK_FORMAT", "支付通知结构无效", 400);
        }
        require(event != null && event.isObject(), "WEBHOOK_FORMAT", "支付通知结构无效");
        String eventId = event.path("id").textValue();
        require(eventId != null && !eventId.isEmpty() && SessionService.length(eventId) <= 128, "WEBHOOK_ID", "通知标识无效");
        require(event.path("resource").isObject(), "WEBHOOK_FORMAT", "支付通知资源无效");
        JsonNode decrypted = gateway.decrypt(event.path("resource"));
        require(decrypted != null && decrypted.isObject(), "WEBHOOK_FORMAT", "支付通知资源无效");
        String type = event.path("event_type").textValue();
        if (refund) {
            require("REFUND.SUCCESS".equals(type) && "SUCCESS".equals(decrypted.path("refund_status").textValue()), "WEBHOOK_TYPE", "退款尚未成功");
        } else {
            require("TRANSACTION.SUCCESS".equals(type), "WEBHOOK_TYPE", "支付事件类型不匹配");
        }
        String hash = hash(body);
        db.transaction(() -> {
            IntegrationEvent old = events.selectById(eventId);
            if (old != null) {
                require(hash.equals(old.getBodyHash()), "WEBHOOK_CONFLICT", "同一通知标识的数据不一致", 409);
                return null;
            }
            String id = refund ? acceptRefund(decrypted) : accept(decrypted, ReplyKind.NOTIFICATION).getId();
            IntegrationEvent stored = new IntegrationEvent();
            stored.setEventId(eventId);
            stored.setKind(refund ? "refund" : "payment");
            stored.setBodyHash(hash);
            stored.setEntityId(id);
            stored.setStatus("processed");
            stored.setCreatedAt(now());
            events.insert(stored);
            return null;
        });
        return new Acknowledgement("SUCCESS", "成功");
    }

    private String acceptRefund(JsonNode reply) {
        String number = reply.path("out_refund_no").textValue();
        IntegrationAttempt attempt = mapper.byNumber("refund", number);
        require(attempt != null, "REFUND_ORDER", "退款单未登记", 400);
        Refund row = refundMapper.selectById(attempt.getEntityId());
        require(row != null, "NOT_FOUND", "退款不存在", 404);
        Order order = orders.requireOrder(row.getOrderId(), true);
        Payee payee = verifyRecipient(order, mapper.attempt("payment", order.getId()));
        require(subject(reply, ReplyKind.REFUND, payee), "PAYMENT_SUBJECT", "退款商户不匹配");
        String reference = refundReference(reply, order, refunds.amount(row, order), number, 400);
        refunds.markRefunded(row, order, reference);
        return row.getId();
    }

    String refundReference(JsonNode reply, Order order, long expected, String number, int status) {
        require(number.equals(reply.path("out_refund_no").textValue()) && order.getPaidReference() != null
                        && order.getPaidReference().equals(reply.path("transaction_id").textValue()),
                "REFUND_REFERENCE", "退款原支付流水不一致", status);
        JsonNode amount = reply.path("amount");
        require(cents(amount.path("refund")) && cents(amount.path("total")) && "CNY".equals(amount.path("currency").textValue())
                        && amount.path("refund").longValue() == expected && amount.path("total").longValue() == order.getPaidCents(),
                "REFUND_AMOUNT", "退款金额与原实付不一致", status);
        return field(reply, "refund_id", "REFUND_REFERENCE", "退款流水号缺失", status);
    }

    JsonNode submitRefund(Refund refund, Order order, long amount, String number) {
        require("wechat".equals(order.getPaymentProvider()), "REFUND_PROVIDER", "该订单不属于微信支付，不能使用此退款通道", 409);
        String reason = refund.getReason();
        if (reason == null) reason = "订单退款";
        int length = Math.min(SessionService.length(reason), 80);
        Payee payee = verifyRecipient(order, mapper.attempt("payment", order.getId()));
        Map<String,Object> fields = map("transaction_id", order.getPaidReference(), "out_refund_no", number,
                        "reason", reason.substring(0, reason.offsetByCodePoints(0, length)),
                        "notify_url", gateway.origin() + "/mall-api/refunds/wechat/notify",
                        "amount", map("refund", amount, "total", order.getPaidCents(), "currency", "CNY"));
        if (channels.partner()) fields.put("sub_mchid", payee.sub());
        return gateway.request("POST", "/v3/refund/domestic/refunds", fields);
    }

    IntegrationAttempt ensure(String kind, String id) {
        return db.transaction(() -> {
            mapper.ensure(kind, id, ("payment".equals(kind) ? "P" : "R") + digest(id).substring(0, 31), now());
            return mapper.attempt(kind, id);
        });
    }

    private static String hash(byte[] body) {
        try {
            return java.util.HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(body));
        } catch (NoSuchAlgorithmException exception) {
            throw new IllegalStateException(exception);
        }
    }

    private static boolean cents(JsonNode value) { return value.isIntegralNumber() && value.canConvertToLong(); }

    private static String field(JsonNode value, String field, String code, String error, int status) {
        String text = value.path(field).textValue();
        require(text != null && !text.isEmpty(), code, error, status);
        return text;
    }

    static String errorCode(RuntimeException exception) {
        return exception instanceof Api.Error api ? api.code() : "PROVIDER_FAILURE";
    }
}
