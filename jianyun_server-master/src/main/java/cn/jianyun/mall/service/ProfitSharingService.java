package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.*;
import cn.jianyun.mall.model.*;
import cn.jianyun.mall.request.ProfitSharingReceiverRequest;
import cn.jianyun.mall.utils.Api;
import cn.jianyun.mall.vo.ProfitSharingResponses.*;
import cn.jianyun.mall.vo.WechatPaymentResponses.ReconcileError;
import com.baomidou.mybatisplus.core.toolkit.Wrappers;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import javax.crypto.Cipher;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.*;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.*;

@Service
@RequiredArgsConstructor
public class ProfitSharingService {
    private final DataStore db;
    private final SessionService sessions;
    private final WechatPayGateway wechat;
    private final OrderService orders;
    private final OrderWorkflowMapper workflow;
    private final ProfitSharingOrderMapper sharing;
    private final ProfitSharingMapper mapper;
    private final PaymentIntegrationMapper bindings;
    private final UserMapper users;
    private final MerchantMapper merchants;
    private final StoreMapper stores;
    private final OutboxMapper outbox;
    private final ObjectMapper json;

    private record Policy(String mode, String merchant, String app, int maxBps, String approval) {
        boolean mock() { return "mock".equals(mode); }
    }

    private Policy policy() {
        String mode = OrderService.profitsharingMode();
        require(!"disabled".equals(mode), "PROFITSHARING_DISABLED", "自动分账默认禁用；须先确认获准产品路线", 503);
        if ("mock".equals(mode)) {
            require(sessions.development(), "MOCK_DISABLED", "生产环境禁止模拟分账", 403);
            return new Policy(mode, "SANDBOX_MERCHANT", "", 10000, "DEVELOPMENT_SIMULATION_ONLY");
        }
        String route = System.getenv("MALL_PROFITSHARING_APPROVED_ROUTE");
        String approval = System.getenv().getOrDefault("MALL_PROFITSHARING_APPROVAL_REFERENCE", "");
        require("ordinary".equals(route) && SessionService.length(approval) >= 5, "PROFITSHARING_ROUTE_UNAPPROVED",
                "普通商户分账路线及批准依据未配置；不得用于未经许可的平台代收", 503);
        String raw = System.getenv().getOrDefault("MALL_PROFITSHARING_MAX_BPS", "3000").replaceFirst("^0+(?!$)", "");
        require(raw.matches("[0-9]{1,5}"), "PROFITSHARING_LIMIT", "获准比例上限配置无效", 503);
        int max = Integer.parseInt(raw);
        require(max > 0 && max <= 10000, "PROFITSHARING_LIMIT", "获准比例上限配置无效", 503);
        require(flag(db.settings().get("rules_confirmed")), "RULES_UNCONFIRMED", "真实分账规则尚未确认", 503);
        wechat.requireConfigured();
        return new Policy(mode, wechat.merchantId(), wechat.appId(), max, approval);
    }

    public Registered register(String actor, ProfitSharingReceiverRequest body) {
        Policy policy = policy();
        body.validate();
        String type = body.ownerType();
        String id = body.ownerId();
        String receiverType = body.receiverType();
        String name = body.name();
        String consent = body.consent();
        String relation = body.relation();
        String subject = subject(type, id);
        String account = body.account();
        if (!policy.mock() && "PERSONAL_OPENID".equals(receiverType)) {
            String openid = subject == null ? null : bindings.openid(subject, policy.app());
            require(openid != null && (account.isEmpty() || account.equals(openid)), "RECEIVER_BINDING",
                    "个人账号须匹配收益主体已绑定的微信身份", 409);
            account = openid;
        }
        require(!account.isEmpty(), "ACCOUNT", "接收账号不能为空");
        immutable(type, id, account, receiverType);
        if (!policy.mock() && !account.equals(policy.merchant())) {
            JsonNode result = wechat.request("POST", "/v3/profitsharing/receivers/add", map("appid", policy.app(), "type", receiverType,
                    "account", account, "name", encrypt(name), "relation_type", relation));
            require(receiverType.equals(field(result, "type")) && account.equals(field(result, "account")),
                    "RECEIVER_RESPONSE", "微信登记结果与申请不符", 502);
        }
        String finalAccount = account;
        return db.transaction(() -> {
            immutable(type, id, finalAccount, receiverType);
            ProfitSharingReceiver receiver = new ProfitSharingReceiver();
            receiver.setOwnerType(type);
            receiver.setOwnerId(id);
            receiver.setReceiverType(receiverType);
            receiver.setAccount(finalAccount);
            receiver.setName(name);
            receiver.setRelationType(relation);
            receiver.setConsentReference(consent);
            receiver.setStatus("registered");
            receiver.setUpdatedAt(now());
            mapper.register(receiver);
            db.audit(actor, "profitsharing.receiver_registered", type, id, map("simulated", policy.mock(), "consent_reference", consent));
            return new Registered(type, id, "registered", policy.mock());
        });
    }

