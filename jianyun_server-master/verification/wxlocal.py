"""Build a disposable local simulator package. No upload, preview link or change to the source manifest."""

import argparse
import datetime
import ipaddress
import json
import os
import re
import socket
import ssl
import subprocess
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

import cv2
import numpy as np
from application import ROOT, application
from business import make_water
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from localdb import free_port, test_env
from materials import read_image
from packages import SOURCE, WECHAT, verify
from preview import LocalPortal, populate
from wxcopy import prepare_copy


def certificate(directory):
    # The key is ephemeral, never trusted system-wide and never copied into the client.
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    now = datetime.datetime.now(datetime.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=1))
        .not_valid_after(now + datetime.timedelta(hours=1))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), False)
        .sign(key, hashes.SHA256())
    )
    path = directory / "local-server.pem"
    path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
        + cert.public_bytes(serialization.Encoding.PEM)
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(str(path))
    path.unlink()
    return context


def cli(action, folder, *args):
    tool = os.environ.get("WECHAT_DEVTOOLS_CLI", r"C:\Program Files (x86)\Tencent\微信web开发者工具\cli.bat")
    invocation = [tool, action, "--project", str(folder), *map(str, args)]
    if action == "auto" and os.environ.get("LY_WECHAT_SOFTWARE_RENDER") == "1":
        invocation.append("--disable-gpu")
    # A Windows launcher can leave the child holding stdout after a timeout.
    # A regular temporary file prevents communicate() from waiting for an inherited pipe.
    with tempfile.TemporaryFile() as log:
        print("Starting IDE", action, folder.parent.name, flush=True)
        result = subprocess.run(invocation, stdout=log, stderr=subprocess.STDOUT, timeout=180, check=False)
        log.seek(0)
        output = re.sub(r"wx[0-9a-f]{16}", "[local ID]", log.read().decode("utf8", errors="replace"))
    if result.returncode or "[error]" in output.lower():
        # Recent IDE versions append a multi-line JS stack to short CLI diagnostics.
        # Preserve the project-level reason, without printing any configuration values.
        reason = [line.strip()[:260] for line in output.splitlines()
                  if any(marker in line.lower() for marker in ("[error]", "error:", "errmsg", "message:", "错误", "信任"))
                  and not re.search(r"token|cookie|authorization|password|private.key",line,re.I)]
        raise RuntimeError(f"IDE {action} failed: " + (" ".join(reason[:4]) or "no diagnostic from the developer tools"))
    print("IDE", action, "OK", output.strip().splitlines()[-1][-60:] if output.strip() else "", flush=True)


def build(folder, endpoint):
    exe = SOURCE / "node_modules/@dcloudio/vite-plugin-uni/bin/uni.js"
    env = {**test_env(), "UNI_INPUT_DIR": str(SOURCE), "UNI_OUTPUT_DIR": str(folder), "SHOPRO_WORK_API": endpoint}
    result = subprocess.run(
        ["node", str(exe), "build", "-p", "mp-weixin"],
        cwd=SOURCE,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=160,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stdout.decode("utf8", errors="replace")[-1300:])
    subprocess.run(["node", "-e", "require('./scripts/brand-assets.cjs').packBrand(process.argv[1])", str(folder)],
                   cwd=SOURCE, check=True, timeout=60)
    subprocess.run(["node", str(SOURCE / "scripts/wechat-assets.cjs"), str(folder), endpoint.removesuffix("/mall-api")],
                   cwd=SOURCE, check=True, timeout=30)
    config = folder / "project.config.json"
    meta = json.loads(config.read_text(encoding="utf-8"))
    if meta.get("appid") != "touristappid" or meta.get("setting", {}).get("urlCheck") is not False:
        raise RuntimeError("Only the existing local touristappid simulator configuration is supported")
    meta["projectname"] = "澧沄臻品-本机验收"
    meta["libVersion"] = os.environ.get("LY_WECHAT_SDK", "3.18.1")
    config.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf8")
    (folder / "project.private.config.json").write_text(
        json.dumps({"libVersion": meta["libVersion"], "condition": {}, "setting": meta["setting"]}), encoding="utf8"
    )
    assert endpoint in (folder / "pages/mall-client.js").read_text(encoding="utf8")
    # Add the isolated event driver only to the temporary, loopback-only simulator build.
    # A normal build never contains test bindings or this driver. The handler names come
    # from the same WXML the IDE renders, with no changes to the component implementation.
    work = folder / "pages/liyun-work"
    delivery = (work / "delivery.wxml").read_text(encoding="utf8")
    signature = (work / "SignaturePad.wxml").read_text(encoding="utf8")
    approval = (work / "approval.wxml").read_text(encoding="utf8")
    keys = {
        "applications": re.search(r'wx:for="{{(\w+)}}" wx:for-item="item"', approval)[1],
        "title": re.search(r'<text class="strong gap [^>]*>{{item\.(\w+)}}</text>', approval)[1],
        "openLeave": re.search(r'bindtap="{{item\.(\w+)}}"', approval)[1],
        "opinion": re.search(r'<textarea [^>]*bindinput="{{(\w+)}}"', approval)[1],
        "approve": re.search(r'bindtap="{{(\w+)}}">同意', approval)[1],
        "rows": re.search(r'wx:for="{{(\w+)}}" wx:for-item="row"', delivery)[1],
        "sign": re.search(r'bindtap="{{row\.(\w+)}}">签收回单', delivery)[1],
        "signer": re.search(
            r'<input [^>]*placeholder="请填写签收人或回单编号"[^>]*bindinput="{{(\w+)}}"', delivery
        )[1],
        "confirm": re.search(r'<button class="btn gap [^>]*bindtap="{{(\w+)}}">确认', delivery)[1],
        "enable": re.search(r'<text class="sign-action [^>]*bindtap="{{(\w+)}}"', signature)[1],
        "start": re.search(r'catchtouchstart="{{(\w+)}}"', signature)[1],
        "move": re.search(r'catchtouchmove="{{(\w+)}}"', signature)[1],
        "end": re.search(r'bindtouchend="{{(\w+)}}"', signature)[1],
    }
    fixture = (ROOT / "verification/wx-events.js").read_text(encoding="utf8")
    assert fixture.count("/* compiled keys */ null") == 1
    for page in ("delivery.js", "approval.js"):
        with (work / page).open("a", encoding="utf8") as out:
            out.write("\n;" + fixture.replace("/* compiled keys */ null", json.dumps(keys)))
    verify(folder, False)


