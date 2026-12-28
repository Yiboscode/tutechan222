package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.dao.PaymentDao;
import cn.jianyun.mall.mapper.PaymentIntegrationMapper;
import cn.jianyun.mall.model.BankCard;
import cn.jianyun.mall.model.Order;
import cn.jianyun.mall.model.PaymentChallenge;
import cn.jianyun.mall.model.PaymentTrade;
import cn.jianyun.mall.request.PaymentRequests.*;
import cn.jianyun.mall.utils.Api;
import cn.jianyun.mall.utils.QrImage;
import cn.jianyun.mall.vo.CatalogResponses.PaymentMethodVo;
import cn.jianyun.mall.vo.OrderVo;
import cn.jianyun.mall.vo.PaymentResponses.*;
import cn.jianyun.mall.vo.WechatPaymentResponses.Reconcile;
import cn.jianyun.mall.vo.WechatPaymentResponses.ReconcileError;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.nio.ByteBuffer;
import java.net.URLDecoder;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.HexFormat;
import java.util.Locale;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.*;

@Service
@RequiredArgsConstructor
public class PaymentService {
    private static final int MAX_CARDS = 5;
    private static final int CHALLENGE_TTL = 300;
    private static final int MAX_ATTEMPTS = 5;
    private static final int NOTIFY_LIMIT = 65536;
    private static final String SMS_NOTE = "模拟环境不发送短信，验证码直接显示在页面上";
    private static final SecureRandom RANDOM = new SecureRandom();
    private static final Map<String, String> BANKS = Map.of("622202", "中国工商银行", "622208", "中国工商银行",
            "621700", "中国建设银行", "622848", "中国农业银行", "621661", "中国银行", "622588", "招商银行",
            "622262", "交通银行", "621799", "中国邮政储蓄银行");

    private final SessionService sessions;
    private final OrderService orders;
    private final DataStore db;
    private final PaymentDao dao;
    private final AlipayGateway alipay;
    private final WechatPayGateway wechat;

    private final PaymentChannels channels;
    private final PaymentIntegrationMapper attempts;

    public boolean simulation() { return sessions.development(); }

    public String alipayMode() {
        return alipay.accounts().stream().anyMatch(a -> a.configured() && !a.products().isEmpty()) ? "gateway" : bankcardMode();
    }
    public String bankcardMode() { return simulation() ? "simulated" : null; }

    public MethodsVo methods() { return methods(null, null); }

    public MethodsVo methods(Map<String,Object> user, String id) {
        Order order = id == null ? null : orders.requireOrder(id, false);
        if (order != null) {
            orders.access(user, order, true);
            if (!"pending_payment".equals(order.getStatus()) || order.getTotalCents() <= 0)
                return new MethodsVo(List.of(), simulation(), null);
        }
        // Recover the original channel even after the browser cache is lost or the checkout expires.
        boolean startedAli = id != null && dao.latestAlipay(id, false) != null;
        var wxAttempt = id == null ? null : attempts.attempt("payment", id);
        boolean startedWx = wxAttempt != null;
        String pending = startedWx ? "wechat" : startedAli ? "alipay" : null;
        if (order != null && (order.getExpiresAt() == null || order.getExpiresAt() <= now()))
            return new MethodsVo(List.of(), simulation(), pending);
        List<PaymentMethodVo> methods = new ArrayList<>();
        boolean confirmed = flag(db.settings().get("rules_confirmed"));
        var wxRoutes = channels.wechatRoutes();
        var wxProducts = channels.wechatProducts().stream()
                .filter(mode -> !startedWx || "app".equals(mode) == WechatPaymentService.isAppPayment(wxAttempt))
                .toList();
        if (confirmed && wechat.configured() && !wxProducts.isEmpty()
                && (order == null ? !wxRoutes.isEmpty() : order.getMerchantId() != null
                    && wxRoutes.containsKey(order.getMerchantId()) && !startedAli))
            methods.add(new PaymentMethodVo("wechat", "微信支付", "real", null, wxProducts));

        List<AlipayGateway> accounts = order == null ? alipay.accounts()
                : java.util.stream.Stream.ofNullable(alipay.merchant(order.getMerchantId())).toList();
        var products = accounts.stream().filter(AlipayGateway::configured).flatMap(a -> a.products().stream()).distinct().toList();
        if (confirmed && !products.isEmpty() && !startedWx) {
            boolean sandbox = alipay.sandbox();
            methods.add(new PaymentMethodVo("alipay", sandbox ? "支付宝（沙箱环境）" : "支付宝", "gateway", sandbox, products));
        } else if (simulation() && "simulated".equals(alipayMode())) {
            methods.add(new PaymentMethodVo("alipay", "支付宝（模拟）", "simulated", true, null));
        }
        if (simulation()) methods.add(new PaymentMethodVo("bankcard", "银行卡（模拟）", "simulated", true, null));
        return new MethodsVo(methods, simulation(), pending);
    }

