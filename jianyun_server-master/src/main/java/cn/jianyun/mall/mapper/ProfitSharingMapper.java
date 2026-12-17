package cn.jianyun.mall.mapper;

import cn.jianyun.mall.model.ProfitSharingLine;
import cn.jianyun.mall.model.ProfitSharingReceiver;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import java.util.List;

@Mapper
public interface ProfitSharingMapper {
    ProfitSharingReceiver receiver(@Param("type") String type, @Param("id") String owner);
    int register(ProfitSharingReceiver receiver);
    boolean hasLines(@Param("type") String type, @Param("id") String owner);
    List<ProfitSharingLine> lines(@Param("id") String id);
    int updateLine(@Param("id") String id, @Param("type") String type, @Param("owner") String owner,
                   @Param("status") String status, @Param("returnStatus") String returnStatus, @Param("reference") String reference);
    List<String> queued(@Param("at") long at);
}
