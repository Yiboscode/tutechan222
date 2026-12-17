package cn.jianyun.mall.mapper;

import cn.jianyun.mall.model.PaperTicketBatchDetail;
import cn.jianyun.mall.model.PaperTicketDetail;
import cn.jianyun.mall.vo.PaperTicketResponses.ProductOption;
import cn.jianyun.mall.vo.PaperTicketResponses.StoreOption;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.List;

@Mapper
public interface PaperTicketReadMapper {
    PaperTicketDetail find(@Param("id") String id, @Param("code") String code, @Param("lock") boolean lock);
    List<PaperTicketDetail> tickets(@Param("batchId") String batchId, @Param("status") String status,
                                   @Param("sequence") Long sequence, @Param("limit") Integer limit, @Param("offset") long offset);
    long countTickets(@Param("batchId") String batchId, @Param("status") String status, @Param("sequence") Long sequence);
    PaperTicketBatchDetail batch(@Param("id") String id);
    List<PaperTicketBatchDetail> batches(@Param("storeId") String storeId, @Param("limit") int limit, @Param("offset") long offset);
    long countBatches(@Param("storeId") String storeId);
    long nextSequence();
    List<StoreOption> stores();
    List<ProductOption> products();
    StoreOption activeStore(@Param("id") String id);
    ProductOption approvedWater(@Param("id") String id);
}
