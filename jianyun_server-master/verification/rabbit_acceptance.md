# RabbitMQ 订单事件专项验收

## 准备

在 `jianyun_server-master` 下运行。先按 [联调手册](README.md) 安装测试依赖、MySQL 8 可执行程序并构建 `mvn.cmd -Ptest package`。Python 环境还需要 `pika==1.3.2`。使用官方便携版 [RabbitMQ 4.2.5](https://github.com/rabbitmq/rabbitmq-server/releases/tag/v4.2.5) 和 [Erlang/OTP 27.3.4.7](https://github.com/erlang/otp/releases/tag/OTP-27.3.4.7) 解压目录。Windows 的示例命令如下。

```powershell
$env:ERLANG_HOME = 'C:\test\otp'
$env:RABBITMQ_TEST_HOME = 'C:\test\rabbitmq_server-4.2.5'
python -u verification/rabbit_acceptance.py
```

脚本会检查测试 JAR，使用随机回环端口、独立临时目录、独立 EPMD 和模拟用户，关闭自动维护任务。数据库、RabbitMQ、Java 均由脚本启动和收尾。无须安装系统服务，不接受外部队列、数据库或支付网关地址。支付与分账均使用本地模拟通道。结果写入 `target/rabbit-acceptance.json`，保存测试 JAR 摘要和汇总指标。失败时会保留失败状态，下一次运行覆盖原报告。

## 验收范围

1. 在真实 RabbitMQ 节点上确认订单、支付消息已被消费者处理。核对订单编号和用户收件箱，其他用户看不到该笔记录。
2. 停止本次测试创建的 RabbitMQ 进程。使用已付款订单完成快递收货和模拟分账入队，另用 12 个买家并发执行 120 次提交、120 次重放和 120 次取消。验证库存已恢复，MySQL 中有 241 个尚待投递的事件，且发生过发布重试。
3. 在临时事件表中分别模拟一条发布中断和一条消费中断后的过期租约。重启同一节点，核对积压清空、分账状态、结算笔数、逐事件账本平衡和消息归属。`recovery_seconds` 从 AMQP 节点接受连接后开始计算，不含节点启动时间。
4. 通过 AMQP 将已完成的创建、支付、分账事件各重复发送 12 次，确认重复事件没有重复生成收件箱记录或账本行，再发出一笔新订单并取消。
5. 节点在线时再用 12 个买家执行 500 个独立订单，每个包含提交、重复提交和取消。核对 1,500 次 HTTP 操作产生的 1,000 个有效事件、每张订单的两条库存流水、库存净变动和消费进度。最终应有 1,245 个完成事件，死信队列、待消费队列、数据库未完成事件均为零。

`active_broker.submit_seconds` 记录提交所有 HTTP 操作的时间。`pending_after_http` 是 HTTP 结束时尚未完成的事件数。`completion_seconds` 还包含事件处理完成的等待时间。`events_per_second` 按整个在线批次测算，不能外推成集群持续吞吐能力。测试不含真实资金分账、多节点选主、跨机网络故障或长期积压。
