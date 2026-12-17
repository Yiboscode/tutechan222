package cn.jianyun.mall.service;

import java.util.Map;
import cn.jianyun.mall.request.AccountRequests.SalesBindingRequest;
import cn.jianyun.mall.vo.AuthResponses.SalesUserVo;
import cn.jianyun.mall.utils.ResponseMapper;
import cn.jianyun.mall.vo.AuthResponses.SalesBindingVo;
import cn.jianyun.mall.vo.AuthResponses.CurrentSalesBindingVo;
import cn.jianyun.mall.vo.ApiResponse;
import cn.jianyun.mall.dao.DataStore;
import cn.jianyun.mall.mapper.SalesBindingMapper;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Service;


import static cn.jianyun.mall.utils.Api.*;

@Service
public class SalesBindingService {
    private final SalesBindingMapper mapper;
    private final DataStore db;
    private final ResponseMapper responseMapper;
    private final SessionService auth;
    private final RegistrationRelations relations;

    public SalesBindingService(SalesBindingMapper mapper, DataStore db, SessionService auth, RegistrationRelations relations, ResponseMapper responseMapper) {
        this.db = db;
        this.responseMapper = responseMapper;
        this.mapper = mapper;
        this.auth = auth;
        this.relations = relations;
    }

    public ApiResponse<SalesBindingVo> bind(SalesBindingRequest body, HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = auth.current(request, response);
        String code = body.code();
        return data(responseMapper.toView(db.transaction(() -> relations.bindCustomer(user.get("id"), code, true)), SalesBindingVo.class));
    }

    public ApiResponse<CurrentSalesBindingVo> binding(HttpServletRequest request, HttpServletResponse response) {
        Map<String, Object> user = auth.current(request, response);
        Map<String, Object> row = mapper.findBinding(user.get("id"));
        boolean bound = row != null && row.get("id") != null;
        return data(new CurrentSalesBindingVo(bound, bound ? responseMapper.toView(row, SalesUserVo.class) : null,
                row == null || row.get("sales_bound_at") == null ? null : number(row.get("sales_bound_at"))));
    }
}
