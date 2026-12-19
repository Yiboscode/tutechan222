# 澧沄臻品 | 宝塔预览站运维说明

## R8 预览更新

2026-12-20 构建的 1220-r8 预览包使用测试配置。付款、物流及分账保留模拟模式。公网保持只读，预览库、新版网页与生产发布分开管理。

用测试 JAR 和已构建的 H5、管理端生成完整预览包。UI 输出路径和三个 ZIP 文件路径都应使用本次发布的独立目录。以下命令从仓库根目录运行。

~~~powershell
python tools/ui1216/build_preview.py --origin https://liyunzp.ltd --output ../stage-r8/ui
python deploy/liyun/package.py jianyun_server-master/target/mall-backend-1.0.0.jar ../stage-r8/preview-r8.zip --ui ../stage-r8/ui
python deploy/liyun/web_bundle.py ../stage-r8/preview-r8.zip ../stage-r8/ly-web-1220-r8.zip --web-revision ly-web-1220-r8
python deploy/liyun/runtime_bundle.py ../stage-r8/preview-r8.zip ../stage-r8/ly-run-1220-r8.zip --web-revision ly-web-1220-r8
~~~

- 两个分包使用相同的网页目录名。旧版参数仍默认指向 ly-web-1219。保留完整包供复验，在非公开目录核对分包摘要，按版本并排放置于 /www/liyun-1215。保留原图册 public/view 和前一版不重名的哈希资源，检查图册入口及图片。
- 核对现有预览库标记，备份并验证可恢复性，保留应用编排、站点配置、旧版目录与数据卷。005 增加商家入驻和操作记录表。仅更新对应的应用编排，复用原数据库、消息队列、搜索服务、媒体和独立网络。
- 确认 prepare 正常退出、API 与 Web 健康，核对实际挂载的 service.jar 摘要。外层 Nginx 站点 root 需与编排同步改为 /www/liyun-1215/ly-web-1220-r8/public，保留原证书、ACME 和反向代理，测试配置后重载。核对三个入口、对应脚本、图册、健康检查、搜索结果和消息积压。
- 如需回退，恢复上一份应用编排和站点配置，重建旧版本应用并核对访问结果。保留新增表和现有数据，避免静态资源回退影响业务记录。

同一份源代码重新打包可能因构建时间改变归档摘要。verify_release.py 只运行清单中已经核对过的归档。

**2026-12-19 · 1219-r7**　[联调与容量验收](联调与容量验收.md)记录当前域名、运行包、恢复步骤和限制。以下 12 月 15 日的路径、命令及测试数字仅用于回查。

> 历史部署记录中的示例地址已做替换。新版验收文档中的 HTTPS 链接指向客户预览站。

## 12 月 15 日部署记录（历史）

当时由宝塔面板管理，使用 IP 和 HTTP 提供模拟数据预览。12 月 19 日已切换到 HTTPS。界面沿用「澧沄臻品」，宝塔项目备注与监控标题沿用「澧沄珍品」。正式对外发布前请按最终品牌名称统一。

12 月 15 日 08:26 通过宝塔更新了商家入驻表单。更新前，快速输入登记号后立刻提交可能少保存最后 1 至 2 位。更新后，公网实测 20 次提交均完整。另在三种屏宽上检查了 7、8、24 位登记号，前者保留草稿并提示校验失败，其余均可保存并回查。网页已更新，旧标签请保存未提交的内容后刷新。

## 1. 使用和验收

