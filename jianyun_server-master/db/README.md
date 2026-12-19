# MySQL 初始化

## 宝塔独立预览库

当前站点使用独立 Docker 数据卷和 `liyun_preview_1215`。部署时由程序检查库名、测试环境与模拟提供方，只有空库或含本项目预览标记的库允许继续初始化。首批样例由事务写入，重启后沿用原样例订单与申请。请保留 `ly_preview_marker`，不要把该表复制到业务库。

`002-work.sql` 定义协同与履约相关表，`003-platform.sql` 定义流程规则、流程关联、待发事件、站内订单通知和商品索引同步表。启用 Flowable 时引擎另行维护自己的表。正式库升级须先在恢复副本验证建表及回退方案，避免直接在旧库开启预览初始化。运维细节见[宝塔部署说明](../../deploy/liyun/README.md)。

## 常规业务库

`001-schema.sql` 创建 Java 所需的业务表和索引。默认字符集 `utf8mb4`，排序规则 `utf8mb4_0900_bin`。脚本由部署人员执行，应用连接账号需具备相应表的业务读写权限。

```sh
mysql --user=部署账号 --password --database=测试库 < db/001-schema.sql
mysql --user=部署账号 --password --database=测试库 < db/002-work.sql
mysql --user=部署账号 --password --database=测试库 < db/003-platform.sql
mysql --user=部署账号 --password --database=测试库 < db/005-merchant-applications.sql
```

建表后可直接启动。默认业务设置来自 JAR 内的 `mall-db/settings-defaults.json`，`settings` 表保存后台明确修改过的值。下单与取消采用业务事务、提交键、订单及库存行锁，部分原有写流程继续使用 MySQL 命名锁。

`002-work.sql` 新建岗位、月度预算、申请、审批记录、付款草稿、配送回单、私有文件和附件关联八张表。`003-platform.sql` 新建流程、事件、消息和索引同步表。`005-merchant-applications.sql` 增加入驻申请及其审核履历。三个脚本使用 `CREATE TABLE IF NOT EXISTS`，不会覆盖已有同名表。已安装早期试行版本的库请在副本上核对列、索引和外键，尤其是 `delivery_proofs.coord_system`。

生产环境建议由迁移账号在备份后预建并验证。启用启动检查时，服务会在缺表时尝试执行增量脚本。新库的 `init-db` 按上述顺序执行四个脚本。商品索引优化脚本 `004-catalog.sql` 只在带标记的独立预览库自动应用，普通库可在 MySQL 8.0.23 及以上版本验证后单独执行一次。不要重复执行该脚本。

现有账号不会自动获得内部岗位。管理员在「移动协同 → 岗位与预算」按账号绑定城市内部门和职责。历史申请保留提交时的城市与部门。付款草稿仅用于后续财务处理。

如接入已有 MySQL 库，应先在数据库副本核对 `SHOW CREATE TABLE` 和默认配置。兼容的原库可直接供 Java 使用现有账号、会话、订单与库存。Java 启动时检查 `settings` 表，并补建缺失的微信登录、水票和支付扩展表。切换时先停止旧 Python 服务和 worker，再启用 Java 写入，因为两版使用各自的写入锁。

媒体表保存原文件路径。联调已有图片时需同时提供实际文件，并将 `MALL_MEDIA_ROOT` 指向对应的目录。