def ready(folder, port):
    # auto opens the project itself. A separate open can interfere with the
    # temporary automation window when the same AppID is already loaded.
    for attempt in range(3):
        cli("auto", folder, "--auto-port", port, "--trust-project")
        for _ in range(40):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                    print("Local IDE socket ready", port, attempt + 1, flush=True)
                    return
            except OSError:
                time.sleep(0.55)
    raise RuntimeError("No local WeChat automation socket")


def prepare_simulator(folder):
    choice = os.environ.get("LY_WECHAT_USE_PROJECT_ID", "0")
    if choice not in ("0", "1"):
        raise ValueError("Choose tourist mode (0) or use the local application ID (1)")
    reference = WECHAT
    if choice == "1" and os.environ.get("LY_WECHAT_REFERENCE_PROJECT"):
        reference = Path(os.environ["LY_WECHAT_REFERENCE_PROJECT"]).resolve(strict=True)
    prepare_copy(ROOT, reference, folder, choice == "1")
    print("Verified disposable simulator build and isolated storage", flush=True)


def run():
    with (
        tempfile.TemporaryDirectory(dir=ROOT / "target", prefix="liyun-wx-", ignore_cleanup_errors=True) as tmp,
        ThreadingHTTPServer(("127.0.0.1", 0), LocalPortal) as proxy,
    ):
        home = Path(tmp)
        folder = home / "mp-weixin"
        endpoint = f"https://127.0.0.1:{proxy.server_port}/mall-api"
        proxy.socket = certificate(home).wrap_socket(proxy.socket, server_side=True)
        build(folder, endpoint)
        prepare_simulator(folder)
        with application() as api:
            proxy.backend_port = api.port
            http = threading.Thread(target=proxy.serve_forever, daemon=True)
            http.start()
            populate(api)
            # Only this isolated rider has one checked-in order ready to sign.
            ready_order = make_water(api, "weixin-receipt", 1)
            api.call("/orders/" + ready_order + "/sandbox-pay", "demo_user", {})
            api.call("/store/orders/" + ready_order + "/dispatch", "demo_store", {})
            for body in [
                {"action": "accept"},
                {"action": "load", "version": 1, "units": 1},
                {"action": "depart", "version": 2},
                {
                    "action": "checkin",
                    "version": 3,
                    "latitude": 29.117,
                    "longitude": 110.479,
                    "coord_system": "gcj02",
                },
            ]:
                api.call("/work/deliveries/" + ready_order, "rider2", body)
            # Avoid the OS dynamic port range used by the proxy and Java requests.
            with socket.socket() as probe:
                for port in range(9431, 9450):
                    try:
                        probe.bind(("127.0.0.1", port))
                        break
                    except OSError:
                        continue
                else:
                    port = free_port()
            try:
                ready(folder, port)
                env = {**test_env(), "LOCAL_AUTO_PORT": str(port), "LOCAL_MALL_URL": endpoint}
                # Ephemeral fixture credentials passed via stdin only.
                for attempt in range(2):
                    job = subprocess.run(
                        ["node", str(ROOT / "verification/wxlocal.cjs")],
                        cwd=folder,
                        env=env,
                        input=api.password.encode(),
                        timeout=605,
                        check=False,
                    )
                    if not job.returncode:
                        break
                    if job.returncode != 3 or attempt:
                        job.check_returncode()
                    cli("close", folder)
                    time.sleep(2)
                    ready(folder, port)
                assert api.scalar("SELECT COUNT(*) FROM sessions WHERE user_id='manager'") >= 1
                receipt = api.call("/work/deliveries/" + ready_order + "/receipt", "demo_user")
                assert receipt["receipt"] == "本机微信签收" and receipt["signature_id"]
                signature = read_image(api, "demo_user", receipt["signature_id"], 200)
                image = cv2.imdecode(np.frombuffer(signature, np.uint8), cv2.IMREAD_UNCHANGED)
                assert image is not None and image.ndim == 3 and image.shape[1] >= 200
                # Include only visible, dark teal strokes, not transparent background pixels.
                strokes = (image[:, :, 1] < 160) & (image[:, :, 1].astype(int) - image[:, :, 2] > 18)
                if image.shape[2] == 4:
                    strokes &= image[:, :, 3] > 100
                assert int(strokes.sum()) > 50, (image.shape, int(strokes.sum()))
                print("PASS WeChat touch signature and persisted private receipt with visible ink")
                ((leave_id, version, status),) = api.query(
                    "SELECT id,version,status FROM work_applications WHERE applicant_id='employee' AND submit_key='starter-leave'"
                )
                assert (version, status) == (3, 2)
                events = api.query(
                    "SELECT actor_id,note FROM work_actions WHERE application_id=%s AND action='approve' ORDER BY version",
                    (leave_id,),
                )
                assert list(events) == [("manager", "本机微信复核"), ("hr_staff", "本机微信复核")]
                print("PASS WeChat manager and HR decisions persisted with both opinions")
            finally:
                proxy.shutdown()
                http.join()
                cli("close", folder)
                time.sleep(1.5)


