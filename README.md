# 澧沄臻品

社区订水、土特产商城与企业协同系统。当前项目包含小程序与 H5、运营管理后台、Java 服务、数据库建表脚本、部署配置和测试。预览场景使用模拟数据，支付、分账与核销结果不能作为真实交易凭证。

## 2026-12-20 R8 本地修复版

本目录在 R7 源码基础上修正交易、配送、票务和对账，增加跨端商家入驻与售后流程。下方的公网链接仍指向历史预览站，本次本地变更没有发布到该站点。

- [商家入驻、退款与履约口径](jianyun_server-master/docs/R8业务复测.md) 和 [数据库变更顺序](jianyun_server-master/db/README.md)
- [真实 Elasticsearch 节点与两万会话测试](jianyun_server-master/verification/R8-搜索与在线验收.md)
- [端到端测试](jianyun_server-master/verification/README.md)，包括手机、后台、纸票与电子票

单独部署前需复核环境和外部渠道配置。联调 JAR 只适用于隔离测试。两万个会话的结果与并发交易能力、同时登录能力要分开验收。

## 2026-12-19 客户预览版

[手机预览](https://liyunzp.ltd/) · [电脑导航](https://liyunzp.ltd/ui/) · [管理端](https://liyunzp.ltd/mall/) · [交互图册](https://liyunzp.ltd/view/) · [已测范围与上线限制](deploy/liyun/联调与容量验收.md)

**只用模拟资料体验。** 公网开放样例读取和本机交互，真实收付款、商户结算和快递履约仍关闭。支付宝、微信支付的协议回归使用本地测试数据，尚未完成官方联调。高并发审批有未达标批次，压测数字不能用作全国容量承诺。

## 项目目录

| 路径 | 内容 |
| --- | --- |
| [liyun-miniapp](liyun-miniapp/) | uni-app、Vue 3，包含商城、订水、水票、推广、商家、骑手和移动审批 |
| [liyun-admin-web](liyun-admin-web/) | Vue 3、TypeScript、Element Plus 管理端和模拟附件 |
| [jianyun_server-master](jianyun_server-master/) | Java 17、Spring Boot、MySQL、Redis，含 [数据库脚本](jianyun_server-master/db/) 和 [验证工具](jianyun_server-master/verification/) |
| [deploy/liyun](deploy/liyun/) | Docker Compose、Nginx、监控、打包和验收脚本 |
| [tools/ui1216](tools/ui1216/) | 移动端预览、桌面导航、截图和交互图册生成工具 |
| [移动设计稿](移动设计稿/) | 骑手、模拟地图和移动审批设计 |
| [server](server/) · [web](web/) · [miniprogram](miniprogram/) | 保留的旧版 Python 服务、React 前端与微信原生小程序 |

## 构建当前版本

以下 PowerShell 命令从仓库根目录执行。验证环境使用 JDK 17、Maven 3.8、Node.js 24、npm、pnpm 和 Python 3.12。

```powershell
mvn -f jianyun_server-master/pom.xml -Ptest clean package

pnpm --dir liyun-admin-web install --frozen-lockfile
pnpm --dir liyun-admin-web test
pnpm --dir liyun-admin-web build

if (!(Test-Path liyun-miniapp/.env)) { Copy-Item liyun-miniapp/.env.example liyun-miniapp/.env }
npm ci --prefix liyun-miniapp
npm test --prefix liyun-miniapp
npm run build:h5 --prefix liyun-miniapp
npm run build:mp-weixin --prefix liyun-miniapp
```

生成的测试服务位于 `jianyun_server-master/target`。管理端、H5 和微信小程序产物分别位于 `liyun-admin-web/dist`、`liyun-miniapp/dist/build/h5` 和 `liyun-miniapp/dist/build/mp-weixin`。

微信正式构建只在本机通过 `LIYUN_WX_APPID` 或本地旧项目的 `miniprogram/project.config.json` 取 AppID。两者均未设置时输出游客包，用于构建检查。不要把真实 AppID、商户配置和私钥写入仓库。微信端的公开图片、视频使用已配置的 HTTPS 主机，迁移到自有环境时需同步静态资源与合法域名。

本机联调需要可用的 MySQL 8 服务端程序及验证依赖。按[联调手册](jianyun_server-master/verification/README.md)准备好环境后，运行 [启动本机联调.cmd](启动本机联调.cmd)。脚本使用临时数据库，登录信息由本次运行生成。

## 预览与部署

- 只体验模拟页面时，按[预览工具说明](tools/ui1216/README.md)构建 H5，支持手机打开和电脑切换入口。
- 服务端的生产配置通过环境变量或外部文件提供，详见[运行配置](jianyun_server-master/docs/运行配置.md)。上线前请设置自己的生产库、Redis、应用标识、地图及支付配置，并按[支付接入说明](jianyun_server-master/docs/支付接入与商户配置.md)完成联调。
- [宝塔部署说明](deploy/liyun/README.md)保留预览部署方式。文档中的示例地址（如 `192.0.2.10`）需要替换成实际地址。历史验收记录只代表对应版本的测试结果。
- 源码快照保留依赖锁文件、测试、示例数据和上游许可文件。生产凭据、真实数据库、私钥证书、个人开发配置和生成的交付包不随仓库分发。
