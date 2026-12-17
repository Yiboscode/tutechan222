package cn.jianyun.mall.service;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.*;
import cn.jianyun.mall.model.Compensation;
import cn.jianyun.mall.model.ManualPayment;
import cn.jianyun.mall.model.Media;
import cn.jianyun.mall.model.Outbox;
import cn.jianyun.mall.model.Refund;
import cn.jianyun.mall.model.Withdrawal;
import cn.jianyun.mall.request.FinanceWriteRequests.*;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.AdminRows.WithdrawalVo;
import cn.jianyun.mall.vo.FinanceWriteResponses.*;
import cn.jianyun.mall.vo.WorkbenchVo.Earnings;
import com.baomidou.mybatisplus.core.toolkit.Wrappers;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Objects;

import static cn.jianyun.mall.dao.DataStore.*;
import static cn.jianyun.mall.utils.Api.*;

@Service
@RequiredArgsConstructor
public class FinanceWriteService {
    private final DataStore db;
    private final WithdrawalMapper withdrawals;
    private final CompensationMapper compensations;
    private final RefundMapper refunds;
    private final OutboxMapper outbox;
    private final ManualPaymentMapper manual;
    private final MediaMapper media;
    private final FinanceWriteMapper finance;
    private final WorkbenchMapper summaries;
    private final WorkbenchService workbench;
    private final OrderService orders;
    private final SessionService sessions;
    private final ResponseMapper response;

    public WithdrawalVo submit(Map<String, Object> user, Withdraw body) {
        long amount = body.amount();
        String key = body.key();
        require(subject((String) user.get("role")) || user.get("tier") != null, "FORBIDDEN", "当前账号无收益提现权限", 403);
        String userId = (String) user.get("id");
        String digest = orders.payloadHash(map("amount_cents", amount, "idempotency_key", key));
        return db.transaction(() -> {
            Map<String, Object> cached = orders.replay("withdraw", userId, key, digest);
            if (cached != null) return response.toView(cached, WithdrawalVo.class);
            Earnings earnings = workbench.earnings(user);
            require(amount <= earnings.availableCents(), "INSUFFICIENT_FUNDS", "可提现余额不足", 409);
            Withdrawal row = new Withdrawal();
            row.setId(uid("wd_"));
            row.setUserId(userId);
            row.setOwnerType(earnings.ownerType());
            row.setOwnerId(earnings.ownerId());
            row.setAmountCents(amount);
            row.setCreatedAt(now());
            withdrawals.insert(row);
            Map<String, Object> payload = response.toDatabaseFields(withdrawals.selectById(row.getId()));
            orders.saveReplay("withdraw", userId, key, digest, payload);
            db.audit(userId, "withdrawal.request", "withdrawal", row.getId(), map("amount_cents", amount));
            return response.toView(payload, WithdrawalVo.class);
        });
    }

    public WithdrawalVo decide(String admin, String id, Decision body) {
        String note = body.note();
        return db.transaction(() -> {
            Withdrawal row = withdrawal(id);
            boolean approve = body.approve();
            String target = approve ? "approved" : "rejected";
            if (target.equals(row.getStatus())) return view(row);
            require("requested".equals(row.getStatus()), "WITHDRAWAL_STATE", "提现已处理", 409);
            require(!approve || funded(row), "INSUFFICIENT_FUNDS", "退款冲正后余额不足，请拒绝该申请并核对账目", 409);
            row.setStatus(target);
            row.setNote(note);
            row.setDecidedAt(now());
            withdrawals.updateById(row);
            if (approve) {
                require(rulesConfirmed(), "RULES_UNCONFIRMED", "分账/出款规则尚未确认", 409);
                queue("withdrawal", id, map("withdrawal_id", id, "amount_cents", row.getAmountCents()));
            }
            db.audit(admin, approve ? "withdrawal.approve" : "withdrawal.reject", "withdrawal", id, map("note", note));
            return view(row);
        });
    }

    public WithdrawalPaymentVo withdrawalPayment(String admin, String id, Manual body) {
        return db.transaction(() -> {
            Withdrawal row = withdrawal(id);
            require(List.of("approved", "processing", "paid").contains(row.getStatus()), "WITHDRAWAL_STATE", "须先完成提现审核", 409);
            require(rulesConfirmed(), "RULES_UNCONFIRMED", "经营规则尚未确认", 409);
            boolean paid = "paid".equals(row.getStatus());
            require(paid || funded(row), "INSUFFICIENT_FUNDS", "冲正或自动分账冻结后余额不足，不能确认出款", 409);
            ManualPaymentVo proof = manual(admin, "withdrawal", id, row.getAmountCents(), body);
            String reference = "manual:" + proof.reference();
            if (paid) {
                require(reference.equals(row.getPaidReference()), "PAYMENT_CONFLICT", "出款流水不一致", 409);
            } else {
                long amount = row.getAmountCents();
                List<List<Object>> lines = new ArrayList<>();
                long primary = subject(row.getOwnerType()) ? Math.min(amount, Math.max(0, finance.balance(row.getOwnerType(), row.getOwnerId()))) : amount;
                if (primary > 0) lines.add(List.of(row.getOwnerType(), row.getOwnerId(), -primary));
                if (primary < amount) lines.add(List.of("referral", row.getUserId(), primary - amount));
                lines.add(List.of("external", "withdrawal", amount));
                orders.entries("withdrawal:" + id, null, lines, "withdrawal", "");
                row.setStatus("paid");
                row.setPaidReference(reference);
                withdrawals.updateById(row);
                complete("withdrawal", id);
            }
            return new WithdrawalPaymentVo(view(row), "confirmed_manual", proof);
        });
    }

