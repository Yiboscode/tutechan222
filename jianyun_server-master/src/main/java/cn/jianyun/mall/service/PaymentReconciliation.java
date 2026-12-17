package cn.jianyun.mall.service;

import cn.jianyun.mall.vo.WechatPaymentResponses.Reconcile;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.stream.Stream;

/** One reconciliation pass for the worker, maintenance cycle and administrator action. */
@Service
@RequiredArgsConstructor
public class PaymentReconciliation {
    private final PaymentService alipay;
    private final WechatPaymentService wechat;

    public Reconcile reconcile() {
        Reconcile a = alipay.reconcileAlipay();
        Reconcile w = wechat.reconcile();
        return new Reconcile(Stream.concat(a.recovered().stream(), w.recovered().stream()).toList(),
                Stream.concat(a.errors().stream(), w.errors().stream()).toList());
    }
}
