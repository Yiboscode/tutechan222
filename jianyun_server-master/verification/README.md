# 澧沄臻品 · 移动岗位与商城联调

本手册适用于同一目录下的 `liyun-miniapp`、`liyun-admin-web` 和 `jianyun_server-master`。手机端是 UniApp，网页端是芋道 Vue 3 管理端，二者共用 Java 服务与 MySQL。

[RabbitMQ 断连与重复投递](rabbit_acceptance.md) 和 [Redis 断连与恢复](redis_配置缓存验收.md) 均使用本机一次性中间件。R8 的独立搜索、节点故障恢复和 20,000 会话实测见 [搜索与在线验收](R8-搜索与在线验收.md)。交易、入驻和账本复验见 [R8 业务复测](../docs/R8业务复测.md)。

## 公网预览与本机联调

[宝塔预览站](https://liyunzp.ltd/) 提供只读样例商品接口和浏览器本地模拟操作。对应的运维说明、交付包、回退与验收方法见 [宝塔部署说明](../../deploy/liyun/README.md)。下面的同站登录、跨端写入和审批流程发布仅在本机临时库中验证，公网 HTTPS 预览不接收真实账号或写入。

## 一分钟找到入口

在项目总目录双击 [启动本机联调.cmd](../../启动本机联调.cmd)，保持窗口开启。脚本会使用已有的测试构建启动一套临时数据，自动打开手机端和后台两个标签页。等到窗口显示两个地址和一组随机密码即可操作。首次构建或清理过 `target`、`dist` 时，先按后面的「重新构建」操作。

1. 手机端可以从「我的 → 岗位工作台」进入。点击「登录同站业务后台」，输入下表账号和窗口本次生成的密码。启动时会打开带岗位说明的手机预览页 `/phone`，默认宽度 390 像素。电脑上可切换至 320 或 430 像素，也可以单独打开手机端。选择岗位只更新提示和可复制的账号。实际权限以登录账号为准。
2. 后台进入「移动协同」，单独登录。手机与网页可使用两个不同账号。若要同时打开多个手机账号，请用独立浏览器配置文件或无痕窗口分开会话。
3. 手机打开 `/pages/liyun-work/index`，本机后台打开 `/operations/#/work`。单独部署后台时入口为 `/#/work`。不登录 Java 服务时，原离线页面只读写本机模拟数据。联调中请从工作台的「商城与订水」下单，避免与旧版离线记录混淆。
4. 回到启动窗口按回车结束。本次更改随临时库一起清除，重新打开会生成新的端口、数据和密码。仅限本机，不能把 127.0.0.1 的地址直接发给其他手机。

需要修改审批顺序时，用本次生成的管理员账号登录电脑端「移动协同 → 审批流程」。可选择请假、报销、用章、采购、合同、出差、外出，调整加签顺序并确认发布。只影响同一个临时库里的后续新申请。

### 从原后台角色进入手机端

原 Web 后台右上角提供四个内置角色用于切换模拟视图。下表给出对应的联调账号。授权由 Java 服务保存，切换旧页面的显示角色不会更改登录账号的权限。

| 原后台角色 | 联调账号 | 手机上能办的事 |
| --- | --- | --- |
| 总部管理员 | `demo_admin` | 开通员工和骑手、分配岗位、设置月度预算。纸票批次与双联打印在 Web 办理。 |
| 城市负责人 | `city_lead` | 处理本城本部门的主管待办，查看本部门汇总。与部门主管共用同一环节。 |
| 财务复核员 | `finance` | 核对流转到财务节点的费用申请，通过后生成付款草稿。不会发起实际支付。 |
| 业务查阅员 | `observer` | 只看本城本部门当月件数和进度，无法打开个人单据和凭证。 |

如果员工兼任多项工作，可为同一人授予多项职责。先在 Web 的「移动协同」核对岗位范围，再用该账号进入手机工作台。新增的岗位名称不会直接获得审批权。

### 推荐体验顺序

| 目标 | 账号 | 操作与结果 |
| --- | --- | --- |
| 骑手接单 | `demo_rider`、`rider2` | 点「待接单」接单。「配送中」有已接任务，可清点装车、出发、到户签到、签收并登记空桶，或上报异常。 |
| 调度和仓库 | `dispatcher`、`warehouse` | 调度筛选待派单或异常，选同城骑手派单，仓库筛选待装车并核对数量。回到骑手端刷新。 |
| 城市负责人 | `city_lead` | 处理本人所属城市及部门的主管环节。与主管共用一个待办，任一人处理后另一人的待办同步消失。 |
| 业务查阅员 | `observer` | 只看本人城市、部门的汇总件数，不展示申请人、单据明细、附件和审批操作。 |
| 手机申请、电脑审批 | `employee`、`manager`、`finance` | 员工提交报销，主管在后台审批，财务在手机审批。员工打开「我发起的」查看同一份记录。也可退回补件、重提或撤回。手机与网页均可按标题、申请人、部门和申请类型搜索当前列表内的所有授权记录。 |
| 专业审批 | `hr_staff`、`buyer`、`legal`、`risk`、`budget` | 对应人事、采购、法务、风控和预算。只有流转到自己节点的申请才出现在待办。 |
| 订水与特产 | `demo_user`、`demo_store`、`demo_merchant` | 会员选商品、地址和数量，查看报价并模拟付款。门店交接订水，特产商家发货，会员确认收货和评价。 |
| 纸质和电子水票 | `demo_admin`、`demo_user`、`demo_store`、`demo_rider` | 后台发行纸票、查看双联打印页。会员购买电子水票。门店或骑手查验并核销，后台查看记录。请勿将测试票用于营业。 |
| 账号和岗位 | `demo_admin` | 开通员工或骑手、绑定城市和部门、设置职责及部门月度预算。新开账号首次登录需改密。 |
| 渠道业绩 | `demo_referrer` | 查看推广业绩与直属团队。 |

以上 19 个账号均使用本次启动生成的临时密码。可先用主管通过预置的三天请假，再用人事岗复核，最后让员工查看两条意见。

预置了待交接、待接单、待装车、待审请假和报销、礼盒采购、合同用章、高风险经销协议、超预算货架采购、待发货特产、纸票及电子票。预置地点在张家界，浏览器用 WGS84，微信联调样本用 GCJ‑02。两组都是独立的模拟坐标。异地定位超限会被拦截，可上报异常。已有订单快照不会随收货地址变化。自动化通过浏览器定位接口提供测试点位，检查距离与签到。测试没有关闭距离限制。

如果希望在本人所在地试送一单，可在本机联调环境以会员身份进入「商城与订水 → 收货地址 → 新增地址」，使用模拟收货信息。只有愿意提供测试位置时，才在收货地点点「使用当前位置作为送达点（可选）」，授权后保存并选用。下单并完成模拟付款，由门店交接，骑手接单后在同一设备和地点签到。请仅在临时环境操作。H5 打开来自微信端的 GCJ‑02 地址时，需另外配置可用的坐标转换服务，不能直接用浏览器经纬度代替。

### 新版工作台和设计稿

[原版可编辑 Figma 文件](https://www.figma.com/design/UW4ZgsrO7PvAXpTAy5TvwJ/?node-id=1-2) 保存在当前用户草稿中，访问范围沿用原设置。本地可以打开 [十屏预览](../../澧沄臻品-骑手与移动审批设计稿.html) 切换画板、对照 H5 实测截图或复制单屏 SVG，也可取用 [分屏文件](../../移动设计稿/)。运行界面按容器宽度、模拟身份、已登录权限和当前数据变化。运行截图和录像见文末验收报告。

- 骑手底栏包含「工作台、配送、核销、路线、我的」。待接单只展示站点和社区，接单后才显示详细地址及联系入口。路线只列当前骑手的在途订单，可调整先后、恢复默认或打开对应任务。调整顺序仅保存在本机当前账号下，未启用自动最短路径规划。
- 在「路线」查看首站模拟地图，点地图、首站按钮或每张订单卡的「模拟导航」可以预览本站。也可在「配送 → 配送中」直接点「模拟导航」。点「开始模拟」后骑手沿街道骑行，可暂停、继续和重新模拟。约 12 秒播放完成，点「返回任务」回到原列表。地图使用小程序内置图形，模拟轨迹、距离与时间不对应现实道路。仅有文字地址也可体验。预览不使用定位，不调用地图服务，不改变履约记录。实际到户签到仍沿用原有位置核验。
- 审批岗底栏包含「工作台、审批、申请、进度、我的」。可按申请类型筛选，点选常用意见后可改写，退回和驳回要写明原因。处理完可选择下一件，每次决定独立确认。城市负责人和部门主管同时提交 16 次不同处理意见时，测试要求只有一条生效，其余 15 条收到版本冲突，并核对操作人、状态、意见和历史。申请人可查看进度、撤回和补件。普通员工、调度、仓库、门店、商家与查阅员的底栏按权限调整。
- 「切换身份」只用于离线模拟。正式登录后按服务端返回的基础角色和岗位组合展示。已有授权可叠加，查阅岗自身只提供部门汇总。城市负责人和部门主管按同一审批节点处理，限定本城市、本部门、非本人申请。平台管理员可在电脑端「移动协同」预览授权范围。原经营模拟列表内的角色名称不直接授予操作权限。

## 后端与规则

[芋道经典商城](https://github.com/YunaiV/ruoyi-vue-pro/tree/24ea3bfd04c6af6d2dc645104eadfb5e5907609c/yudao-module-mall) 的 JDK 17 源码版本为 `24ea3bfd04c6af6d2dc645104eadfb5e5907609c`。复用 16 个完整类文件及 2 个工具类中的 16 个方法，保留 [MIT 许可](../src/main/resources/META-INF/LICENSE-ruoyi-vue-pro.txt)。[清单](upstream.json) 记录原路径和 SHA-256。`python verification/upstream.py` 在后端目录校验本机副本，另加 `--archive 原始源码.zip` 可用同一提交的 GitHub 源码压缩包核对全部文件及方法正文。

- 保留 Spring Boot 3.3.5、MyBatis-Plus 3.5.7、现有字符串 ID、整数分和 `/mall-api` 契约。`trade/MallPricing` 适配芋道商品 SKU、SPU、计价请求与结果、分成计算和交易状态。超出芋道整数分范围的旧大单使用受限的长整数。`TradeProductSkuOrderHandler` 按稳定顺序处理库存。保留原项目的多商家拆单、支付、退款和水票账本。
- `work/WorkPolicy` 使用芋道流程实例及任务状态枚举。业务路由由本项目服务端计算。本机联调和宝塔预览使用 Flowable 7.1.0。主管审批后可按管理员发布的顺序加签，系统保留条件必审节点，审批中、退回补件的申请继续使用提交时的流程。主管按城市和部门分配，专业审批按城市和岗位分配，禁止审批本人申请。已撤销岗位的旧会话在写入时重新校验。
- `work/WorkService` 管理申请、版本、历史快照与预算。报销、采购按申请时的北京时间月份预占部门预算。余额不足先转预算岗，补足后才可进入主管环节。批准后转为已用并生成一笔付款草稿，驳回、退回补件或撤回时释放占用。补件重提重新计算路线。草稿不会实际转账。
- `work/MobileDelivery` 处理同城任务。异常暂停后需先处理再续送或重新分派。`mall.delivery-checkin-meters` 默认 500 米，有收货坐标时要求同一坐标系并校验距离。旧地址缺坐标或坐标系时只能记录签到位置，不能证明实际到户。回单记录签收姓名或回单号及空桶数，可附现场照片和手写签名。
- 每张申请可附三张凭证，签收可附一张照片和一份手写签名，单张最多 5 MB。联调模式上传 JPEG 或 PNG，手写签名使用 PNG。凭证随单据提交并按当前权限读取。离线图片仅保留在本次打开的程序内，请用测试素材。补件替换旧图后，旧图停止提供预览。取消或未能提交的上传不公开，正式上线前应按实际保留要求定期清点未关联文件。
- 新增表见 [002-work.sql](../db/002-work.sql)，包括 `work_staff`、`work_budgets`、`work_applications`、`work_actions`、`work_payment_drafts`、`delivery_proofs` 和用于关联私有附件的 `work_attachments`。已有库先按 [升级要求](../db/README.md) 在副本做备份恢复和差异核对。自动化覆盖了全新建库及基础结构升级，未接触线上数据。

### 代码复用与项目边界

| 业务 | 复用和改造 | 项目入口 | 主要回归 |
| --- | --- | --- | --- |
| 特产、订水与水票试算 | 复用芋道 SKU、SPU 对象、交易计价请求和响应，以及计价辅助方法。按现有字符串商品编号在试算内建立临时映射，数据库主键不变 | [MallPricing](../src/main/java/cn/jianyun/mall/trade/MallPricing.java)、[OrderService](../src/main/java/cn/jianyun/mall/service/OrderService.java) | 多商家拆单、合并相同商品、报价变化确认、分值及数量边界 |
| 佣金和收货 | 复用金额比例、交易状态工具。保持原有万分比及向下取整规则，社区配送仍区分在途、送达和顾客确认 | [OrderService](../src/main/java/cn/jianyun/mall/service/OrderService.java) | 佣金合计、配送回单、顾客确认和账本平衡 |
| 库存 | 按芋道订单处理器的职责拆分。本项目实现预占、取消恢复、稳定加锁顺序及库存流水，使用既有 Mapper | [TradeProductSkuOrderHandler](../src/main/java/cn/jianyun/mall/trade/TradeProductSkuOrderHandler.java) | 抢库存、提交重试、逆序购物篮、取消和过期订单恢复 |
| 申请和审批 | 复用芋道流程与任务状态枚举，在现有账号体系下按城市、部门和岗位控制待办、意见、退回、补件和预算 | [WorkPolicy](../src/main/java/cn/jianyun/mall/work/WorkPolicy.java)、[WorkService](../src/main/java/cn/jianyun/mall/work/WorkService.java) | 自审、跨部门、岗位撤销、旧版本、重复提交、付款草稿、并发报销 |
| 配送与凭证 | 继续使用本项目门店、骑手、订单与水票数据。配送动作、私有凭证授权和回桶处理按本项目业务实现 | [MobileDelivery](../src/main/java/cn/jianyun/mall/work/MobileDelivery.java)、[WorkAttachments](../src/main/java/cn/jianyun/mall/work/WorkAttachments.java) | 两人接单、任务退回、签到距离、签收图、图片读取权限和重复核票 |

### 七类审批的默认流程

除预算前置检查外，均从部门主管开始。以下阈值为本版默认规则，调整时同步修改 `WorkPolicy`、表单说明和路由测试。

| 申请 | 主管同意后的节点 |
| --- | --- |
| 请假 | 病假或含首尾至少 3 天转人事 |
| 报销 | 财务 |
| 用章 | 合同章或对外送达转法务。其他情况使用财务章转财务 |
| 采购 | 采购岗，服务类再经法务，最后财务。金额按数量和单价重新计算 |
| 合同 | 法务，高风险或金额不低于 10 万元再转风控 |
| 出差 | 预算不低于 5,000 元转财务 |
| 外出 | 主管通过后结束 |

### 高频操作

员工、调度与仓库可直接打开请假、报销和外出表单，最近发起的申请可直接查看进度。门店显示社区订单待交接和已发货数量，商家显示本商家实物订单，含特产及订水。发货摘要不展示收货人及其联系方式。点击对应数字可进入同口径列表，电子水票不计入发货。平台管理员可直接打开内部员工或骑手的账号创建表单，需手动填妥并确认。渠道可查有效招募和权限内的业绩，会员可直达订水、特产、水票、地址和订单。

### 联调接口

接口前缀为 `/mall-api`。手机使用 Bearer 登录，网页使用 HttpOnly 会话 Cookie 和 `X-CSRF-Token`。接口在 [WorkController](../src/main/java/cn/jianyun/mall/front/WorkController.java) 和原商城控制器中。金额以分传输，响应读取 `data`，冲突时刷新最新状态，不直接重放已更改的操作。

| 接口 | 用途 |
| --- | --- |
| `GET /work/me`、`GET /work/summary` | 当前岗位和按权限过滤的待办数。`dashboard=true` 包含骑手今日件数、回桶数或已授权的部门月报 |
| `GET /work/staff?username=…`、`PUT /work/staff/{id}` | 查询人员和分配职责 |
| `GET /work/budget`、`PUT /work/budget` | 查询与修改城市、部门、月份对应的预算 |
| `GET /work/applications` | `tab` 取 `pending`、`mine`、`done` 或 `revision`。可选参数 `q` 不超过 100 字，按标题、申请人、部门或申请类型匹配。可用 `kind` 按七类表单筛选。先核对岗位与城市，再筛选分页，百分号和下划线按字面匹配 |
| `POST /work/applications`、`GET /work/applications/{id}` | 使用 `form` 和 `idempotency_key` 提交，按权限查看详情与历次操作 |
| `POST /work/applications/{id}/decision` | 携带 `version` 和 `action` 审批、退回、驳回、撤回或重新提交 |
| `GET /work/riders`、`GET /work/deliveries` | `tab` 取 `station`、`pool`、`mine`、`done`。骑手可用 `tab=mine&order_id=…` 聚焦本人的在途订单。站点可选 `filter=pool`、`accepted` 或 `paused`，筛选在分页前执行 |
| `POST /work/deliveries/{id}` | 派单、接单、装车、出发、到户、签收、异常、恢复、退回待接池 |
| `POST /media`、`GET /media/{id}` | 采用 multipart 的 `file` 和 `kind` 上传。申请图片用 `work_form`，签收照片用 `work_photo`，签名用 `work_signature`。提交申请带 `form.attachments`，签收带 `photo_id` 或 `signature_id`。读取凭证需认证，禁止将媒体目录配置为公共静态文件。 |
| `GET /work/deliveries/{id}/receipt` | 顾客本人、当单骑手和同城调度可查已签收回单。 |
| `POST /orders/settlement?kind=goods` | 预览特产订单，订水和水票分别用 `water` 和 `ticket`。预览不扣库存。特产从购物车结算时，预览和正式提交均传 `from_cart: true`。默认按立即购买处理，保留购物车。购物车数量不足会返回 `409 CART_CHANGED` |
| `POST /work/applications/preview` | 传入 `form` 获取含加签的 `route` 与 `revision`，提交审批时带上 `rule_revision`。补件预览带原 `application_id` 和 `version` |
| `POST /merchant-applications`、`GET /merchant-applications/mine`、`POST /merchant-applications/{id}/resubmit` | 会员提交、查看进度、补件。营业执照上传使用 `kind=license`，补件带当前版本。管理端用 `GET /admin/merchant-applications` 和 `POST /admin/merchant-applications/{id}/decision` 审核 |
| `POST /orders/{id}/refunds`、`GET /orders/{id}` | 会员提交退款申请、查询售后进度。管理端用 `GET /refunds` 和 `POST /refunds/{id}/decision` 审核 |
| `POST /orders`、`POST /water/orders`、`POST /water/tickets` | 正式提交带上 `quote_hash` 和 `idempotency_key`。原请求重试复用提交键，报价变化返回 `409 QUOTE_CHANGED`，重新确认后再提交 |

## 重新构建

以下 PowerShell 命令均从项目总目录执行。验证过的环境为 Windows、JDK 17、Maven 3.8、Node 24、npm、pnpm、Python 3.12、Chrome、MySQL Server 8.0.37、k6 2.4。需要的是本机 `mysqld` 程序，无需连接或停止已有 MySQL 服务。非默认安装位置可用 `TEST_MYSQLD` 指定可执行文件。测试专用 Python 环境和 npm 依赖可按需单独安装。

```powershell
$qa = "jianyun_server-master\verification"
python -m pip install -r "$qa\requirements.txt"
npm ci --prefix liyun-miniapp
pnpm --dir liyun-admin-web install --frozen-lockfile
npm ci --prefix $qa --ignore-scripts
python -u "$qa\verify.py" --only build
.\启动本机联调.cmd
```

`--only build` 使用 `mvn -B -Ptest package`、两端单元测试、H5、Web 和微信构建，以及分包大小与引用检查。产物为 `jianyun_server-master/target/mall-backend-1.0.0.jar`、`liyun-miniapp/dist/build/h5`、`liyun-miniapp/dist/build/mp-weixin` 和 `liyun-admin-web/dist`。构建会重新生成对应输出目录。请将手工文件放在源码或独立存档目录。

### 自动化测试

```powershell
$qa = "jianyun_server-master\verification"
python -u "$qa\verify.py"
python -u "$qa\verify.py" --only platform
python -u "$qa\verify.py" --only business
python -u "$qa\verify.py" --only commerce
python -u "$qa\verify.py" --only burst
python -u "$qa\verify.py" --only teams
python -u "$qa\verify.py" --only profiles
python -u "$qa\verify.py" --only office
python -u "$qa\verify.py" --only mobile
python -u "$qa\verify.py" --only ui
# 单独验证商城购买、跨店拆单、商家评价隔离、水票权益和渠道授权
python -u "$qa\verify.py" --only buyer
# 单独验证商家入驻、退款及审批加签，可追加 --only onboarding、--only refund 或 --only approval
python -u "$qa\r8_clients.py"
python -u "$qa\verify.py" --only roles
python -u "$qa\mobile.py" --only signature
python -u "$qa\mobile.py" --only print
python -u "$qa\mobile.py" --only tickets
python -u "$qa\verify.py" --only preview
python -u "$qa\verify.py" --only wechat
python -u "$qa\verify.py" --only walk
.\启动本机联调.cmd --smoke
```

默认执行 Java 和前端测试、构建、生产模式隔离测试、HTTP 集成、六组百人并发冲突、商城与配送两套 k6 场景、Chrome 手机和后台跨端流程、本机启动复测。添加 `--endurance` 可再跑 5 分钟持续并发。`--only office` 只跑这一项。`--smoke` 由根目录联调脚本接收，使用 19 个账号逐个登录并核对身份，再检查预览宽度、岗位说明、登录、刷新与跨端会话。Windows 下 `--only preview` 通过这个脚本启动，结果写入验收记录。`--only` 各行是独立重跑方式，依赖已构建的产物。`--only java` 仅执行 Java 测试及打包。不要使用 Python 的 `-O`。测试使用随机端口、随机凭据和临时数据库，关闭 Redis 设置缓存。旧环境中的数据库、支付和物流变量不会用于压测。全部 k6 请求均指向本机回环地址。

| 验收 | 检查方式 |
| --- | --- |
| 接口兼容 | [ApiRoutesTest](../src/test/java/cn/jianyun/mall/ApiRoutesTest.java) 使用 Spring MVC 解析编译后的控制器，逐项对照 [原 156 条接口](../docs/接口迁移清单.md) 和 30 条扩展接口的 HTTP 方法及路径。包含岗位、审批预览、商家入驻、商城报价、支付与纸票素材。路由匹配本身不验证各接口的全部业务逻辑。 |
| 商家与交易 | [R8 业务复测](../docs/R8业务复测.md) 涵盖升级库上的入驻补件、并发审批、票务冻结、退款报表、快递收货、送达回单、退款分页及账本差错。单独执行 `python verification/r8_commerce.py --fresh` 可核验全新数据库。 |
| 生产模式 | `--only profiles` 在临时项目用独立连接配置打包，复跑 Java 用例并检查两种包的配置隔离。验证生产模式登录 Cookie、拒绝模拟支付、保留待付款并允许取消，全程使用临时 MySQL。 |
| 并发冲突 | 16 人争抢 5 件商品、重试提交和取消、支付取消竞争、两名骑手抢单、跨门店和骑手重复核票、多人争同一审批版本。核对数据库最终数量和流水。 |
| 每轮 100 个账号 | `--only burst` 在同一个临时库建立 400 个独立身份和测试会话。每组 100 个客户端在同一处等待，全部到齐后同时发起一次请求。分别争抢配送任务、确认装车、核销同一张纸票、主管审批、财务复核、购买限量商品。前五组各 1 次写入成功，最后一组限 20 件。其他请求须逐项返回约定的 403 或 409 与对应业务错误码，再核查接单人、签收及结算、核销记录、审批历史、付款草稿、预算与取消后的库存。任何其他拒绝或服务器错误都会导致测试失败。 |
| 商城 k6 | 先单人试跑，24 个不同账号在 38 秒内逐级加压再回落。每轮查询商品、岗位、申请列表、报价、下单、原请求重放和取消，共 7 次请求。 |
| 岗位 k6 | 16 个虚拟用户分别驱动一组员工、主管、财务、仓库和骑手，共 80 个独立身份，复用门店。每组执行 4 轮，每轮报销和订水合计 14 次请求。场景限速 110 请求/秒。 |
| 审批持续并发 | 48 个员工账号分属 6 个部门，各部门共用预算，6 名主管及 3 名财务处理。共 57 个独立账号。用 30 秒升至 48 个虚拟用户，维持 240 秒，再用 30 秒回落。限速每秒 160 请求，只统计业务请求。覆盖重复提交、搜索、一次通过、退回补件后通过、撤回和驳回。根据每笔操作记录重算结果和分部门预算，逐张复核付款草稿。 |
| 通过标准 | 三套场景均要求 HTTP 失败率 0、业务检查 100%、单次 HTTP 请求 P95 低于 1,500 毫秒，并复查订单、库存、预算、回单和账本。P95 不含用户思考时间。持续审批还检查第 36 至 96 秒和第 204 至 264 秒两个稳定区间的 P95，并记录全程的 P99。正式的 5 分钟审批测试另要求全程 P95 低于 500 毫秒、P99 低于 1,000 毫秒。超过保护阈值提前停止的批次不计为通过。 |
| 跨端 | Playwright 使用 Chrome 验证手机与 Web 登录、岗位权限、订单、补件、触摸签名、凭证预览、交接、纸票打印及核销。ZXing-C++ 从浏览器实际显示的票面读取二维码后提交核销。另用 32 张新票，在双联版和单码标签版共识读 64 张截图，核对同号配对和不同票号之间的唯一性。单独复测可以指定 `--only print`，仍需实物试印试扫。 |
| 短屏签收 | `--only mobile` 重新跑 UniApp 单元测试，构建 H5 和微信小程序并校验分包。`mobile.py --only signature` 针对 390 × 676 的短屏，在 1 倍和 2.5 倍像素密度下滚动回单、触摸签字，并逐边核对签名区域内的笔迹范围。改动后用 `verify.py --only ui` 更新完整跨端验收记录。 |
| 微信 | 使用微信开发者工具稳定版的本机自动化端口，分别检查连接本地 Java 和离线构建的页面。验证跳转、渲染、角色数据及待办。以实际路径去重，逐一核对 38 个已注册页面，商家入驻页单独检查未登录拦截。另查推广码、招募、推荐和明细。离线商城先用不存在的编号验证确认订单及订单详情的空状态，再由原商城模型在内存生成一笔两件莓茶的模拟订单。开发者工具临时替换存储读取结果，核对购物车、确认订单、订单列表和详情，金额从 90 元优惠至 73.60 元。最后还原存储读取函数并验证临时数据已撤下，不向用户的购物车和订单写入测试商品。联调商城的下单、支付、履约及评价由浏览器验证。临时构建从 WXML 提取事件名，在模拟器内触发签收笔画和审批事件，自动确认原生对话框。校验客户下载的签名 PNG 含可见笔迹，主管与人事的两条意见和员工看到的结果一致。 |

微信工具测试使用 `verification/package-lock.json` 锁定的 `miniprogram-automator`。运行前仅在本机临时开启微信开发者工具的服务端口，结束后关闭。可用 `WECHAT_DEVTOOLS_CLI` 指定 `cli.bat`。不要同时重新构建小程序。

默认使用游客项目。开发工具若不再接受游客 AppID，先用本地授权的 AppID 完成正常构建，再在本次 PowerShell 中设 `$env:LY_WECHAT_USE_PROJECT_ID='1'`。若从已有联调包读取 AppID，可将同一进程的 `LY_WECHAT_REFERENCE_PROJECT` 设为该包所在目录的绝对路径。脚本只往临时副本写入 AppID。用 `python jianyun_server-master/verification/verify.py --only wechat` 核验本机 Java 联动与离线页面，或用 `--only walk` 仅查离线页面。结束后清掉该环境变量。只在 `target` 下的临时副本中重定向业务接口和媒体至本机 HTTPS、隔离存储和添加输入驱动，原发布包及其域名检查设置不变。不上传、不提审、不安装系统证书。

`--only ui` 同时重跑跨端流程、逐账号工作台和启动复测。`--only roles` 单独通过 H5 表单逐一登录 19 个账号，核对岗位名称、底栏、业务入口、插画和「我的岗位」，按账号保存实测画面。员工、会员、管理员、商家与查阅员再以 320 像素宽度核对工作卡片、间距和底栏。8 个审批账号分别从最新待办进入详情，点选常用意见，验证未提交时不会产生审批记录。正式审批的确认、版本及跨端回写另由业务联调测试核对。报告的「联调说明」可逐岗对照画面及入口。

### 原版回归与报告

旧 Python 服务测试需要独立的 Python 环境、`server/requirements.lock`、FFmpeg 和 FFprobe。在 PATH 不包含音视频工具时分别设置 `FFMPEG`、`FFPROBE` 为实际程序路径。旧 Web 需安装其自身依赖。完整运行如下。

```powershell
$qa = "jianyun_server-master\verification"
python -m venv "$qa\.venv-legacy"
$env:LY_LEGACY_PYTHON = (Resolve-Path "$qa\.venv-legacy\Scripts\python.exe").Path
& $env:LY_LEGACY_PYTHON -m pip install -r server\requirements.lock
npm ci --prefix web
python -u "$qa\verify.py" --wechat --legacy --endurance
python -u "$qa\report.py"
```

`--only legacy` 单独执行原版 Web、原生小程序合约和发布检查、Python 全套测试和 MySQL API 复测。Python 统计用例生成 20 万条临时订单，MySQL 复测与全套用例部分重复。各项结果保存在 `target/verification-results`，三组 k6 数据在 `target/k6-summary.json`、`target/k6-teams.json` 和 `target/k6-office.json`，截图在 `target/acceptance`。原始日志供本机排查。百人冲突测试的 `target/burst-results.json` 单独统计 600 个竞争请求，各轮的 `peak` 为客户端实测同时在途请求峰值，`window_ms` 为首末请求开始时差，`p95_ms` 含客户端连接及处理耗时。完整报告脚本检查 25 个阶段、55 张业务截图、19 张实际登录的手机工作台、联调窗口截图和每轮指标的时间对应关系，使用 Chrome 以 1440、390、320 三种宽度离线核对图片、筛选、放大和键盘浏览。可在本机生成 `澧沄臻品-新版骑手与移动办公验收.html`。本轮公网测试结果和限制见[联调与容量验收](../../deploy/liyun/联调与容量验收.md)。

### 单独试用模拟地图

直接打开 [离线骑行预览](../../澧沄臻品-骑手模拟地图.html)，选择武陵源或永定社区，点击「开始模拟」。这里复用配送页的地图和播放组件，只有两笔虚构的配送任务，关掉预览不会修改任何业务数据。也可以直接观看 [22 秒模拟导航实录](../../移动设计稿/骑手模拟导航.mp4)。离线文件可单独保存在本机。新版地图的可编辑矢量稿见 [配送路线](../../移动设计稿/04-配送路线.svg)，原云端草稿保留原状。

在项目总目录执行以下命令可重建预览及配对页面。使用 `--compare` 前须已有当前 H5 验收截图。

~~~powershell
node liyun-miniapp/scripts/map-preview.cjs
python jianyun_server-master/verification/design.py --compare
python jianyun_server-master/verification/design_check.py --compare
~~~

### 手机操作实录

在本机运行下方录制命令后，可打开 `澧沄臻品-19个账号手机实录.mp4`，也可在离线报告的「现场记录」中翻看 21 个章节，或在「联调说明」选择身份后点「播放本岗片段」。录像覆盖骑手模拟导航、签收与回单、纸质水票核销、员工出差申请、主管与财务审批、员工查结果、城市负责人常用意见、人事与采购复核、法务用章、风控及预算退回补件、部门概览、门店交接、调度派单、仓库清点、骑手排序出发、特产商家发货、渠道业绩与平台岗位管理。操作使用本机 H5、Java 和临时数据库，照片、签名、单据、定位及账号均为测试样本。视频为静音竖屏，1080 × 1920，25 帧/秒。MP4 内附 21 个中文章节，播放器支持章节时可直接选段。

需要重新录制时，请先另存并移走已有同名 MP4。脚本拒绝覆盖现有视频。需先完成前后端构建，安装 Chrome、Playwright、FFmpeg 和 FFprobe。使用下面两条命令重新录制并更新报告。

```powershell
$qa = "jianyun_server-master\verification"
python -u "$qa\record.py"
python -u "$qa\report.py"
```

录制脚本检查顾客下载到的回单、视频编码、帧数和时长，输出 `target/verification-results/role-tour-recording.json`。当视频和章节文件同时存在时，报告脚本核对 SHA-256，再把视频嵌入单个 HTML，在三种屏幕宽度下逐章检查播放、跳转与暂停。缺少任一文件时只生成图文报告。报告不包含登录密码或原始日志。

如本机微信开发者工具的服务端口未开启，运行 `python -u "$qa\report.py" --without-ide` 仅生成已验证部分的报告。两项微信模拟器检查标记为待测，不沿用旧版本数据。开启后可通过 `python -u "$qa\verify.py" --only wechat` 复测，再用默认的 `report.py` 核验完整结果。默认模式要求全部验证阶段通过。

`python -u "$qa\design.py" --compare` 读取本轮浏览器测试的十张对应截图，与设计稿并排展示。点「显示可点区域」可以顺着底栏、模拟身份和待办卡片预览下一屏。蓝色虚线只用来跳转，不提交订单或审批。窄屏下可用「设计稿」和「运行截图」切换。截图和可点区域只用于本地 HTML，复制和下载 SVG 时只包含设计元素。略去 `--compare` 可在没有测试记录的环境重建纯设计稿。

## 上线前的界限

- 测试 JAR 只含测试环境配置。项目原有生产配置仍含明文连接凭据。上线前请轮换并改为使用部署环境提供的凭据，不要将生产配置文件或包含它的 JAR 对外分发。
- 本次同时提供本机联调和 IP 网页预览。经营后台的 128 个模拟列表仍独立，新接入的 Web 功能集中在「移动协同」。离线入口继续保留。未配置 `SHOPRO_WORK_API` 时，微信包默认使用模拟数据。H5 可主动登录同站服务。
- 接入正式环境时在构建前指定 `SHOPRO_WORK_API` 为服务 HTTPS 地址，末尾含 `/mall-api`。更换实际 AppID，设置合法请求域名、来源白名单、网关、定位声明和扫码授权。先在测试环境用独立账号验证真实手机、弱网、定位、相机及权限拒绝场景。
- 本地使用测试支付。实际微信支付、支付宝支付、回调、退款与分账、外部物流和消息推送需各自环境验证。付款草稿不执行打款。本机并发结果只衡量本次软件及环境，不能据此推算全国生产容量。
