package cn.jianyun.mall.mapper;

import cn.jianyun.mall.vo.IntegrationStatusVo.Job;
import org.apache.ibatis.annotations.Mapper;
import java.util.List;

@Mapper
public interface IntegrationStatusMapper {
    List<Job> recentJobs();
}
