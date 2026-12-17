package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.IntegrationJobMapper;
import cn.jianyun.mall.mapper.OutboxMapper;
import cn.jianyun.mall.mapper.PaymentIntegrationMapper;
import cn.jianyun.mall.mapper.RefundMapper;
import cn.jianyun.mall.model.IntegrationAttempt;
import cn.jianyun.mall.model.IntegrationJob;
import cn.jianyun.mall.model.Order;
import cn.jianyun.mall.model.Outbox;
import cn.jianyun.mall.model.Refund;
import cn.jianyun.mall.vo.WechatPaymentResponses.*;
import com.fasterxml.jackson.databind.JsonNode;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Objects;

import static cn.jianyun.mall.dao.DataStore.now;
import static cn.jianyun.mall.utils.Api.*;

@Service
@RequiredArgsConstructor
public class RefundOutboxService {
    private final DataStore db;
    private final OrderService orders;
    private final RefundDecisionService decisions;
    private final PaymentService payments;
    private final WechatPaymentService wechat;
    private final PaymentIntegrationMapper attempts;
    private final IntegrationJobMapper leases;
    private final RefundMapper refunds;
    private final OutboxMapper outbox;

    private record Claim(long generation, Refund refund, Order order, long amount) {}
    private record ProviderResult(String reference, String status, String provider) {}

    public Processed process(int limit) {
        List<String> completed = new ArrayList<>();
        List<Pending> pending = new ArrayList<>();
        List<Failed> errors = new ArrayList<>();
        for (Outbox job : attempts.refundJobs(now(), Math.max(1, Math.min(100, limit)))) {
            Claim claim = db.transaction(() -> claim(job, completed));
            if (claim == null) continue;
            try {
                db.transaction(() -> {
                    decisions.guard(claim.order().getId());
                    return null;
                });
                IntegrationAttempt attempt = wechat.ensure("refund", claim.refund().getId());
                ProviderResult result = submit(claim, attempt.getExternalNo());
                db.transaction(() -> {
                    if (!current(job.getId(), claim)) return null;
                    Map<String, Object> report = map("status", result.status());
                    if ("alipay".equals(result.provider())) report.put("provider", "alipay");
                    attempts.updateAttempt("refund", claim.refund().getId(), db.encode(report), result.reference(), now());
                    Refund fresh = refunds.selectById(claim.refund().getId());
                    if ("refunded".equals(fresh.getStatus()) || "SUCCESS".equals(result.status())) {
                        Order order = orders.requireOrder(fresh.getOrderId(), true);
                        if (!"refunded".equals(fresh.getStatus())) decisions.markRefunded(fresh, order, result.reference());
                        setOutbox(job.getId(), "completed");
                        completed.add(job.getId());
                    } else {
                        fresh.setStatus("processing");
                        refunds.updateById(fresh);
                        pending.add(new Pending(job.getId(), "等待支付服务商退款成功回调"));
                    }
                    release(job.getId(), "");
                    return null;
                });
            } catch (RuntimeException exception) {
                String code = WechatPaymentService.errorCode(exception);
                boolean retained = db.transaction(() -> {
                    Outbox current = outbox.selectById(job.getId());
                    if (!current(job.getId(), claim) || current == null || !"processing".equals(current.getStatus())) return false;
                    setOutbox(job.getId(), "pending");
                    release(job.getId(), code);
                    return true;
                });
                if (retained) errors.add(new Failed(job.getId(), code, "外部服务未完成处理，已保留待重试状态"));
            }
        }
        return new Processed(completed, pending, errors);
    }

    private Claim claim(Outbox job, List<String> completed) {
        Outbox current = outbox.selectById(job.getId());
        IntegrationJob lease = leases.selectById(job.getId());
        if (current == null || !List.of("pending", "processing").contains(current.getStatus())
                || lease != null && lease.getLeaseUntil() > now()) return null;
        Refund refund = refunds.selectById(job.getEntityId());
        require(refund != null, "NOT_FOUND", "退款不存在", 404);
        Order order = orders.requireOrder(refund.getOrderId(), true);
        if ("refunded".equals(refund.getStatus())) {
            setOutbox(job.getId(), "completed");
            completed.add(job.getId());
            return null;
        }
        long generation = lease == null ? 1 : lease.getAttempts() + 1;
        IntegrationJob updated = new IntegrationJob();
        updated.setOutboxId(job.getId());
        updated.setLeaseUntil(now() + 60);
        updated.setAttempts(generation);
        updated.setLastError("");
        updated.setUpdatedAt(now());
        if (lease == null) leases.insert(updated);
        else leases.updateById(updated);
        setOutbox(job.getId(), "processing");
        return new Claim(generation, refund, order, decisions.amount(refund, order));
    }

    private ProviderResult submit(Claim claim, String number) {
        Order order = claim.order();
        if ("alipay".equals(order.getPaymentProvider())) {
            return new ProviderResult(payments.refundAlipay(order, claim.amount(), number, claim.refund().getReason()), "SUCCESS", "alipay");
        }
        JsonNode reply = wechat.submitRefund(claim.refund(), order, claim.amount(), number);
        return new ProviderResult(wechat.refundReference(reply, order, claim.amount(), number, 502),
                reply.path("status").textValue(), "wechat");
    }

    private boolean current(String id, Claim claim) {
        IntegrationJob row = leases.selectById(id);
        return row != null && Objects.equals(row.getAttempts(), claim.generation());
    }

    private void setOutbox(String id, String status) {
        Outbox row = new Outbox();
        row.setId(id);
        row.setStatus(status);
        outbox.updateById(row);
    }

    private void release(String id, String error) {
        IntegrationJob lease = new IntegrationJob();
        lease.setOutboxId(id);
        lease.setLeaseUntil(0L);
        lease.setLastError(error);
        lease.setUpdatedAt(now());
        leases.updateById(lease);
    }
}
