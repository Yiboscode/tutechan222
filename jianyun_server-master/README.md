# 澧沄臻品商城 Java 后端

Java 17、Spring Boot、MyBatis-Plus、MySQL 和 Redis。小程序接口位于 `cn.jianyun.mall.front`，后台管理和履约工作台接口位于 `cn.jianyun.mall.admin`，业务逻辑、持久化、实体和请求响应分别位于 `service`、`dao`、`mapper`、`model`、`request` 和 `vo`。对外 URL 前缀为 `/mall-api`。

原 Python 后端的 156 条 HTTP 路由均已实现 Java 入口。接口映射及本机验收范围见 [接口迁移清单](docs/接口迁移清单.md) 和 [本机验证](docs/验证记录.md)。生产支付、分账和外部服务须使用对应环境配置联调。

## 宝塔预览部署

[HTTPS 预览站](https://liyunzp.ltd/)由宝塔反向代理和 Docker 编排管理。参见[部署与回退说明](../deploy/liyun/联调与容量验收.md)和[联调方法](verification/README.md)。下文单独运行 Java 的命令适用于本机开发或传统进程部署，当前宝塔站点已由容器管理，勿重复启动后端或定时任务。

- `platform` 包提供 RabbitMQ 业务消息与重试、Elasticsearch 商品索引、Sentinel 搜索限流、Flowable 流程、运行指标和维护任务。Spring Boot 仍为模块化单体。服务发现可选，本次没有启动注册中心。
- `PreviewBootstrap` 只允许在独立测试库里生成模拟数据，公网仅开放样例查询。登录、审批发布、订单写入与票务操作在本机临时库中联调。
- 发布配置、数据目录、版本与验收步骤见 [deploy/liyun](../deploy/liyun/README.md)。原有正式库连接信息不进入体验包。

## 移动岗位和芋道商城

`work` 和 `front/WorkController` 提供同城配送、任务统计、七类审批、岗位与预算接口。交易预览、下单、库存变动和佣金计算沿用原接口及数据模型，通过 `trade` 使用芋道商城的计价、金额与状态类。保留的上游源码位于 `src/main/java/cn/iocoder/yudao`，许可位于 `src/main/resources/META-INF/LICENSE-ruoyi-vue-pro.txt`。

[联调手册](verification/README.md) 中的 `python verification/verify.py` 执行单元测试、Spring 路由对照、前端构建、HTTP 集成、百人争抢同一笔业务、k6 并发和跨端用例。添加 `--endurance --wechat --legacy` 可同时覆盖 5 分钟审批并发、微信开发者工具和旧服务回归。临时环境按独立目录、端口和随机密码启动，不需要借用业务数据库。

手机端与 Web 端通过同一账号对应的基础角色、岗位、城市和部门确定工作范围。部门主管和城市负责人共用审批节点，业务查阅员只获汇总权限。详情见 [验收记录](../deploy/liyun/联调与容量验收.md)及[账号与岗位对照](verification/README.md#从原后台角色进入手机端)。

## 本地启动

1. 准备 Java 17、Maven、MySQL 8.4 和 Redis。
2. 对新建的测试库按顺序执行 [基础建表脚本](db/001-schema.sql)、[岗位扩展](db/002-work.sql)、[平台扩展](db/003-platform.sql) 和 [商家入驻](db/005-merchant-applications.sql)。已有业务库的处理见 [数据库说明](db/README.md)。入驻、退款与履约联调见 [R8 业务复测](docs/R8业务复测.md)。
3. 在本目录执行下列命令，并将连接地址和账号替换为测试环境配置。数据库密码可通过运行环境注入 `MALL_MYSQL_PASSWORD`。

```sh
mvn -Ptest clean package
export MALL_JDBC_URL='jdbc:mysql://127.0.0.1:3306/mall_test?connectionTimeZone=UTC&tinyInt1isBit=false&sslMode=REQUIRED'
export MALL_MYSQL_USER='mall_test'
export MALL_REDIS_SETTINGS_CACHE=true
MALL_PORT=8801 java -jar target/mall-backend-1.0.0.jar
```

生产构建使用 `mvn -Pprod clean package`，同样生成 `target/mall-backend-1.0.0.jar`。省略 Maven profile 时按生产环境打包。

默认监听 8802。上面的命令将端口设为 8801，匹配 Web 本地代理。用 `GET /mall-api/health` 验证数据库、用 `GET /mall-api/bootstrap` 检查基础配置。建表脚本只创建结构，应用读取内置默认设置，账号和商品由已有业务数据或显式命令提供。

## Linux 启停脚本

将 [docs/shell](docs/shell/) 下的三个脚本和构建后的 `mall-backend-1.0.0.jar` 放在同一个部署目录。直接在仓库使用 `docs/shell/start.sh` 时，脚本会在后端工程目录查找 JAR 和配置。也可用 `MALL_JAR` 指定 JAR。服务器需有 Java 17、Bash、curl 和 util-linux 的 flock。

```sh
MALL_ENV_FILE=/etc/tutechan-test/mall.env ./start.sh start
./start.sh stop
MALL_ENV_FILE=/etc/tutechan-test/mall.env ./start.sh restart
```

未指定 `MALL_ENV_FILE` 时，脚本会读取部署目录下存在的 `.env.local`，并通过 Bash 将配置导出给 Java。Spring 配置通过 `MALL_CONFIG_FILE` 指定，也会加载部署目录中存在的 `config/application-secret.yml`。生产服务可设置 `SPRING_PROFILES_ACTIVE=prod`，HTTP 端口由 `MALL_PORT` 指定，默认 8802。JVM 默认使用 `-Xms128m -Xmx512m`，可通过 `MALL_JVM_XMS` 和 `MALL_JVM_XMX` 覆盖。

`stop.sh` 和 `restart.sh` 可分别直接执行。日志在 `runtime/mall-backend.log`。启动等待健康检查通过，停止通过 SIGTERM 让 JVM 正常退出。首次部署先完成 MySQL 初始化。

## 运维命令

先将 JDBC 指向已有的空库，使用具有建表权限的连接执行 `init-db`。`init-admin` 从终端交互读取密码。

```sh
java -jar target/mall-backend-1.0.0.jar init-db
java -jar target/mall-backend-1.0.0.jar init-admin --username 管理员账号
java -jar target/mall-backend-1.0.0.jar expire-orders
java -jar target/mall-backend-1.0.0.jar check-ledger
java -jar target/mall-backend-1.0.0.jar worker
```

测试环境可显式设置 `MALL_SEED_PASSWORD` 后使用 `seed` 生成示例账号、商品、库存和图片。该命令要求 Spring `test` profile 和空用户表。MySQL 初始化与旧库兼容说明见 [数据库说明](db/README.md)。

`worker` 执行一次支付对账、超时订单处理、退款队列和分账队列后退出。由部署环境的定时器按原频率启动。

- [工程分层](docs/工程分层.md)
- [运行配置与兼容约定](docs/运行配置.md)
- [接口迁移清单](docs/接口迁移清单.md)
- [本机验证](docs/验证记录.md)
