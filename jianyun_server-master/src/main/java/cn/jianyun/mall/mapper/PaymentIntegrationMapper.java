package cn.jianyun.mall.mapper;

import cn.jianyun.mall.model.IntegrationAttempt;
import cn.jianyun.mall.model.Outbox;
import cn.jianyun.mall.model.PaymentTrade;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.List;

@Mapper
public interface PaymentIntegrationMapper {
    int ensure(@Param("kind") String kind, @Param("id") String id, @Param("number") String number, @Param("now") long now);
    IntegrationAttempt attempt(@Param("kind") String kind, @Param("id") String id);
    IntegrationAttempt byNumber(@Param("kind") String kind, @Param("number") String number);
    int updateAttempt(@Param("kind") String kind, @Param("id") String id, @Param("response") String response,
                      @Param("reference") String reference, @Param("now") long now);
    String openid(@Param("id") String id, @Param("app") String app);
    List<IntegrationAttempt> awaitingPayment(@Param("limit") int limit);
    List<PaymentTrade> awaitingAlipay(@Param("before") long before, @Param("since") long since, @Param("limit") int limit);
    List<Outbox> refundJobs(@Param("now") long now, @Param("limit") int limit);
}