    private void immutable(String type, String id, String account, String receiverType) {
        ProfitSharingReceiver old = mapper.receiver(type, id);
        if (old != null && mapper.hasLines(type, id)) {
            require(account.equals(old.getAccount()) && receiverType.equals(old.getReceiverType()), "RECEIVER_IMMUTABLE",
                    "已有分账记录的收款身份不可改写", 409);
        }
    }

    private String subject(String kind, String id) {
        if ("platform".equals(kind)) {
            require("platform".equals(id), "OWNER", "平台主体标识无效");
            return null;
        }
        boolean exists = switch (kind) {
            case "merchant" -> merchants.selectById(id) != null;
            case "store" -> stores.selectById(id) != null;
            case "referral" -> users.selectById(id) != null;
            default -> false;
        };
        require(exists, "OWNER", "收益主体不存在");
        if ("referral".equals(kind)) return id;
        List<User> subjects = users.selectList(Wrappers.<User>lambdaQuery().select(User::getId).eq(User::getRole, kind)
                .eq(User::getActive, 1).eq("merchant".equals(kind), User::getMerchantId, id).eq("store".equals(kind), User::getStoreId, id).last("LIMIT 1"));
        return subjects.isEmpty() ? null : subjects.get(0).getId();
    }

    private String encrypt(String value) {
        String key = System.getenv().getOrDefault("WECHATPAY_PLATFORM_KEY_ID", "");
        require(!key.isEmpty(), "PROFITSHARING_PUBLIC_KEY", "分账须配置微信支付公钥及ID", 503);
        try {
            Cipher cipher = Cipher.getInstance("RSA/ECB/OAEPWithSHA-1AndMGF1Padding");
            cipher.init(Cipher.ENCRYPT_MODE, wechat.platformKey(key));
            return Base64.getEncoder().encodeToString(cipher.doFinal(value.getBytes(StandardCharsets.UTF_8)));
        } catch (GeneralSecurityException exception) {
            throw new Api.Error("PROFITSHARING_PUBLIC_KEY", "分账接收方姓名加密失败", 503);
        }
    }

    boolean prepare(Order order) {
        String id = order.getId();
        ProfitSharingOrder old = sharing.selectById(id);
        if (old != null) {
            if ("disabled".equals(old.getMode())) return false;
            checkPolicy(old, policy());
            return true;
        }
        Policy policy = "disabled".equals(OrderService.profitsharingMode()) ? new Policy("disabled", "", "", 0, "") : policy();
        List<Snapshot> snapshot = new ArrayList<>();
        if (!"disabled".equals(policy.mode())) {
            for (List<Object> entry : orders.allocations(order, order.getTotalCents(), orders.rulesFor(id))) {
                long amount = Api.number(entry.get(2));
                if (amount == 0) continue;
                String type = (String) entry.get(0);
                String owner = (String) entry.get(1);
                require(policy.mock() || !type.startsWith("unallocated_"), "RECEIVER_PENDING", "存在未绑定收益主体，不能自动外部分账", 409);
                ProfitSharingReceiver receiver = mapper.receiver(type, owner);
                if (receiver != null && !"registered".equals(receiver.getStatus())) receiver = null;
                require(policy.mock() || receiver != null, "RECEIVER_PENDING", "收益主体尚未登记真实接收方", 409);
                String receiverType = receiver == null ? "MERCHANT_ID" : receiver.getReceiverType();
                String account = receiver == null ? defaultAccount(policy, type, owner) : receiver.getAccount();
                String name = receiver == null ? "仅模拟接收方" : receiver.getName();
                if (!policy.mock() && "PERSONAL_OPENID".equals(receiverType)) {
                    String subject = subject(type, owner);
                    require(subject != null && account.equals(bindings.openid(subject, policy.app())), "RECEIVER_BINDING",
                            "个人接收方与当前AppID绑定不符，须重新核验", 409);
                }
                boolean retained = "MERCHANT_ID".equals(receiverType) && policy.merchant().equals(account);
                snapshot.add(new Snapshot(type, owner, amount, receiverType, account, name, retained, policy.app()));
            }
            long outward = snapshot.stream().filter(row -> !row.retained()).mapToLong(Snapshot::amountCents).sum();
            require(outward * 10000 <= order.getTotalCents() * policy.maxBps(), "PROFITSHARING_RATIO",
                    "外部分账超过获准比例，不能默认放行平台代收95%的路线", 409);
        }
        workflow.insertProfitSharingOrder(id, policy.mode(), policy.merchant(), policy.maxBps(), policy.approval(),
                db.encode(snapshot), number("S", id), snapshot.isEmpty() ? "disabled" : "prepared", now());
        return !snapshot.isEmpty();
    }

