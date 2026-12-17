package cn.jianyun.mall.service;

import cn.jianyun.mall.vo.ProfitSharingResponses.Batch;
import cn.jianyun.mall.vo.WechatPaymentResponses.*;
import com.fasterxml.jackson.annotation.JsonUnwrapped;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

@Service
@RequiredArgsConstructor
public class MallWorker {
    private final PaymentReconciliation payments;
    private final RefundOutboxService refunds;
    private final ProfitSharingService shares;

    public record Result(@JsonUnwrapped Processed refunds, Reconcile reconciliation, Batch profitsharing) {
        public boolean failed() {
            return !refunds.errors().isEmpty() || !reconciliation.errors().isEmpty() || !profitsharing.errors().isEmpty();
        }
    }

    public Result runOnce() {
        Reconcile reconciliation = payments.reconcile();
        Processed processed = refunds.process(20);
        return new Result(processed, reconciliation, shares.processPending());
    }
}
