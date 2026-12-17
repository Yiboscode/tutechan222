package cn.jianyun.mall.admin;

import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.IntegrationStatusMapper;
import cn.jianyun.mall.service.CatalogService;
import cn.jianyun.mall.service.SessionService;
import cn.jianyun.mall.service.PaymentReconciliation;
import cn.jianyun.mall.service.RefundOutboxService;
import cn.jianyun.mall.vo.WechatPaymentResponses.Reconcile;
import cn.jianyun.mall.vo.WechatPaymentResponses.Processed;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.vo.IntegrationStatusVo;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import static cn.jianyun.mall.utils.Api.data;

@RestController
@RequestMapping("/mall-api/integrations")
@RequiredArgsConstructor
public class IntegrationStatusController {
    private final SessionService sessions;
    private final CatalogService catalog;
    private final DataStore db;
    private final IntegrationStatusMapper mapper;
    private final PaymentReconciliation payments;
    private final RefundOutboxService outbox;

    @GetMapping("/status")
    ApiResponse<IntegrationStatusVo> status(HttpServletRequest request, HttpServletResponse response) {
        sessions.admin(request, response);
        return data(new IntegrationStatusVo(catalog.capabilities(db.settings(), false), mapper.recentJobs()));
    }
    @PostMapping("/reconcile")
    ApiResponse<Reconcile> reconcile(HttpServletRequest request, HttpServletResponse response) {
        sessions.admin(request, response);
        return data(payments.reconcile());
    }

    @PostMapping("/outbox/process")
    ApiResponse<Processed> process(HttpServletRequest request, HttpServletResponse response) {
        sessions.admin(request, response);
        return data(outbox.process(20));
    }
}
