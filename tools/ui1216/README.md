# H5 模拟预览与交互截图

从仓库根目录运行，需要 Node.js 24、npm 和 Python 3.12。工具会在临时目录构建使用 hash 路由的手机预览，原项目继续使用 history 路由。

```powershell
python -m pip install -r tools/ui1216/requirements.txt
python tools/ui1216/build_preview.py
python tools/ui1216/serve.py output/preview/public 18618
```

打开 [手机预览和电脑导航](http://127.0.0.1:18618/ui/)。默认二维码只能在本机打开。二维码目标仅支持本机默认地址和已登记站点。部署已登记站点时通过 `--origin https://liyunzp.ltd` 指定地址，并将 `output/preview/public` 的内容部署到站点根目录。图册入口在生成图册后可用。

## 交互图册

先按根目录说明构建常规 H5。要批量复测，安装下述 Chromium 后运行 `python tools/ui1216/check_all.py`。脚本会准备本地临时服务，并在全部场景检查成功后生成图册。要单独录制某个场景，请使用下面的流程。在另一个终端启动带 history 回退的本地服务。

```powershell
python tools/ui1216/serve.py liyun-miniapp/dist/build/h5 18616
```

只使用模拟资料。选择需要的场景执行，图册按实际生成的截图汇总，生成目录不加入 Git。

```powershell
python -m playwright install chromium
python tools/ui1216/community.py
python tools/ui1216/gallery.py
```

刷新[图册](http://127.0.0.1:18618/view/)即可查看。其他场景包括 `shop.py`、`tickets.py`、`issue.py`、`merchant.py`、`business.py`、`account.py`、`work.py`、`extra.py`、`buyer.py` 和 `ecom.py`。页面文案或交互变化后需同步调整自动化步骤。