    public AlipayTradeVo createAlipay(Map<String, Object> user, String id, String channel) {
        if (channel == null && "simulated".equals(alipayMode())) {
            return db.transaction(() -> {
                Order order = payable(user, id);
                PaymentTrade trade = newTrade(order, "alipay_sim", "AS" + token(15), null);
                return new AlipayTradeVo("alipay", "simulated", trade.getOutTradeNo(), order.getTotalCents(),
                        "支付宝收银台（模拟）", "模拟环境，确认后订单即为已付款，不会产生真实扣款", true, null, null, null);
            });
        }
        String product = channel == null ? "precreate" : channel;
        GatewayTrade payment = db.transaction(() -> {
            Order order = payable(user, id);
            AlipayGateway account = alipay.merchant(order.getMerchantId());
            require(account != null && account.configured() && account.products().contains(product),
                    "ALIPAY_DISABLED", "此商户未开通对应的支付宝收款方式", 409);
            require(flag(db.settings().get("rules_confirmed")), "RULES_UNCONFIRMED",
                    "平台尚未确认分账与赔付规则，暂不能启用支付宝支付", 503);
            require(attempts.attempt("payment", id) == null, "PAYMENT_STARTED", "订单已发起微信支付，请先查询原支付结果", 409);
            String number = account.tradeNumber(order);
            PaymentTrade trade = dao.latestAlipay(id, false);
            require(trade == null || (number.equals(trade.getOutTradeNo()) && "created".equals(trade.getStatus())
                            && trade.getAmountCents().equals(order.getTotalCents())),
                    "PAYMENT_CHANGED", "订单收款信息已变更，请联系商家核实", 409);
            // Finish local signing before reserving the payment provider. Network calls stay outside the transaction.
            var app = "app".equals(product) ? account.app(order, number) : null;
            var form = "wap".equals(product) || "page".equals(product) ? account.web(order, number, product) : null;
            return new GatewayTrade(order, trade == null ? newTrade(order, "alipay", number, null) : trade, account, app, form);
        });
        PaymentTrade trade = payment.trade();
        boolean sandbox = payment.account().sandbox();
        if (payment.app() != null) {
            return new AlipayTradeVo("alipay", "gateway", trade.getOutTradeNo(), trade.getAmountCents(), null,
                    "付款后请返回应用核对订单状态", sandbox, null, null, null,
                    "app", payment.order().getId(), payment.app().orderInfo(), payment.app().appId());
        }
        if (payment.form() != null) {
            return new AlipayTradeVo("alipay", "gateway", trade.getOutTradeNo(), trade.getAmountCents(), null,
                    "请在支付宝收银台确认收款方和付款金额", sandbox, null, null, payment.form(),
                    product, payment.order().getId(), null, null);
        }
        String qr = payment.account().precreate(payment.order(), trade.getOutTradeNo());
        return new AlipayTradeVo("alipay", "gateway", trade.getOutTradeNo(), trade.getAmountCents(), null,
                sandbox ? "请用支付宝沙箱版扫码（沙箱环境不产生真实扣款）" : "请使用支付宝扫码付款",
                sandbox, qr, QrImage.dataUrl(qr), null);
    }

    private record GatewayTrade(Order order, PaymentTrade trade, AlipayGateway account,
                                AlipayGateway.AppOrder app, CashierForm form) {}

    private AlipayGateway originalAccount(Order order, PaymentTrade trade) {
        AlipayGateway account = alipay.merchant(order.getMerchantId());
        require(account != null && account.matches(order, trade.getOutTradeNo()), "PAYMENT_CHANGED",
                "原订单收款配置不匹配，请联系商家核实", 409);
        return account;
    }