    private static String defaultAccount(Policy policy, String type, String owner) {
        return "merchant".equals(type) || type.startsWith("unallocated_") ? policy.merchant() : "SANDBOX_" + type + "_" + owner;
    }

    public Sharing view(Map<String, Object> user, String id) {
        orders.access(user, orders.requireOrder(id, false), false);
        return view(id);
    }

    private Sharing view(String id) {
        ProfitSharingOrder row = sharing.selectById(id);
        require(row != null, "NOT_FOUND", "该订单没有自动分账记录", 404);
        boolean mock = "mock".equals(row.getMode());
        return new Sharing(id, row.getStatus(), row.getMode(), mock, row.getLastError(),
                mock ? "开发环境模拟分账，不代表微信或银行到账" : "仅以微信逐接收方成功结果记账",
                mapper.lines(id).stream().map(line -> new Line(line.getOwnerType(), line.getOwnerId(), line.getAmountCents(),
                        line.getStatus(), line.getReturnStatus())).toList());
    }

    private record Work(ProfitSharingOrder row, Order order, long lease) {}
    private record ReceiverKey(String type, String account) {}
    private record Receiver(ReceiverKey key, String name, long amount) {}

    public Sharing process(String id) {
        Policy policy = policy();
        Work work = db.transaction(() -> {
            ProfitSharingOrder row = sharing.selectById(id);
            require(row != null && row.getMode().equals(policy.mode()) && row.getMchid().equals(policy.merchant()),
                    "PROFITSHARING_MODE_CHANGED", "分账单与当前通道不一致", 409);
            checkApp(row, policy);
            String state = row.getStatus();
            if (Set.of("paid", "review_required", "cancelled").contains(state)) return null;
            require(Set.of("queued", "submitting", "processing").contains(state), "PROFITSHARING_STATE", "须先确认收货并完成账本结算", 409);
            require(row.getLeaseUntil() <= now(), "PROFITSHARING_BUSY", "该单正在处理", 409);
            Order order = orders.requireOrder(id, false);
            require("completed".equals(order.getStatus()) || "refund_pending".equals(order.getStatus()) && !"queued".equals(state),
                    "PROFITSHARING_REFUND_PENDING", "订单已进入售后，须先核对分账结果", 409);
            long lease = now() + 60;
            ProfitSharingOrder update = change(id);
            update.setLeaseUntil(lease);
            update.setStatus("processing".equals(state) ? "processing" : "submitting");
            sharing.updateById(update);
            return new Work(row, order, lease);
        });
        if (work == null) return view(id);
        try {
            Map<ReceiverKey, Receiver> receivers = receivers(work.row());
            JsonNode result = processProvider(work, policy, receivers.values());
            return db.transaction(() -> {
                if (owns(id, work.lease())) apply(work, result, receivers);
                return view(id);
            });
        } catch (RuntimeException exception) {
            String code = WechatPaymentService.errorCode(exception);
            db.transaction(() -> {
                if (owns(id, work.lease())) {
                    release(id, code);
                    db.audit(null, "profitsharing.retry_required", "order", id, Map.of("code", code));
                }
                return null;
            });
            throw exception;
        }
    }

