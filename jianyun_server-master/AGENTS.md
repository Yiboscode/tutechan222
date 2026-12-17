# 澧沄臻品商城 Java 后端

## 项目背景与范围

本工程为张家界本地商城提供交易与运营服务。消费者通过微信小程序购买特产、社区桶装水和水票，商家、门店、配送员和平台各自处理商品、履约及运营。Java 服务承接原服务的接口和 MySQL 数据模型。当前交付范围以控制器和验收记录为准，工作区的同城代驾、旅游拼团、酒店住宿等二期需求单独评审。

## 技术栈和代码入口

- Java 17、Maven、Spring Boot 3.3.5、Spring MVC、MyBatis-Plus 3.5.7、MySQL 8.4（文档目标版本）、Redis（可选的设置解析缓存）、ZXing 3.5.3（二维码）。媒体校验与处理需要相应的 FFmpeg、FFprobe、WebP 命令。
- 源码在 `src/main/java/cn/jianyun/mall`。 `MallApplication` 启动 HTTP 服务，`MallMaintenance` 提供运维命令。 `front` 和 `admin` 按调用场景组织 Controller，具体授权仍由服务端校验。
- `request` 维护请求对象，`vo` 定义响应，`service` 维护业务及事务，`dao`、`mapper` 和 `src/main/resources/mapper` 负责数据访问，`model` 对应数据库实体。
- MySQL 保存会话、订单、库存、结算及业务配置。媒体表保存路径，文件由媒体根目录提供。支付状态依据服务端验签回调、主动查询和对账，退款与分账还涉及后台任务。

## HTTP 接口

统一前缀为 `/mall-api`。以下列出业务入口，逐条方法、路径、控制器与兼容状态参见 [接口迁移清单](docs/接口迁移清单.md)；历史请求参数和响应示例见 [接口文档](../../文档/接口文档.md)。修改时以当前 Controller 映射和请求类核对。

| 模块 | 主要接口（省略统一前缀） |
| --- | --- |
| 探活、启动配置与选城 | `GET /health`、`GET /bootstrap`、`GET /cities`、`GET /communities`、`GET /stores` |
| 账号与微信 | `POST /auth/login`、`POST /auth/register`、`GET /auth/me`、`POST /auth/logout`、`POST /auth/password`；微信登录、注册和关联均为 POST，分别使用 `/auth/wechat/login`、`/auth/wechat/register` 和 `/auth/wechat/link` |
| 商品、地址、购物车 | `GET /catalog/products`、`GET /catalog/products/{id}`、`GET /catalog/categories`；`/addresses`、`/cart`、`/cart/items` 及其明细写接口 |
| 订单与售后 | `GET/POST /orders`、`GET /orders/{id}`，以及订单下的 `cancel`、`receive`、`review`、`tracking`、`refunds`、`profitsharing`；`GET /refunds`、`POST /refunds/{id}/decision` |
| 收银与回调 | `GET /payments/methods`；订单下的 `payment`、`payment/refresh`、`payment/alipay`、`payment/bankcard`、`sandbox-pay`；`/payment/bank-cards`；微信支付和退款通知位于 `/payments/wechat/notify`、`/refunds/wechat/notify`，支付宝通知为 `/payments/alipay/notify` |
| 订水与赠水 | `GET /water`、`POST /water/orders`、`POST /store/water-orders`、`POST /water/redeem` |
| 电子及纸质水票 | `POST /water/tickets`、`GET /water/tickets/holder-code`、工作人员 `/staff/water-tickets/{lookup,redeem,records}`；`/paper-tickets/{lookup,redeem}`；平台 `/admin/paper-tickets` 下的批次、作废、二维码、打印及 CSV |
| 商家、门店、配送 | `/merchant/products`、`/merchant/inventory`、`/merchant/orders`；`/store/orders`、`/store/orders/{id}/dispatch`；配送使用 `GET /delivery/tasks`、`POST /delivery/tasks/{id}/accept`、`POST /delivery/tasks/{id}/complete` |
| 营销、财务与运营 | `/marketing/me`、`/marketing/team`、`/marketing/qrcode`、`/marketing/sales-binding`；`/finance/summary`、`/finance/ledgers`、`/finance/withdrawals`；`/admin/dashboard`、`/admin/overview`、`/admin/reports`、`/admin/settings`、`/admin/permissions`、`/admin/profitsharing`、`/admin/export/{module}.csv` |
| 媒体 | `POST /media`（multipart），`GET /media/{id}`（按资源权限读取） |

