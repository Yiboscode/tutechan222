package cn.jianyun.mall.platform;

import org.flowable.spring.ProcessEngineFactoryBean;
import org.flowable.spring.SpringProcessEngineConfiguration;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.transaction.PlatformTransactionManager;

import javax.sql.DataSource;
import java.util.UUID;

/** Flowable shares the application's datasource and transaction manager. No separate REST console. */
@Configuration(proxyBeanMethods=false)
@ConditionalOnWebApplication
@ConditionalOnProperty(name="liyun.flow.enabled",havingValue="true")
public class ApprovalEngine {
    @Bean
    SpringProcessEngineConfiguration approvalConfiguration(DataSource db,PlatformTransactionManager transactions) {
        var cfg=new SpringProcessEngineConfiguration();
        cfg.setDataSource(db);
        cfg.setTransactionManager(transactions);
        cfg.setDatabaseSchemaUpdate("true");
        cfg.setAsyncExecutorActivate(false);
        cfg.setDisableIdmEngine(true);
        cfg.setDisableEventRegistry(true);
        cfg.setHistory("audit");
        cfg.setIdGenerator(()->UUID.randomUUID().toString());
        cfg.setCreateDiagramOnDeploy(false);
        // Templates contain only a fixed decision variable. No Spring beans are exposed to expressions.
        cfg.setBeans(new java.util.HashMap<>());
        return cfg;
    }

    // Force schema initialization before HTTP traffic, never inside an employee's read-only request.
    @Bean
    org.springframework.beans.factory.InitializingBean ensureApprovalEngine(org.flowable.engine.ProcessEngine engine) {
        return () -> engine.getRepositoryService().createProcessDefinitionQuery().count();
    }

    @Bean
    @org.springframework.context.annotation.DependsOn("verifyMysqlSchema")
    ProcessEngineFactoryBean processEngine(SpringProcessEngineConfiguration cfg) {
        var factory=new ProcessEngineFactoryBean();
        factory.setProcessEngineConfiguration(cfg);
        return factory;
    }
}