    private JsonNode processProvider(Work work, Policy policy, Collection<Receiver> receivers) {
        ProfitSharingOrder row = work.row();
        Order order = work.order();
        if (policy.mock()) {
            return json.valueToTree(map("transaction_id", order.getPaidReference(), "out_order_no", row.getOutOrderNo(),
                    "order_id", number("MOCK", order.getId()), "state", "FINISHED", "receivers", receivers.stream().map(r ->
                            map("type", r.key().type(), "account", r.key().account(), "amount", r.amount(), "result", "SUCCESS")).toList()));
        }
        if (!"queued".equals(row.getStatus()) || "refund_pending".equals(order.getStatus())) {
            return wechat.request("GET", "/v3/profitsharing/orders/" + WechatPayGateway.encode(row.getOutOrderNo())
                    + "?transaction_id=" + WechatPayGateway.encode(order.getPaidReference()), null);
        }
        return wechat.request("POST", "/v3/profitsharing/orders", map("appid", policy.app(), "transaction_id", order.getPaidReference(),
                "out_order_no", row.getOutOrderNo(), "receivers", receivers.stream().map(r -> map("type", r.key().type(),
                        "account", r.key().account(), "name", encrypt(r.name()), "amount", r.amount(), "description", "订单约定收益")).toList(),
                "unfreeze_unsplit", true));
    }

    private Map<ReceiverKey, Receiver> receivers(ProfitSharingOrder row) {
        Map<ReceiverKey, Receiver> receivers = new LinkedHashMap<>();
        for (Snapshot line : snapshot(row)) {
            if (line.retained()) continue;
            ReceiverKey key = new ReceiverKey(line.receiverType(), line.account());
            receivers.merge(key, new Receiver(key, line.name(), line.amountCents()),
                    (before, after) -> new Receiver(key, before.name(), before.amount() + after.amount()));
        }
        return receivers;
    }

    private void apply(Work work, JsonNode result, Map<ReceiverKey, Receiver> expected) {
        Order order = work.order();
        ProfitSharingOrder row = work.row();
        String id = order.getId();
        String provider = field(result, "order_id");
        require(Objects.equals(order.getPaidReference(), field(result, "transaction_id")) && row.getOutOrderNo().equals(field(result, "out_order_no"))
                        && validRef(provider) && (blank(row.getProviderOrderId()) || provider.equals(row.getProviderOrderId())),
                "PROFITSHARING_RESPONSE", "响应与原支付/分账单不一致", 502);
        String state = field(result, "state");
        require("PROCESSING".equals(state) || "FINISHED".equals(state), "PROFITSHARING_RESPONSE", "分账状态无效", 502);
        JsonNode entries = result.get("receivers");
        require(entries == null || entries.isArray(), "PROFITSHARING_RESPONSE", "接收方结果不完整", 502);
        Set<ReceiverKey> retained = new HashSet<>();
        snapshot(row).stream().filter(Snapshot::retained).forEach(line -> retained.add(new ReceiverKey(line.receiverType(), line.account())));
        Map<ReceiverKey, String> states = new HashMap<>();
        boolean unfreeze = false;
        if (entries != null) {
            for (JsonNode entry : entries) {
                ReceiverKey key = new ReceiverKey(field(entry, "type"), field(entry, "account"));
                JsonNode amount = entry.path("amount");
                if (!expected.containsKey(key)) {
                    require(!unfreeze && retained.contains(key) && "MERCHANT_ID".equals(key.type()) && integerAmount(amount) && amount.longValue() >= 0,
                            "PROFITSHARING_RESPONSE", "接收方结果不完整", 502);
                    unfreeze = true;
                    continue;
                }
                String status = field(entry, "result");
                require(!states.containsKey(key) && integerAmount(amount) && amount.longValue() == expected.get(key).amount()
                                && status != null && Set.of("PENDING", "SUCCESS", "CLOSED").contains(status),
                        "PROFITSHARING_RESPONSE", "接收方、金额或结果不符", 502);
                states.put(key, status);
            }
        }
        require(states.size() == expected.size(), "PROFITSHARING_RESPONSE", "接收方结果不完整", 502);
        boolean pending = false;
        boolean closed = false;
        boolean mock = "mock".equals(row.getMode());
        for (ProfitSharingLine line : mapper.lines(id)) {
            if ("retained".equals(line.getStatus())) continue;
            String resultState = states.get(new ReceiverKey(line.getReceiverType(), line.getAccount()));
            require(resultState != null, "PROFITSHARING_RESPONSE", "接收方结果不完整", 502);
            if (Set.of("paid", "returned").contains(line.getStatus())) {
                require("SUCCESS".equals(resultState), "PROFITSHARING_CONFLICT", "成功结果不可降级", 502);
                continue;
            }
            pending |= "PENDING".equals(resultState);
            closed |= "CLOSED".equals(resultState);
            if ("SUCCESS".equals(resultState)) {
                transfer(line, id, "profitsharing:" + id, -line.getAmountCents(), "profitsharing", mock ? "模拟分账" : "微信接收方分账成功");
            }
            String next = "SUCCESS".equals(resultState) ? "paid" : resultState.toLowerCase(Locale.ROOT);
            mapper.updateLine(id, line.getOwnerType(), line.getOwnerId(), next, null, null);
        }
        require(!"FINISHED".equals(state) || !pending, "PROFITSHARING_RESPONSE", "终态仍有未完成接收方", 502);
        String status = "PROCESSING".equals(state) ? "processing" : closed ? "review_required" : "paid";
        ProfitSharingOrder update = change(id);
        update.setStatus(status);
        update.setProviderOrderId(provider);
        update.setResponse(db.encode(result));
        update.setLastError("");
        update.setLeaseUntil(0L);
        update.setUpdatedAt(now());
        sharing.updateById(update);
        outbox.update(null, Wrappers.<Outbox>lambdaUpdate().eq(Outbox::getOperation, "profitsharing").eq(Outbox::getEntityId, id)
                .set(Outbox::getStatus, "processing".equals(status) ? "pending" : "completed"));
        db.audit(null, "profitsharing.result", "order", id, map("status", status, "simulated", mock));
    }

