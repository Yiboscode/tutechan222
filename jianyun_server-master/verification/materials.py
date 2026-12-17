"""Private images, revised forms and signed delivery receipts on the isolated workspace."""

import http.client
import json
import secrets

from application import ROOT, application


def upload(api, actor, kind, *, expected=200, blob=None):
    boundary = secrets.token_hex(16)
    if blob is None:
        blob = (ROOT.parent / "liyun-miniapp/static/cart-empty.png").read_bytes()
    content = (
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="kind"\r\n\r\n{kind}\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="test.png"\r\n'
            "Content-Type: image/png\r\n\r\n"
        ).encode()
        + blob
        + f"\r\n--{boundary}--\r\n".encode()
    )
    conn = http.client.HTTPConnection("127.0.0.1", api.port, timeout=15)
    try:
        conn.request(
            "POST",
            "/mall-api/media",
            content,
            {
                "Content-Type": "multipart/form-data; boundary=" + boundary,
                "Authorization": "Bearer " + api.tokens[actor],
            },
        )
        res = conn.getresponse()
        data = json.loads(res.read())
        assert res.status == expected, (actor, kind, res.status, data.get("error"))
        if expected == 200:
            assert data["data"]["kind"] == kind and data["data"]["mime"] == "image/png"
            return data["data"]["id"]
    finally:
        conn.close()


def read_image(api, actor, file, status):
    conn = http.client.HTTPConnection("127.0.0.1", api.port, timeout=15)
    try:
        conn.request(
            "GET",
            "/mall-api/media/" + file,
            headers={"Authorization": "Bearer " + api.tokens[actor]} if actor else {},
        )
        res = conn.getresponse()
        data = res.read()
        assert res.status == status, (actor, status, res.status)
        if status == 200:
            assert res.getheader("Cache-Control") == "private, no-store"
            assert res.getheader("Content-Type") == "image/png" and data.startswith(b"\x89PNG\r\n\x1a\n")
        else:
            assert not data.startswith(b"\x89PNG")
        return data
    finally:
        conn.close()


def verify(api):
    from business import APPS, DEL, F, N, exactly, make_water, race

    upload(api, "demo_user", "work_form", expected=403)
    upload(api, "employee", "work_photo", expected=403)
    upload(api, "employee", "work_form", expected=400, blob=b"not an image")
    one, two, other = [upload(api, user, "work_form") for user in ("employee", "employee", "manager")]
    read_image(api, "manager", one, 403)
    read_image(api, None, one, 401)

    def doc(file, key):
        return {"form": {**F, "attachments": [file]}, "idempotency_key": "evidence-" + str(key)}

    before = api.scalar("SELECT COUNT(*) FROM work_applications")
    api.call(APPS, "employee", doc(other, "wrong"), expected=403, code="MATERIAL")
    assert api.scalar("SELECT COUNT(*) FROM work_applications") == before
    # Same file and sixteen different submissions are not equivalent business actions.
    (winner,) = exactly(race(N, lambda i: api.raw(APPS, "employee", doc(one, i))), 1, "MATERIAL_USED")
    assert api.scalar("SELECT COUNT(*) FROM work_applications") == before + 1
    assert api.scalar("SELECT COUNT(*) FROM work_attachments WHERE media_id=%s", (one,)) == 1
    for user in ["employee", "manager"]:
        read_image(api, user, one, 200)
    for user in ["outside", "demo_admin", "othermgr", "hr_staff", "demo_rider"]:
        read_image(api, user, one, 403)
    path = APPS + "/" + winner["id"] + "/decision"
    api.call(path, "manager", {"action": "return", "version": 1, "note": "补充凭证"})
    updated = api.call(
        path, "employee", {"action": "resubmit", "version": 2, "form": doc(two, 1)["form"], "note": "更换凭证"}
    )
    assert updated["form"]["attachments"] == [two]
    read_image(api, "manager", one, 403)
    read_image(api, "employee", one, 403)
    read_image(api, "manager", two, 200)
    api.call(path, "manager", {"action": "approve", "version": 3})
    read_image(api, "hr_staff", two, 200)
    read_image(api, "manager", two, 200)
    api.call(path, "hr_staff", {"action": "approve", "version": 4})
    read_image(api, "hr_staff", two, 200)
    read_image(api, "backupmgr", two, 403)
    api.passed("Private application images, 16 competing forms with one upload, replacement and viewer permissions")

    key = make_water(api, "receipt-scenario", 1)
    api.call("/orders/" + key + "/sandbox-pay", "demo_user", {})
    api.call("/store/orders/" + key + "/dispatch", "demo_store", {})
    act = DEL + "/" + key
    for body in [
        {"action": "accept"},
        {"action": "load", "units": 1, "version": 1},
        {"action": "depart", "version": 2},
        {"action": "checkin", "latitude": 29.117, "longitude": 110.479, "coord_system": "gcj02", "version": 3},
    ]:
        api.call(act, "demo_rider", body)
    photo = upload(api, "demo_rider", "work_photo")
    signature = upload(api, "demo_rider", "work_signature")
    foreign = upload(api, "rider2", "work_signature")
    sign = {
        "action": "sign",
        "version": 4,
        "receipt": "临时签收人",
        "returned_buckets": 1,
        "photo_id": photo,
        "signature_id": signature,
    }
    for invalid in [foreign, photo]:
        api.call(act, "demo_rider", {**sign, "signature_id": invalid}, expected=403, code="MATERIAL")
        assert api.scalar("SELECT COUNT(*) FROM work_attachments WHERE order_id=%s", (key,)) == 0
        assert api.scalar("SELECT phase FROM delivery_proofs WHERE order_id=%s", (key,)) == "checked"
    api.call(act + "/receipt", "demo_user", expected=404)
    api.call(act, "demo_rider", sign)
    api.call("/orders/" + key + "/receive", "demo_user", {})
    for actor in ["demo_rider", "demo_user", "dispatcher"]:
        data = api.call(act + "/receipt", actor)
        assert data["photo_id"] == photo and data["signature_id"] == signature and data["returned_buckets"] == 1
        assert data["receipt"] == sign["receipt"] and "user_id" not in data
        read_image(api, actor, photo, 200)
        read_image(api, actor, signature, 200)
    for actor in ["rider2", "rider3", "employee", "demo_store", "outside", "warehouse", "demo_admin"]:
        api.call(act + "/receipt", actor, expected=403)
        read_image(api, actor, photo, 403)
        read_image(api, actor, signature, 403)
    assert api.scalar("SELECT COUNT(*) FROM work_attachments WHERE order_id=%s", (key,)) == 2
    api.passed(
        "Signed photo and signature ownership, transaction rollback, customer, same-city dispatcher and rider access"
    )


if __name__ == "__main__":
    with application(upgrade=True) as mall:
        verify(mall)