| 入口 | 体验内容 |
|---|---|
| [首页](http://192.0.2.10/) | 手机上打开原订水首页。电脑宽屏可切换手机页面，右侧查找服务器中的样品。 |
| [土特产商城](http://192.0.2.10/pages/liyun-shop/flow/specialties) | 土特产列表、商品详情、购物车及模拟下单 |
| [商家入驻](http://192.0.2.10/pages/liyun-water/workbench?tab=merchant) | 模拟申请、复核、驳回及补交 |
| [骑手接单](http://192.0.2.10/pages/liyun-work/index?go=rider) · [移动审批](http://192.0.2.10/pages/liyun-work/index?go=approval) | 用对应模拟身份进入配送和审批 |
| [移动岗位工作台](http://192.0.2.10/pages/liyun-work/index) | 切换部门负责人、骑手等岗位，查看审批、配送路线和水票业务 |
| [管理后台](http://192.0.2.10/mall/) · [移动协同](http://192.0.2.10/mall/#/work) | 在电脑查看管理模块、图片、附件和内嵌岗位页面 |
| [纸质水票批次印发](http://192.0.2.10/mall/#/workspace/water-paper-batches) · [柜台查验与一次核销](http://192.0.2.10/mall/#/workspace/water-redemption-counter) | 验收时两页各显示 100 条前端模拟记录 |
| [接口健康](http://192.0.2.10/mall-api/health) | 正常应返回 data.status 为 ok。还需确认首页搜“莓茶”有 10 件、详情图可显示。 |

### 本次可用范围

- 公网桌面搜索通过 Spring Boot 查询独立的模拟商品库，有 100 件不同的土特产，另有 1 种水品。搜索“莓茶”“毛尖”“蜂蜜”各命中 10 件。100 件土特产共用两张不同的样图，茶叶、蜂蜜各 50 件。
- 公网接口只允许读取健康状态、城市、类目、商品和样例媒体。管理端、移动端大部分操作使用浏览器模拟数据。角色切换用于看界面，未开放生产账号登录、跨设备业务写入或真实收款、分账、发货、核销。真实个人资料、合同、凭据和收款信息均不应录入。请使用样例文件。
- 37 条手机路由中有 34 页能按身份操作。岗位与预算、联网商城与订水、联网经营工作台 3 页在公网只显示联调提示，联网操作在本机隔离验证。后台 128 页各有 100 条模拟记录。
- 已有 Chrome 可以直接打开 HTTP 页面。全新无头 Chrome 158 的三次访问均出现先尝试 HTTPS 再中断的现象。证书尚未部署。不得据此承诺所有终端可用。
- 微信小程序包已在本地编译，扫码打开的是 H5 网页。未向微信提交、发布小程序。本次不改备案、DNS、正式证书、旧数据库或有效账号。
- 本次服务器操作通过宝塔网页完成，无需在服务器额外创建 Java、Node 或 HTML 项目。Node 用于本机构建。管理站与商城由同一个站点入口分发。

## 2. 从宝塔管理

在[网站 → 反向代理](http://192.0.2.10:8888/site/nginx)管理项目 `192.0.2.10`。备注为「澧沄珍品商城与管理后台（模拟数据）」。宿主机 Nginx 1.30.8 把请求转给 `http://127.0.0.1:18820`，发送域名为 `$http_host`。站点根路径是 H5，`/mall/` 是管理后台。不要再让第二个站点抢占同一 IP 入口。

在[Docker → 容器编排](http://192.0.2.10:8888/docker/orchestration)管理三组服务。在[容器列表](http://192.0.2.10:8888/docker/containers)查看状态、资源和日志。验收时三组都在运行，共七个常驻容器。首次创建或完整恢复时按下面顺序启动，计划停服时反序停止。日常更新网页无需操作数据库。

| 顺序及编排 | 模板 | 常驻容器与职责 |
|---|---|---|
| 1 · `liyunbase1215` | `infra.compose.yaml` | `liyun-db-1215` MySQL 8.4.8，`liyun-rabbit-1215` RabbitMQ 4.2.5，`liyun-es-1215` Elasticsearch 8.19.14 |
| 2 · `liyunapp1215` | `app.compose.yaml` | `liyun-api-1215` Java 17 / Spring Boot 3.3.5，`liyun-web-1215` Nginx 1.30 |
| 3 · `liyunwatch1215` | `monitor.compose.yaml` | `liyun-prom-1215` Prometheus 3.5.1，`liyun-grafana-1215` Grafana 12.3.5 |

服务器目录为 `/www/liyun-1215`。目录第一层应能看到 `SHA256SUMS`、`service.jar`、三个编排文件、`nginx.conf`、`pictures/`、`public/` 和 `monitor/`。上传包自带顶层目录，避免二次嵌套。仅 `public/` 作为静态文件根目录。项目采用只读挂载，上传压缩包和私有文件放在公开目录外。

- 业务内部网络为 `liyun-internal-1215`。新建 MySQL 为独立容器，库名 `liyun_preview_1215`，数据卷 `liyun-db-1215`。不复用宿主机 MySQL。宝塔“数据库”原有列表不会自动增加这个容器库。
- 业务数据库、消息、索引、媒体与监控数据分别持久化。私有配置由服务器初始化并保存在专用数据卷。**保留所有命名卷**，尤其是名称带 `private` 的卷。部署 ZIP 只有程序、静态资源和编排配置，不包含现存数据卷及服务凭据。勿将数据卷或运维记录作为客户材料分享。
- 首次部署时，`prepare`、`search-user`、`check` 是一次性任务。任务成功退出并核对日志后，已在面板移除其已退出容器，编排模板仍保留这些步骤。重新部署后若列表显示“已停止”，先区分一次性任务与常驻容器。退出码非零时应先排查原因。
- 本次预览服务器为 4 核、约 7.4 GB 内存、系统盘约 179.9 GB。验收时资源面板曾显示约 3.0 GB 内存占用、16.7 GB 磁盘占用。单机、单实例，无高可用副本。此读数不能证明全国业务的峰值承载能力。

## 3. 业务服务与监控

- RabbitMQ 用于订单、支付结果、分账等事件，业务事务同时记录待发送事件。消费侧按事件去重。分账和物流走模拟模式。当前选用 RabbitMQ，无需再启动 RocketMQ。
- Elasticsearch 使用 `liyun-goods-v1` 索引搜索公开商品，数据变化后刷新索引。索引未就绪时回退到 MySQL。价格和库存仍以 MySQL 为准。
- Spring Boot 模块化单体集成 Flowable 7.1.0。七类审批可配置流程，变更只对新申请生效。旧申请、退回重提沿用原审批链。HTTP 预览不对外开放真实流程配置写入。
- Spring Cloud Alibaba Sentinel 已接入商品关键词搜索，默认每秒 80 次。该值是应用限流配置。Nacos 服务发现通过 Maven 的 `discovery` 配置可选编译，当前未运行 Nacos，未拆分微服务。
- Prometheus 留存时间上限 7 天，容量上限 1500 MB。Grafana 的「澧沄珍品 · 服务运行概览」含 14 个面板。Prometheus 已加载 8 条规则，覆盖服务离线、模拟流程未就绪、搜索回退、消息积压、人工复核、维护延迟、请求错误及堆内存。当前仅内部评估，未配置微信、短信、邮件等外发通知。
- Grafana 的 `127.0.0.1:13000` 指服务器本机。它没有公网入口。Prometheus 和应用指标接口也只在内部网络使用。需要远程看板时再配置具有独立认证的受控访问方式。

### 日常检查和故障定位

1. 先看宝塔反向代理、三组编排与七个常驻容器。遇到 502，先核对反向代理目标和 Web 容器，再看 API 与数据库日志。不要把临时故障当作需要清空数据卷的理由。
2. 应用初始化应看到 `Deployment files verified`、`Isolated preview data ready`。首次检查需要等待搜索索引和消息消费完成。验收时业务日志为 `goodsHits=10 messages=3 mockSharing=true flowable=true`，对应一笔模拟订单的三条事件、一笔模拟分账及一条已完成的审批。
3. 如果搜索有结果但监控提示回退，检查搜索容器、索引刷新及磁盘占用。积压告警时先核对队列和消费日志。分账需人工复核时，先核对订单与流水，避免重复处理。
4. 完整部署后的监控检查任务应成功退出，确认 Grafana 健康、规则已加载、Prometheus 能读取业务自检结果，两个网页入口与接口均可访问。状态异常时保留失败日志，修复对应组件后再重查。

## 4. 旧版本和数据

升级前请备份旧程序、站点配置及数据库并验证可恢复性。旧环境的归档位置和运维记录由部署方单独保管。

## 5. 发布、复查与回退

完整程序恢复包为 `liyun-1215-r5.zip`，大小 70,790,147 字节。SHA-256 为

```text
d8a8ca960e44cc4ebad1d4c991854dd8400f18cfffaabfeae6a700498cc57846
```

该包整合原 r4 和本次入驻修复。宝塔先将 72 个新静态资源解压至原站并从公网对比哈希，再切换手机网页入口和校验清单。72 个上一版静态文件仍在，可供旧页面加载。与 r4 相比，61 个后台与桌面文件以及 13 个服务与配置文件内容相同。程序包仅供内部保管，不要放进静态网站根目录。后续重装只使用对应的完整包。服务器 `/www` 下旧版上传 ZIP 及增量 ZIP 不作为完整包使用。

1. 更新前保留现有版本和编排设置。若涉及数据库变更，先完成独立的存储备份与隔离恢复验证。新库、队列、媒体和私有卷不包含在 ZIP 中。
2. 用宝塔文件管理上传到非公开目录。先解压到临时目录，校对校验清单、目录层级和包版本。需要整体替换时，在维护窗口停用本次 IP 入口并停应用编排，保留原目录副本。将已核准的版本放在 `/www/liyun-1215`，由编排重新挂载文件。全新安装时在宝塔 Docker 编排按第 2 节顺序导入模板。
3. 正常运行的基础服务可继续沿用。更新 JAR 或 Nginx 文件时需重建受影响的容器以重新挂载，保留命名卷。仅更换静态目录内的文件可通过 `ui_delta.py` 确认服务与配置未变，先准备哈希资源，最后替换入口和清单。
4. 内部检查通过后启用 IP 反代，逐项验证健康、首页、管理后台及搜索结果。如果新版本失败，停用 IP 入口，恢复上一个可用的应用目录和匹配的编排，核对数据兼容性后再启动。不要回滚数据库卷来处理页面故障。
5. 如要恢复旧业务，先隔离验证旧库、原配置与对应后端版本。原站存在 8801 和 8802 两套历史配置，需确定实际使用的版本，不能把两套规则一起恢复。此次没有执行旧业务恢复或域名切换。

### 本机联调

双击项目根目录的 `启动本机联调.cmd`，使用窗口当次生成的临时账号信息。管理员可在「移动协同 → 审批流程」调整加签顺序，发布只对临时库的新申请生效。已通过提交、接口回读和刷新页面三项验证。结束时临时库随进程清理。本机测试 JAR 已与交付包同步，

在微信开发者工具中可直接导入 `liyun-miniapp/dist/build/mp-weixin`，当前为游客模式的离线模拟包。包结构核对通过，共 37 个页面、57 个引用组件、627 个文件。构建器保留 48 条循环分块提示。本次微信开发者工具命令行调用不可用，界面未能进入项目。没有完成真机或平台发布验收。

### 本机复验

从本机项目根目录执行下列命令。公网网页采用独立浏览器环境，模拟操作只保存在临时浏览器。需要 Python 3.11 或更高版本、项目 verification/requirements.txt 所列依赖、Playwright 的 Chromium、Chrome、Pillow、PyMuPDF、支持当前项目的 Node、Java 17、MySQL 和 k6。最后一项从已核验的程序包提取服务，数据库和负载都在 127.0.0.1，不向公网发压力请求。

```powershell
$archive = 'output/20261215-宝塔交付-r5/liyun-1215-r5.zip'
$mini = 'output/20261215-宝塔交付-r5/liyun-mp-weixin-1215-r5.zip'
$run = Join-Path $env:TEMP ("liyun-r5-" + (Get-Date -Format yyyyMMddHHmmss))
New-Item -ItemType Directory -Path $run -ErrorAction Stop
Get-FileHash -LiteralPath $archive -Algorithm SHA256
python deploy/liyun/check_public.py $archive --full --record "$run/public.json"
python deploy/liyun/verify_media.py $archive $mini --record "$run/media.json"
python deploy/liyun/client_smoke.py $archive --public-ip --record "$run/desktop.json"
python deploy/liyun/verify_pages.py $archive --public-ip --all-records --record "$run/web.json"
python deploy/liyun/verify_lists_ip.py --record "$run/lists.json"
python deploy/liyun/verify_catalog_ip.py $archive --record "$run/catalog.json"
python deploy/liyun/verify_ip_routes.py $archive --record "$run/routes.json"
python deploy/liyun/verify_mobile.py $archive --public-ip --channel wechat --record "$run/wechat.json"
python deploy/liyun/verify_mobile.py $archive --public-ip --channel alipay --record "$run/alipay.json"
python deploy/liyun/verify_public_roles.py --record "$run/roles.json"
python deploy/liyun/verify_work_ip.py --record "$run/work.json"
python deploy/liyun/verify_promotions_ip.py --record "$run/promotion.json"
python deploy/liyun/verify_ticket_ip.py --record "$run/tickets.json"
python deploy/liyun/verify_community_ip.py --record "$run/water.json"
python deploy/liyun/verify_merchant_ip.py --record "$run/merchant.json"
python deploy/liyun/check_merchant_timing.py --repeats 10 --record "$run/submit.json"
python deploy/liyun/verify_merchant_form.py $archive --public-ip --record "$run/inputs.json"
python deploy/liyun/verify_release.py $archive --record "$run/backend"
```

- `package.py` 从两个编译后的网页客户端与独立测试 JAR 组装 ZIP。它拒绝包含正式环境配置的 JAR，检查容器端口绑定和文件清单。不要用正式业务配置替换预览参数。
- 公网两次完整核对均通过，覆盖 4 个入口、100 个不同商品、3 组关键词、355 个静态文件的 SHA-256，含 33 个 PDF。该结果针对发布清单内文件。33 个 PDF 内容散列各不相同，已在本机逐页渲染并核对为非空页面，同时验证了 158 个位图文件及 6 个 SVG。
- 本机临时库已验证错误库名、同名非空无标记库都会被拒绝且原表和记录保留，重启不重复生成数据，断开队列时保留三条待处理事件，搜索不可用时回退，关键词限流窗口结束后恢复。审批并发保存、提交中流程版本和退回重提均复验通过。
- 压力测试在本机隔离环境完成，未对公网施压。启用 Flowable 的三组 k6 场景结果见同批次复测报告「并发联调」页，原始数据按更新前后分目录保存。上线容量需按真实数据量、网络、峰值、持续时间和外部服务重新评估。

## 6. 从预览到正式运营

1. 先统一品牌、核验备案及域名归属，再部署 HTTPS、设置正式来源与回调，核对小程序合法域名。
2. 使用单独的正式构建、库和账号，关闭模拟数据初始化。按业务逐项联调登录、角色权限、审批、订单、核销和附件。未完成旧库恢复校验前不要启用数据迁移。
3. 微信支付和支付宝分别配置正式商户参数与回调，核对退款、分账及对账，完成授权范围内的交易验收。当前预览没有真实支付。
4. 为正式环境设置独立的备份与恢复演练、监控通知接收人及故障处置流程。按新旧系统依赖关系轮换曾明文共享的管理凭据，轮换后单独验证业务连接。当前未修改这些凭据。
5. 在预发布环境验证真实多设备协同、并发和回退，再决定最终切换和小程序发布时点。