    public Batch processPending() {
        String mode = OrderService.profitsharingMode();
        List<String> completed = new ArrayList<>();
        List<ReconcileError> errors = new ArrayList<>();
        if (!"disabled".equals(mode)) {
            for (String id : mapper.queued(now())) {
                try {
                    if ("paid".equals(process(id).status())) completed.add(id);
                } catch (RuntimeException exception) {
                    errors.add(new ReconcileError(id, WechatPaymentService.errorCode(exception)));
                }
            }
        }
        return new Batch(completed, errors, mode);
    }

    private record ReturnWork(ProfitSharingOrder sharing, ProfitSharingLine line, long lease) {}

    public Sharing returnShare(String actor, String id, String type, String owner) {
        Policy policy = policy();
        ReturnWork work = db.transaction(() -> {
            ProfitSharingOrder row = sharing.selectById(id);
            ProfitSharingLine line = mapper.lines(id).stream().filter(item -> type.equals(item.getOwnerType()) && owner.equals(item.getOwnerId()))
                    .findFirst().orElse(null);
            require(row != null && line != null && row.getMode().equals(policy.mode()) && row.getMchid().equals(policy.merchant()),
                    "NOT_FOUND", "该主体没有对应分账记录", 404);
            require("MERCHANT_ID".equals(line.getReceiverType()), "PERSONAL_RETURN_UNSUPPORTED",
                    "微信不支持个人分账回退；不得虚报已追回，请核对退款备付与追偿", 409);
            require(Set.of("paid", "returned").contains(line.getStatus()), "PROFITSHARING_STATE", "仅能回退已分账成功资金", 409);
            if ("returned".equals(line.getStatus())) return null;
            require(policy.mock() || "FINISHED".equals(db.object(row.getResponse()).get("state")), "PROFITSHARING_RECONCILIATION",
                    "原分账单尚未完成，须先查询核对再回退", 409);
            require(row.getLeaseUntil() <= now(), "PROFITSHARING_BUSY", "该单正在处理", 409);
            long lease = now() + 60;
            ProfitSharingOrder update = change(id);
            update.setLeaseUntil(lease);
            sharing.updateById(update);
            return new ReturnWork(row, line, lease);
        });
        if (work == null) return view(id);
        String reference = number("B", id + ":" + type + ":" + owner);
        ProfitSharingOrder row = work.sharing();
        ProfitSharingLine line = work.line();
        try {
            JsonNode result = returnProvider(policy, row, line, reference);
            String status = field(result, "result");
            String returned = field(result, "return_id");
            JsonNode amount = result.path("amount");
            require(row.getOutOrderNo().equals(field(result, "out_order_no")) && reference.equals(field(result, "out_return_no"))
                            && line.getAccount().equals(field(result, "return_mchid")) && integerAmount(amount) && amount.longValue() == line.getAmountCents()
                            && validRef(returned) && (blank(line.getReturnReference()) || returned.equals(line.getReturnReference()))
                            && status != null && Set.of("SUCCESS", "PROCESSING", "FAILED").contains(status),
                    "PROFITSHARING_RETURN_RESPONSE", "回退响应与原分配不一致", 502);
            return db.transaction(() -> {
                if (!owns(id, work.lease())) return view(id);
                boolean success = "SUCCESS".equals(status);
                if (success) transfer(line, id, "profitsharing_return:" + reference, line.getAmountCents(), "profitsharing_return",
                        policy.mock() ? "模拟回退" : "微信商户原分账回退成功");
                mapper.updateLine(id, type, owner, success ? "returned" : "paid", status.toLowerCase(Locale.ROOT), returned);
                release(id, null);
                db.audit(actor, "profitsharing.return_result", "order", id, map("result", status, "simulated", policy.mock()));
                return view(id);
            });
        } catch (RuntimeException exception) {
            db.transaction(() -> {
                if (owns(id, work.lease())) release(id, null);
                return null;
            });
            throw exception;
        }
    }

