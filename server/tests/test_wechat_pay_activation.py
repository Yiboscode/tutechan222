"""Real provider configuration requires an explicit deployment opt-in."""

import pytest
from starlette.exceptions import HTTPException

from server import integrations


@pytest.fixture
def merchant_config(monkeypatch, tmp_path):
    private = tmp_path / "test-merchant.pem"
    public = tmp_path / "test-platform.pem"
    private.touch()
    public.touch()
    settings = {
        "WECHATPAY_MCH_ID": "synthetic-merchant",
        "WECHATPAY_APP_ID": "synthetic-app",
        "WECHATPAY_MERCHANT_SERIAL": "test-serial",
        "WECHATPAY_PRIVATE_KEY_FILE": str(private),
        "WECHATPAY_API_V3_KEY": "0" * 32,
        "WECHATPAY_PLATFORM_PUBLIC_KEY_FILE": str(public),
        "WECHATPAY_PLATFORM_KEY_ID": "test-key-id",
        "MALL_PUBLIC_BASE_URL": "https://mall.example.invalid",
        "MALL_ENV": "development",
    }
    for key, value in settings.items():
        monkeypatch.setenv(key, value)


@pytest.mark.parametrize("flag", (None, "0", "true"))
def test_real_provider_is_off_without_exact_opt_in(merchant_config, monkeypatch, flag):
    if flag is None:
        monkeypatch.delenv("MALL_ENABLE_WECHAT_PAY", raising=False)
    else:
        monkeypatch.setenv("MALL_ENABLE_WECHAT_PAY", flag)
    capabilities = integrations.capabilities({"rules_confirmed": True})
    assert capabilities["sandbox"] is True
    assert capabilities["payments"] is False
    assert capabilities["payment_configured"] is False
    with pytest.raises(HTTPException) as error:
        integrations.WechatPay()
    assert error.value.status_code == 503
    assert error.value.detail["code"] == "PAYMENT_NOT_CONFIGURED"


def test_opt_in_still_requires_credentials_and_confirmed_rules(merchant_config, monkeypatch):
    monkeypatch.setenv("MALL_ENABLE_WECHAT_PAY", "1")
    assert integrations.configured() is True
    assert integrations.capabilities({"rules_confirmed": False})["payments"] is False
    assert integrations.capabilities({"rules_confirmed": True})["payments"] is True
    monkeypatch.delenv("WECHATPAY_MCH_ID")
    assert integrations.configured() is False
    assert integrations.capabilities({"rules_confirmed": True})["payments"] is False