def walk_project(folder):
    verify(folder, False)
    assert json.loads((folder / "project.config.json").read_text(encoding="utf8"))["appid"] == "touristappid"
    assert "https://127.0.0.1:" not in (folder / "pages/mall-client.js").read_text(encoding="utf8")
    prepare_simulator(folder)
    # In this temporary copy, expose the exact WXML text binding on the same
    # element. It is slotted inside s-layout and not always reachable via
    # page.selectComponent() in DevTools 2.x.
    merchant = folder / "pages/liyun-work/merchant-apply.wxml"
    template = merchant.read_text(encoding="utf8")
    template, matched = re.subn(r'(<work-state\s[^>]*?class=")', r'\1qa-member-state ', template)
    if matched != 1:
        raise RuntimeError("Expected one merchant login state")
    merchant.write_text(template, encoding="utf8")
    state = folder / "pages/liyun-work/WorkState.wxml"
    text = state.read_text(encoding="utf8")
    label = re.search(r'(<text class="strong gap [^"]*")>({{\w+}})</text>', text)
    if not label:
        raise RuntimeError("Missing WorkState message binding")
    text = text.replace(label[0], f'{label[1]} data-qa-message="{label[2]}">{label[2]}</text>', 1)
    state.write_text(text, encoding="utf8")
    port = free_port()
    try:
        ready(folder, port)
        subprocess.run(
            ["node", str(ROOT / "verification/wechat.cjs")],
            cwd=folder,
            check=True,
            timeout=765,
            env={**test_env(), "LOCAL_AUTO_PORT": str(port)},
        )
    finally:
        cli("close", folder)


def walk():
    # The installed release files are read only. All endpoint changes are in a new directory.
    import shutil
    with tempfile.TemporaryDirectory(dir=ROOT / "target", prefix="walk-", ignore_cleanup_errors=True) as tmp, \
            ThreadingHTTPServer(("127.0.0.1", 0), LocalPortal) as proxy:
        home = Path(tmp)
        verify(WECHAT, False)
        folder = home / "mp-weixin"
        shutil.copytree(WECHAT, folder, ignore=shutil.ignore_patterns("project.private.config.json"))
        config = folder / "project.config.json"
        meta = json.loads(config.read_text(encoding="utf8"))
        meta["appid"] = "touristappid"
        meta["setting"]["urlCheck"] = False
        meta["libVersion"] = os.environ.get("LY_WECHAT_SDK", "3.18.1")
        meta["projectname"] = "澧沄臻品-本机巡检"
        config.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf8")
        manifest = json.loads((WECHAT.parent / "mp-media.json").read_text(encoding="utf8"))
        base = f"https://127.0.0.1:{proxy.server_port}"
        for file in folder.rglob("*"):
            if file.suffix not in (".js", ".wxss", ".wxml", ".wxs"):
                continue
            text = file.read_text(encoding="utf8")
            updated = re.sub(re.escape(manifest["origin"]) + r"(?=/(?:static/|pages/))", base, text)
            if updated != text:
                file.write_text(updated, encoding="utf8")
        manifest["origin"] = base
        (home / "mp-media.json").write_text(json.dumps(manifest), encoding="utf8")
        proxy.socket = certificate(home).wrap_socket(proxy.socket, server_side=True)
        http = threading.Thread(target=proxy.serve_forever, daemon=True)
        http.start()
        try:
            walk_project(folder)
        finally:
            proxy.shutdown()
            http.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--walk", action="store_true", help="Run the default offline app only")
    args = parser.parse_args()
    if args.walk:
        walk()
    else:
        run()