    private JsonNode returnProvider(Policy policy, ProfitSharingOrder row, ProfitSharingLine line, String reference) {
        if (policy.mock()) {
            return json.valueToTree(map("out_order_no", row.getOutOrderNo(), "out_return_no", reference, "return_mchid", line.getAccount(),
                    "amount", line.getAmountCents(), "return_id", number("MOCKR", reference), "result", "SUCCESS"));
        }
        if ("processing".equals(line.getReturnStatus())) {
            return wechat.request("GET", "/v3/profitsharing/return-orders/" + reference + "?out_order_no=" + WechatPayGateway.encode(row.getOutOrderNo()), null);
        }
        return wechat.request("POST", "/v3/profitsharing/return-orders", map("out_order_no", row.getOutOrderNo(), "out_return_no", reference,
                "return_mchid", line.getAccount(), "amount", line.getAmountCents(), "description", "原订单退款，申请原分账回退"));
    }

    private void checkPolicy(ProfitSharingOrder row, Policy policy) {
        require(row.getMode().equals(policy.mode()) && row.getMchid().equals(policy.merchant()),
                "PROFITSHARING_MODE_CHANGED", "该订单分账通道、商户与AppID不可切换", 409);
        checkApp(row, policy);
    }

    private void checkApp(ProfitSharingOrder row, Policy policy) {
        require(policy.mock() || snapshot(row).stream().allMatch(line -> policy.app().equals(line.appId())),
                "PROFITSHARING_MODE_CHANGED", "分账单AppID与当前配置不一致", 409);
    }

    private List<Snapshot> snapshot(ProfitSharingOrder row) {
        try {
            return json.readValue(row.getSnapshot(), new TypeReference<List<Snapshot>>() {});
        } catch (com.fasterxml.jackson.core.JsonProcessingException exception) {
            throw new Api.Error("PROFITSHARING_STATE", "订单分账快照无法读取", 409);
        }
    }

    private void transfer(ProfitSharingLine line, String id, String key, long delta, String kind, String note) {
        orders.entries(key, id, List.of(List.of(line.getOwnerType(), line.getOwnerId(), delta),
                List.of("external_distribution", line.getOwnerType() + ":" + line.getOwnerId(), -delta)), kind, note);
    }

    private static ProfitSharingOrder change(String id) {
        ProfitSharingOrder row = new ProfitSharingOrder();
        row.setOrderId(id);
        return row;
    }

    private boolean owns(String id, long lease) {
        ProfitSharingOrder row = sharing.selectById(id);
        return row != null && row.getLeaseUntil() == lease;
    }

    private void release(String id, String error) {
        ProfitSharingOrder row = change(id);
        row.setLeaseUntil(0L);
        row.setLastError(error);
        row.setUpdatedAt(now());
        sharing.updateById(row);
    }

    private static String field(JsonNode node, String name) { return node.path(name).textValue(); }
    private static boolean blank(String value) { return value == null || value.isEmpty(); }
    private static boolean validRef(String value) { return !blank(value) && SessionService.length(value) <= 64; }
    private static boolean integerAmount(JsonNode value) { return value.isIntegralNumber() && value.canConvertToLong(); }
    private static String number(String prefix, String value) { return prefix + digest(value).substring(0, 31); }
}