## 前后端调用

- Web 通过同源 `/mall-api` 调用，登录建立 HttpOnly 会话 Cookie，写请求发送 `X-CSRF-Token`。小程序将 HTTPS origin 与 `/mall-api` 拼接，请求用 `Authorization: Bearer <token>`。管理、商家、门店和配送权限由后端按角色及业务范围判断。
- 常规 JSON 成功响应在 `data` 中，分页字段为 `items`、`total`、`page`、`page_size`，业务错误读取 `error.code` 和 `error.message`。文件下载、打印和支付回调有独立响应约定。金额用整数分，时间戳用 Unix 秒，报表日期用 UTC+8。
- 下单 `POST /orders` 接地址、商品数量和 `idempotency_key`，服务端按商家拆单、预占库存并清理购物车。相同业务提交的重试应复用幂等键。修改字段或状态时同步核对两个客户端。

## 构建与发布

1. 从工程根构建测试包 `mvn -Ptest -DskipTests clean package` 或生产包 `mvn -Pprod -DskipTests clean package`。两种构建均生成 `target/mall-backend-1.0.0.jar`，同一目录中后一次打包会覆盖前一次的产物。省略 Maven profile 时默认生产。大屏静态资源随本工程的 `src/main/resources/mall-dashboard` 打包。
2. 新库执行 `db/001-schema.sql`。已有库先在副本核对结构，有差异时准备增量 DDL。初始化权限、媒体文件迁移和兼容细节见 [数据库说明](db/README.md)。
3. 将 JAR 发布至应用服务器，用 Java 17 和受控环境变量运行 `java -jar <jar路径>`。默认端口 8802。与 Web 本地代理联调时设置 `MALL_PORT=8801`。核对 Spring profile、MySQL TLS、连接账号、`MALL_MEDIA_ROOT`、允许的 Origin、公共 URL 及实际启用的支付、分账、物流配置。环境专用数据库和 Redis 变量优先于通用变量。参见 [运行配置](docs/运行配置.md)。
4. 网关将外部 `/mall-api/` 原路径转发至 HTTP 服务。按已有部署约定保留静态资源访问和支付回调路径，核对上游转发头及公网 HTTPS。使用服务器已有的服务管理方式重启，用部署定时器运行同一 JAR 的 `worker` 命令执行单轮对账、超时订单处理、退款和分账。仓库未提供线上服务单元、实际网关配置或自动发布脚本。
5. 使用 `GET /mall-api/health` 与 `GET /mall-api/bootstrap` 检查数据库和启动配置，再验证实际入口的登录、图片与授权流程。发布前保留上一版产物及配置，涉及 DDL 时单独确认数据库回滚方案。

## 测试与验收

- 构建验证用测试 profile 生成 JAR，在隔离 MySQL/Redis 环境启动并使用合成角色账号、商品及库存。当前工程没有 `src/test`，Maven 打包结果只代表构建。
- HTTP 验证参考 [路由验收](docs/HTTP路由验收.md)。配合 [本机验证记录](docs/验证记录.md) 回归 Cookie/CSRF 与 Bearer、越权与状态约束、并发幂等下单和库存恢复、模拟支付、发货签收、退款、门店配送、赠水、水票核销与账本。
- 测试包验证模拟付款，生产包校验 Secure Cookie、环境隔离及模拟开关。微信换码、真实支付回调、分账、物流和发布后的网关行为通过对应环境联调。