    public OrderVo confirmAlipay(Map<String, Object> user, String id, ConfirmAlipay body) {
        String number = body.tradeNo();
        require("simulated".equals(alipayMode()), "ALIPAY_SIMULATION", "真实支付宝付款须由支付宝回调确认", 409);
        return confirmSimulated(user, id, number, "alipay_sim");
    }

    public OrderVo refreshAlipay(Map<String, Object> user, String id) {
        Order order = orders.requireOrder(id, false);
        orders.access(user, order, true);
        if (order.getPaidAt() != null) return orders.view(order);
        PaymentTrade trade = dao.latestAlipay(id, false);
        require(trade != null, "PAYMENT_TRADE", "尚未发起支付宝付款", 404);
        AlipayGateway.Notice notice = originalAccount(order, trade).query(trade.getOutTradeNo());
        // The callback or reconciler may have settled this order during the network round trip.
        // Use their lock order and never write an older query over an accepted notification.
        return db.transaction(() -> {
            PaymentTrade current = trade(id, trade.getOutTradeNo(), "alipay", true);
            Order locked = orders.requireOrder(id, true);
            if (locked.getPaidAt() != null) return orders.view(locked);
            verifyAlipayOrder(locked, current);
            if (!notice.paid()) return orders.paymentView(id, notice.state());
            return orders.view(acceptAlipay(current, notice));
        });
    }

    private void verifyAlipayOrder(Order locked, PaymentTrade current) {
        originalAccount(locked, current);
        require(current.getAmountCents().equals(locked.getTotalCents()),
                "PAYMENT_CHANGED", "原订单金额不匹配，请核对交易", 409);
    }

    /** The provider call runs outside the transaction. The callback may win while it is in flight. */
    Reconcile reconcileAlipay() {
        List<String> recovered = new ArrayList<>();
        List<ReconcileError> errors = new ArrayList<>();
        if (channels.live() && "1".equals(channels.value("MALL_ENABLE_ALIPAY"))) {
            long at = now();
            // Allow the asynchronous notification to arrive first. Keep recent cancellations in scope for late payments.
            for (PaymentTrade item : attempts.awaitingAlipay(at - 60, at - 24 * 3600, 20)) {
                String id = item.getOrderId();
                try {
                    Order order = orders.requireOrder(id, false);
                    AlipayGateway.Notice notice = originalAccount(order, item).query(item.getOutTradeNo());
                    require(notice.paid() || "WAIT_BUYER_PAY".equals(notice.state()) || "NOT_FOUND".equals(notice.state())
                            || "TRADE_CLOSED".equals(notice.state()), "ALIPAY_QUERY", "支付宝暂未返回有效的交易状态", 502);
                    boolean applied = db.transaction(() -> {
                        PaymentTrade current = trade(id, item.getOutTradeNo(), "alipay", true);
                        if (!"created".equals(current.getStatus())) return false;
                        verifyAlipayOrder(orders.requireOrder(id, true), current);
                        if (notice.paid()) {
                            acceptAlipay(current, notice);
                            return true;
                        }
                        dao.updateTrade(current.getId(), "TRADE_CLOSED".equals(notice.state()) ? "closed" : null,
                                null, db.encode(Map.of("trade_status", notice.state())), now());
                        return false;
                    });
                    if (applied) recovered.add(id);
                } catch (RuntimeException exception) {
                    // Advance the scan without touching a concurrent callback's result.
                    dao.updateTrade(item.getId(), null, null, null, now());
                    errors.add(new ReconcileError(id, WechatPaymentService.errorCode(exception)));
                }
            }
        }
        return new Reconcile(recovered, errors);
    }

