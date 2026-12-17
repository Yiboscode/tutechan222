"""D11 regression: store order listing must not expose customer contact details.

Stores only get fulfillment-necessary fields for their community delivery
orders; the phone is masked exactly like /store/customers.
"""
import uuid

import pytest
from fastapi.testclient import TestClient

from server.main import create_app
from server.seed import seed

PASSWORD = "Test-password-2026"
PREFIX = "/mall-api"


@pytest.fixture
def mall(tmp_path, monkeypatch):
    monkeypatch.setenv("MALL_ENV", "development")
    monkeypatch.setenv("MALL_DB", str(tmp_path / "d11.sqlite3"))
    monkeypatch.setenv("MALL_MEDIA_ROOT", str(tmp_path / "media"))
    monkeypatch.setenv("MALL_SEED_PASSWORD", PASSWORD)
    seeded = seed()
    with TestClient(create_app()) as client:
        headers = {}
        for account in seeded["accounts"]:
            response = client.post(PREFIX + "/auth/login",
                                   json={"username": account["username"], "password": PASSWORD, "client": "bearer"})
            assert response.status_code == 200, response.text
            headers[account["username"]] = {"Authorization": "Bearer " + response.json()["data"]["token"]}
        yield client, seeded, headers


def test_store_orders_mask_customer_phone(mall):
    client, seeded, headers = mall
    # Create a water order by demo_user at the seed address (store-bound community).
    created = client.post(PREFIX + "/water/orders", headers=headers["demo_user"], json={
        "product_id": seeded["water_product_id"] if "water_product_id" in seeded else seeded["product_ids"][2],
        "quantity": 1,
        "address_id": seeded["customer_address_id"],
        "idempotency_key": str(uuid.uuid4())})
    assert created.status_code == 200, created.text
    order_id = created.json()["data"]["orders"][0]["id"]
    client.post(PREFIX + f"/orders/{order_id}/sandbox-pay", headers=headers["demo_user"])

    listing = client.get(PREFIX + "/store/orders", headers=headers["demo_store"])
    assert listing.status_code == 200, listing.text
    items = listing.json()["data"]["items"]
    assert items, "store should see its community order"
    address = items[0]["address"]
    assert "phone" not in address, "raw phone must not be exposed to store accounts"
    assert "phone_masked" in address and "****" in address["phone_masked"], \
        "phone must be masked like /store/customers"
    for path in (f"/orders/{order_id}", "/orders", f"/store/orders/{order_id}/dispatch"):
        call = client.post if path.endswith("/dispatch") else client.get
        response = call(PREFIX + path, headers=headers["demo_store"])
        assert response.status_code == 200, response.text
        data = response.json()["data"]
        order = next(item for item in data["items"] if item["id"] == order_id) if path == "/orders" else data
        assert "phone" not in order["address"]
        assert order["address"]["phone_masked"] == address["phone_masked"]
