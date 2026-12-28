# 澧沄臻品 Android

首页位于 `pages/liyun-shop/home.vue`，订水、商城、水票共享 `pages/liyun-work/customer.vue` 和后端订单。小程序、H5、Android 使用同一份 uni-app 源代码，分别构建。

## 两种交付物

- **本地体验 APK** 的包名为 `ltd.liyunzp.mall.preview`，使用本地调试签名。它用 Android WebView 打开 APK 内置的页面，顶部标明离线体验，无联网权限，无真实支付 SDK。演示数据保留在当前设备，卸载会清掉这些数据。请用虚构信息体验。建议使用 Android 8.0 或更新版本及已更新的系统 WebView。
- **正式 Android 工程** 使用 uni-app 的 App-Plus 运行时和原生 Payment 模块。计划包名为 `ltd.liyunzp.mall`，首次发布版本为 1.0.0。包名尚未在第三方平台登记。正式注册、企业签名、打包发布和真机支付验收均单独进行。不要使用体验包的签名或包名登记应用。

## 本地构建

在本目录使用 Node.js 24 和 npm。全新环境先执行 `npm ci`。

| 命令 | 用途 |
| --- | --- |
| `npm test` | 前端业务、App 收银和本地状态测试 |
| `npm run build:app` | 生成 `dist/android-app` 离线 uni-app 工程，关闭 Payment，检查页面注册和无浏览器环境的初始渲染 |
| `npm run test:app` | 在 `dist/android-fixture` 使用合成应用标识和保留域名编译 Payment 双通道，检查初始渲染。此目录只供测试 |
| `npm run build:apk:preview` | 在 `dist/android-review` 生成并验证独立的 `Liyun-Android-Preview.apk` |
| `python android-preview/verify.py` | 用 Playwright 和 Chrome 读取 APK 内置资源，检查 320、360、412 和 480 四档宽度的底栏、10 个视频、商品搜索、购物车、收货地址、订水取消重试、两种模拟付款和订单保留 |
| `python android-preview/verify.py --preview` | 在临时 Chrome 窗口中操作 APK 内置页面，关闭窗口清除本次体验数据。可用 `--check-preview` 无界面验证启动和钱包选项 |
| `npm run build:app:release` | 读取下方四个公开配置生成 `dist/android-release-project` 并编译 App-Plus。需另行用企业证书打包 APK |

体验包构建依赖 Python 3、JDK 17、Android SDK platform 35 和 build-tools 35.0.0，设置 `JAVA_HOME` 与 `ANDROID_HOME`。调试签名保存在当前用户本地应用数据目录的 `LiyunPreview` 下，仅用于离线体验。构建会重建对应的生成目录。不要把签名文件或需要保留的改动放进 dist。

体验包构建通过独立编译条件 `LIYUN_ANDROID_REVIEW` 保留两种模拟支付。普通 H5 只提供支付宝，微信小程序只提供微信支付。上述电脑预览不运行 Android 系统、外层 Activity 或支付 SDK，不能据此确认安装、前后台切换、系统返回、相机权限或真实支付。

## 正式双支付配置

1. 企业先确定正式包名和发布证书。登记 [DCloud 应用](https://dev.dcloud.net.cn/) 并取得 `LIYUN_DCLOUD_APP_ID`。本地集成 DCloud 离线 SDK 时还要申请匹配包名的 [AppKey](https://nativesupport.dcloud.net.cn/AppDocs/)。
2. 在[微信开放平台](https://open.weixin.qq.com/)注册移动应用，提交正式包名和发布签名。将该移动应用与商户号绑定，申请 [APP 支付权限](https://pay.wechatpay.cn/doc/v3/merchant/4013070174)。移动应用的 ID 对应 `SHOPRO_ANDROID_WX_APP_ID`，必须与服务端 `WECHATPAY_ANDROID_APP_ID` 一致，且区别于微信小程序 ID。
3. 在[支付宝开放平台](https://open.alipay.com/)以实际经营主体登记应用并签约 [App 支付](https://aipay.alipay.com/article/3318)。`SHOPRO_ANDROID_ALIPAY_APP_ID` 与服务端 `MALL_ALIPAY_ANDROID_APP_ID` 和该自营账号的 `ALIPAY_APP_ID` 一致。已签的支付宝小程序支付不能自行代替该产品。已有网页应用 ID 不匹配时先核对签约主体与授权，禁止直接覆盖已有应用。
4. `SHOPRO_WORK_API` 指向可收单且允许通知的 HTTPS 业务服务，路径以 `/mall-api` 结尾。只读预览站不可用。以上四个公开变量由构建进程提供，商户证书、支付私钥和 APIv3 密钥只配置在服务器受控环境。
5. 正式打包时在 HBuilderX 指定正式包名和自有签名，核对 Android 微信与支付宝模块、隐私政策链接、用户同意流程、权限清单和各渠道上架材料。上线前复核 APK 包名、版本及签名。当前无签约产品通过验收的记录。

## 服务端核对

Java 项目位于 `../jianyun_server-master`。继续沿用原有网关验签配置、生产配置、订单规则确认和 HTTPS 通知地址。App 通道默认关闭，前端按每笔订单从 `/payments/methods` 读取服务端允许的渠道。后台按订单归属校验 `MALL_DIRECT_MERCHANT_IDS`，不可把独立入驻商家的货款划给平台。

- 微信直连需 `MALL_ENABLE_WECHAT_PAY=1`、`WECHATPAY_MODE=direct`、专用移动应用 ID，且 `WECHATPAY_CHANNELS` 包含 `app`。保留原 `WECHATPAY_APP_ID` 和小程序设置。当前 App 通道只覆盖自营直连、未启用自动分账的订单，已启用分账的业务需单独对接，不能为显示按钮而关闭既有分账。
- 支付宝需 `MALL_ENABLE_ALIPAY=1`、`MALL_ENABLE_ALIPAY_APP=1`，且 `ALIPAY_CHANNELS` 包含 `app`。仅展示服务端已授权、应用 ID 匹配且客户端具备支付能力的渠道。
- 手机返回成功、取消或超时时均查单。微信或支付宝的异步通知必须经服务端校验后入账。接入真机后分别验证两种支付的付款、取消、重复通知、断网恢复、对账和经授权的退款。不得把本地合成测试当作实际交易或容量证明。

在服务端目录执行 `mvn -Ptest package` 和 `python verification/android_payments.py`。后者依赖现有本地验收环境，使用临时 MySQL、测试密钥和模拟微信网关，检查商城、订水、水票共六种组合。测试期间无真实交易。