    public boolean notifyAlipay(InputStream input) throws IOException {
        byte[] body = input.readNBytes(NOTIFY_LIMIT + 1);
        require(body.length <= NOTIFY_LIMIT, "WEBHOOK_SIZE", "支付宝通知过大", 413);
        Map<String, String> params = new LinkedHashMap<>();
        try {
            String form = StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
                    .decode(ByteBuffer.wrap(body)).toString();
            for (String pair : form.split("&")) {
                if (pair.isEmpty()) continue;
                String[] values = pair.split("=", 2);
                String key = URLDecoder.decode(values[0], StandardCharsets.UTF_8);
                if (key.isEmpty() || params.containsKey(key)) return false;
                params.put(key, values.length == 2 ? URLDecoder.decode(values[1], StandardCharsets.UTF_8) : "");
            }
        } catch (IllegalArgumentException | java.nio.charset.CharacterCodingException exception) {
            return false;
        }
        var account = alipay.accounts().stream().filter(a -> a.appId().equals(params.get("app_id")))
                .filter(AlipayGateway::configured).findFirst().orElse(null);
        if (account == null || !account.verifyNotification(params)) return false;
        AlipayGateway.Notice notice = new AlipayGateway.Notice(params.get("out_trade_no"), params.get("trade_no"),
                params.get("total_amount"), params.get("trade_status"));
        if (!notice.paid()) return true;
        return db.transaction(() -> {
            PaymentTrade trade = dao.trade(notice.orderNumber(), null, "alipay", true);
            if (trade == null || !validPayment(trade, notice)) return false;
            Order order = orders.requireOrder(trade.getOrderId(), true);
            AlipayGateway expected = alipay.merchant(order.getMerchantId());
            if (expected == null || !expected.appId().equals(account.appId()) || !expected.matches(order, trade.getOutTradeNo())
                    || !trade.getAmountCents().equals(order.getTotalCents())) return false;
            if ("paid".equals(trade.getStatus()) || "duplicate".equals(trade.getStatus()))
                return notice.reference().equals(trade.getProviderReference());
            if (order.getPaidAt() != null && !java.util.Objects.equals(order.getPaidReference(), notice.reference())) {
                dao.updateTrade(trade.getId(), "duplicate", notice.reference(), null, now());
                db.audit(null, "payment.duplicate", "order", trade.getOrderId(),
                        map("provider", "alipay", "trade_no", notice.reference()));
            } else {
                acceptAlipay(trade, notice);
            }
            return true;
        });
    }

    private boolean validPayment(PaymentTrade trade, AlipayGateway.Notice notice) {
        String amount = notice.amount();
        return trade.getOutTradeNo().equals(notice.orderNumber()) && notice.paid()
                && amount != null && amount.matches("[0-9]{1,12}(\\.[0-9]{1,2})?")
                && new java.math.BigDecimal(amount).movePointRight(2).longValueExact() == trade.getAmountCents()
                && notice.reference() != null && !notice.reference().isBlank();
    }

    private Order acceptAlipay(PaymentTrade trade, AlipayGateway.Notice notice) {
        require(validPayment(trade, notice), "ALIPAY_TRADE", "支付宝订单、流水或实付金额不匹配", 409);
        Order order = orders.markPaid(trade.getOrderId(), notice.reference(), "alipay", trade.getAmountCents(), false);
        dao.updateTrade(trade.getId(), "paid", notice.reference(), db.encode(Map.of("trade_status", notice.state())), now());
        return order;
    }

    public String refundAlipay(Order order, long amount, String externalNo, String reason) {
        require("alipay".equals(order.getPaymentProvider()), "REFUND_PROVIDER", "该订单不属于支付宝支付", 409);
        PaymentTrade trade = dao.latestAlipay(order.getId(), true);
        require(trade != null, "PAYMENT_TRADE", "未找到原支付宝交易", 409);
        return originalAccount(order, trade).refund(trade.getOutTradeNo(), order.getPaidReference(), amount, externalNo, reason == null || reason.isEmpty() ? "订单退款" : reason);
    }

    public CardsVo cards(String user) {
        requireCardMode();
        return db.transaction(() -> {
            dao.deletePendingCards(user, now() - 3600);
            return new CardsVo(dao.activeCards(user).stream().map(PaymentService::cardView).toList(), MAX_CARDS, true);
        });
    }

