"""Payment channels: which run for real, which are simulated, and how they are shown.

* wechat        WeChat Pay v3 (integrations.py), real money once configured.
* alipay        Alipay open platform gateway (payments.py). With the default gateway
                (openapi-sandbox.dl.alipaydev.com) this is Alipay's own sandbox: real API
                calls and signatures, sandbox accounts, no real money.
* alipay_sim    Local Alipay simulation when no Alipay app is configured. No money moves.
* bankcard_sim  Simulated bank-card binding and payment (SMS code shown on screen).
                Real bank-card payment needs a licensed payment institution; see
                docs/支付宝与银行卡真实支付上线清单.md.

Simulated channels run only when MALL_ENV=development or MALL_SIMULATED_PAYMENTS=1.
"""
import os
from pathlib import Path

from . import auth

SIMULATED_PROVIDERS = ("alipay_sim", "bankcard_sim")
SANDBOX_GATEWAY = "https://openapi-sandbox.dl.alipaydev.com/gateway.do"
PROVIDER_NAMES = {
    "wechat": "微信支付", "sandbox": "模拟付款（测试）", "gift": "赠水兑换",
    "alipay": "支付宝", "alipay_sim": "支付宝（模拟）", "bankcard_sim": "银行卡（模拟）",
}


def simulation_enabled():
    return auth.development() or os.environ.get("MALL_SIMULATED_PAYMENTS") == "1"


def alipay_gateway():
    return os.environ.get("ALIPAY_GATEWAY", "").strip() or SANDBOX_GATEWAY


def alipay_sandbox_gateway():
    return "alipaydev.com" in alipay_gateway()


def alipay_configured():
    if os.environ.get("MALL_ENABLE_ALIPAY") != "1":
        return False
    names = ("ALIPAY_APP_ID", "ALIPAY_PRIVATE_KEY_FILE", "ALIPAY_PUBLIC_KEY_FILE")
    if not all(os.environ.get(name, "").strip() for name in names):
        return False
    return all(Path(os.environ[name]).is_file() for name in names[1:]) and alipay_gateway().startswith("https://")


def alipay_mode():
    """'gateway' (Alipay API, sandbox or production), 'simulated', or None (not offered)."""
    if alipay_configured():
        return "gateway"
    return "simulated" if simulation_enabled() else None


def bankcard_mode():
    return "simulated" if simulation_enabled() else None


def alipay_label():
    mode = alipay_mode()
    if mode == "gateway":
        return "支付宝（沙箱环境）" if alipay_sandbox_gateway() else "支付宝"
    return "支付宝（模拟）" if mode == "simulated" else "支付宝"


def methods(wechat_ready):
    """Payment methods offered to customers, in display order."""
    output = []
    if wechat_ready:
        output.append({"id": "wechat", "name": "微信支付", "mode": "real"})
    if alipay_mode():
        output.append({"id": "alipay", "name": alipay_label(), "mode": alipay_mode(),
                       "sandbox": alipay_mode() == "simulated" or alipay_sandbox_gateway()})
    if bankcard_mode():
        output.append({"id": "bankcard", "name": "银行卡（模拟）", "mode": "simulated", "sandbox": True})
    return output