    public CompensationPaymentVo compensationPayment(String admin, String id, Manual body) {
        return db.transaction(() -> {
            Compensation row = compensations.selectById(id);
            require(row != null, "NOT_FOUND", "赔偿记录不存在", 404);
            Refund refund = refunds.selectById(row.getRefundId());
            require(refund != null && "refunded".equals(refund.getStatus()), "REFUND_STATE", "须先完成原实付退款，再登记额外赔偿", 409);
            require(rulesConfirmed(), "RULES_UNCONFIRMED", "赔付规则尚未确认", 409);
            long amount = row.getAmountCents();
            ManualPaymentVo proof = manual(admin, "compensation", id, amount, body);
            if (!"paid_manual".equals(row.getStatus())) {
                orders.entries("compensation:" + id, refund.getOrderId(), List.of(List.of("treasury", "compensation", -amount),
                        List.of("external", "customer_compensation", amount)), "compensation", "管理员核对真实线下赔款凭证");
                row.setStatus("paid_manual");
                compensations.updateById(row);
                complete("compensation", row.getRefundId());
            }
            return new CompensationPaymentVo(id, row.getRefundId(), amount, row.getStatus(), row.getCreatedAt(), "confirmed_manual", proof);
        });
    }

    private ManualPaymentVo manual(String admin, String kind, String entity, long amount, Manual body) {
        require(body.confirmed(), "MANUAL_CONFIRM", "须明确确认已人工核对真实打款凭证");
        String reference = body.reference();
        String proof = body.proof();
        String note = body.note();
        require(media.exists(Wrappers.<Media>lambdaQuery().eq(Media::getId, proof).eq(Media::getUserId, admin).eq(Media::getKind, "license")),
                "PAYMENT_PROOF", "请上传管理员本人私有凭证(kind=license)", 403);
        ManualPayment row = manual.selectOne(Wrappers.<ManualPayment>lambdaQuery()
                .eq(ManualPayment::getKind, kind).eq(ManualPayment::getEntityId, entity));
        if (row != null) {
            require(reference.equals(row.getReference()) && Objects.equals(row.getAmountCents(), amount),
                    "PAYMENT_CONFLICT", "该记录已登记其他打款流水", 409);
        } else {
            row = new ManualPayment();
            row.setId(uid("mp_"));
            row.setKind(kind);
            row.setEntityId(entity);
            row.setReference(reference);
            row.setProofMediaId(proof);
            row.setAmountCents(amount);
            row.setNote(note);
            row.setActorId(admin);
            row.setCreatedAt(now());
            manual.insert(row);
            db.audit(admin, "payment.confirmed_manual", kind, entity,
                    map("reference", reference, "amount_cents", amount, "proof_media_id", proof, "note", note));
        }
        return new ManualPaymentVo(row.getId(), kind, entity, row.getReference(), row.getProofMediaId(), amount,
                row.getNote(), row.getActorId(), row.getCreatedAt());
    }

    private Withdrawal withdrawal(String id) {
        Withdrawal row = withdrawals.selectOne(Wrappers.<Withdrawal>lambdaQuery().eq(Withdrawal::getId, id).last("FOR UPDATE"));
        require(row != null, "NOT_FOUND", "提现不存在", 404);
        return row;
    }

    private boolean funded(Withdrawal row) {
        Map<String, Object> funds = summaries.earnings(row.getOwnerType(), row.getOwnerId(),
                subject(row.getOwnerType()) ? row.getUserId() : null);
        return number(funds.get("balance_cents")) >= number(funds.get("held_cents"));
    }

    private boolean rulesConfirmed() { return sessions.development() || flag(db.settings().get("rules_confirmed")); }
    private static boolean subject(String type) { return "merchant".equals(type) || "store".equals(type); }

    private void queue(String operation, String id, Map<String, Object> data) {
        Outbox row = new Outbox();
        row.setId(uid("out_"));
        row.setEntityId(id);
        row.setOperation(operation);
        row.setPayload(db.encode(data));
        row.setStatus("pending");
        row.setCreatedAt(now());
        outbox.insert(row);
    }

    private void complete(String operation, String id) {
        outbox.update(null, Wrappers.<Outbox>lambdaUpdate().eq(Outbox::getOperation, operation).eq(Outbox::getEntityId, id)
                .set(Outbox::getStatus, "completed"));
    }

    private WithdrawalVo view(Withdrawal row) {
        return response.toView(response.toDatabaseFields(row), WithdrawalVo.class);
    }
}