    public BindCardVo bind(String user, BindCard body) {
        requireCardMode();
        body.validate();
        String number = body.number().replaceAll("(?U)\\s+", "");
        require(number.matches("[0-9]{16,19}") && luhn(number), "CARD_NUMBER", "银行卡号无效，请核对后重新输入");
        String holder = body.holder();
        String phone = body.phone();
        return db.transaction(() -> {
            require(dao.activeCardCount(user) < MAX_CARDS, "CARD_LIMIT", "最多绑定 " + MAX_CARDS + " 张银行卡", 409);
            String bank = BANKS.getOrDefault(number.substring(0, 6), "银行卡");
            String last4 = number.substring(number.length() - 4);
            require(!dao.activeCardExists(user, bank, last4), "CARD_EXISTS", "这张卡已经绑定", 409);
            BankCard card = new BankCard();
            card.setId(uid("bc_"));
            card.setUserId(user);
            card.setBankName(bank);
            card.setCardType("储蓄卡");
            card.setCardLast4(last4);
            card.setHolderMasked(holder.substring(0, holder.offsetByCodePoints(0, 1))
                    + "*".repeat(Math.min(3, Math.max(1, holder.codePointCount(0, holder.length()) - 1))));
            card.setPhoneMasked(phone.length() < 7 ? "***" : phone.substring(0, 3) + "****" + phone.substring(phone.length() - 4));
            card.setProvider("bankcard_sim");
            card.setProviderToken("SIM_" + token(16));
            card.setStatus("pending");
            card.setCreatedAt(now());
            dao.insert(card);
            Code challenge = newChallenge(user, "card_bind", card.getId());
            db.audit(user, "bankcard.bind_requested", "bank_card", card.getId(), map("bank", bank, "last4", last4, "simulated", true));
            return new BindCardVo(cardView(card), challenge.challengeId(), CHALLENGE_TTL, challenge.value(), SMS_NOTE);
        });
    }

    public CardVo verify(String user, String cardId, VerifyCode body) {
        requireCardMode();
        body.validate();
        checkChallenge(user, "card_bind", cardId, body.verification());
        return db.transaction(() -> {
            BankCard card = dao.card(user, cardId, false);
            require(card != null && List.of("pending", "active").contains(card.getStatus()), "NOT_FOUND", "银行卡不存在", 404);
            card.setStatus("active");
            card.setVerifiedAt(now());
            dao.update(card);
            db.audit(user, "bankcard.bound", "bank_card", cardId, Map.of("simulated", true));
            return cardView(card);
        });
    }

    public RemovedVo remove(String user, String cardId) {
        return db.transaction(() -> {
            BankCard card = dao.card(user, cardId, false);
            require(card != null && !"removed".equals(card.getStatus()), "NOT_FOUND", "银行卡不存在", 404);
            card.setStatus("removed");
            card.setRemovedAt(now());
            dao.update(card);
            db.audit(user, "bankcard.removed", "bank_card", cardId, Map.of());
            return new RemovedVo(true);
        });
    }

    public BankPaymentVo createBankcard(Map<String, Object> user, String id, SelectCard body) {
        requireCardMode();
        String cardId = body.cardId();
        return db.transaction(() -> {
            Order order = payable(user, id);
            BankCard card = dao.card(userId(user), cardId, true);
            require(card != null, "CARD", "请选择已绑定的银行卡", 409);
            PaymentTrade trade = newTrade(order, "bankcard_sim", "BS" + token(15), cardId);
            Code challenge = newChallenge(userId(user), "card_pay", trade.getId());
            return new BankPaymentVo("bankcard", "simulated", trade.getOutTradeNo(), trade.getAmountCents(), cardView(card),
                    challenge.challengeId(), CHALLENGE_TTL, challenge.value(), SMS_NOTE);
        });
    }

    public OrderVo confirmBankcard(Map<String, Object> user, String id, ConfirmBankcard body) {
        requireCardMode();
        String number = body.tradeNo();
        PaymentTrade trade = trade(id, number, "bankcard_sim", false);
        checkChallenge(userId(user), "card_pay", trade.getId(), body.verification());
        return confirmSimulated(user, id, number, "bankcard_sim");
    }

    public static String userId(Map<String, Object> user) { return (String) user.get("id"); }

    private OrderVo confirmSimulated(Map<String, Object> user, String id, String number, String provider) {
        return db.transaction(() -> {
            payable(user, id);
            PaymentTrade trade = trade(id, number, provider, true);
            require("created".equals(trade.getStatus()), "PAYMENT_TRADE", "该支付单已处理", 409);
            Order order = orders.markPaid(id, number, provider, trade.getAmountCents(), true);
            Map<String, Object> result = map("simulated", true);
            if (trade.getCardId() != null) result.put("card_id", trade.getCardId());
            dao.updateTrade(trade.getId(), "paid", number, db.encode(result), now());
            db.audit(userId(user), "payment.simulated", "order", id, Map.of("provider", provider));
            return orders.view(order);
        });
    }

    private Code newChallenge(String user, String purpose, String entity) {
        require(dao.recentChallenges(user, now() - 600) < 10, "RATE_LIMIT", "验证码请求过于频繁，请10分钟后再试", 429);
        String id = uid("pc_");
        String code = String.format(Locale.ROOT, "%06d", RANDOM.nextInt(1_000_000));
        PaymentChallenge challenge = new PaymentChallenge();
        challenge.setId(id);
        challenge.setPurpose(purpose);
        challenge.setUserId(user);
        challenge.setEntityId(entity);
        challenge.setCodeHash(digest(id + ":" + code));
        challenge.setAttempts(0L);
        challenge.setExpiresAt(now() + CHALLENGE_TTL);
        challenge.setCreatedAt(now());
        dao.insert(challenge);
        return new Code(id, code);
    }

    private void checkChallenge(String user, String purpose, String entity, Code code) {
        Api.Error problem = db.transaction(() -> {
            PaymentChallenge row = dao.challenge(code.challengeId(), user, purpose, entity);
            if (row == null || row.getConsumedAt() != null) return new Api.Error("CHALLENGE", "验证码已失效，请重新获取", 409);
            if (row.getExpiresAt() <= now()) return new Api.Error("CHALLENGE_EXPIRED", "验证码已过期，请重新获取", 409);
            if (row.getAttempts() >= MAX_ATTEMPTS) return new Api.Error("CHALLENGE_LOCKED", "验证码错误次数过多，请重新获取", 409);
            String digest = digest(code.challengeId() + ":" + code.value().strip());
            if (MessageDigest.isEqual(digest.getBytes(StandardCharsets.US_ASCII), row.getCodeHash().getBytes(StandardCharsets.US_ASCII))) {
                row.setConsumedAt(now());
                dao.update(row);
                return null;
            }
            row.setAttempts(row.getAttempts() + 1);
            dao.update(row);
            return new Api.Error("CHALLENGE_CODE", "验证码错误，还可尝试 " + (MAX_ATTEMPTS - row.getAttempts()) + " 次", 409);
        });
        if (problem != null) throw problem;
    }

    private Order payable(Map<String, Object> user, String id) {
        Order order = orders.requireOrder(id, true);
        orders.access(user, order, true);
        require("pending_payment".equals(order.getStatus()) && order.getTotalCents() > 0, "ORDER_STATE", "订单当前无需付款", 409);
        require(order.getExpiresAt() != null && order.getExpiresAt() > now(), "ORDER_EXPIRED", "订单已过付款期限，请重新下单", 409);
        return order;
    }

    private PaymentTrade newTrade(Order order, String provider, String number, String cardId) {
        PaymentTrade trade = new PaymentTrade();
        trade.setId(uid("pt_"));
        trade.setOrderId(order.getId());
        trade.setProvider(provider);
        trade.setOutTradeNo(number);
        trade.setAmountCents(order.getTotalCents());
        trade.setStatus("created");
        trade.setCardId(cardId);
        trade.setResponse("{}");
        trade.setCreatedAt(now());
        trade.setUpdatedAt(now());
        dao.insert(trade);
        return trade;
    }

    private PaymentTrade trade(String id, String number, String provider, boolean lock) {
        PaymentTrade trade = dao.trade(number, id, provider, lock);
        require(trade != null, "PAYMENT_TRADE", "支付单不存在，请重新发起付款", 404);
        return trade;
    }

    private void requireCardMode() {
        require(simulation(), "BANKCARD_DISABLED", "当前未开通银行卡支付", 503);
    }

    private static CardVo cardView(BankCard card) {
        return new CardVo(card.getId(), card.getBankName(), card.getCardType(), card.getCardLast4(), card.getHolderMasked(),
                card.getPhoneMasked(), card.getStatus(), "bankcard_sim".equals(card.getProvider()), card.getCreatedAt());
    }

    private static boolean luhn(String number) {
        int sum = 0;
        boolean doubled = false;
        for (int index = number.length() - 1; index >= 0; index--) {
            int digit = number.charAt(index) - '0';
            sum += doubled ? (digit > 4 ? digit * 2 - 9 : digit * 2) : digit;
            doubled = !doubled;
        }
        return sum % 10 == 0;
    }

    private static String token(int length) {
        byte[] bytes = new byte[length];
        RANDOM.nextBytes(bytes);
        return HexFormat.of().formatHex(bytes);
    }
}
