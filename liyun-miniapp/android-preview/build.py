"""Assemble a network-free Android review APK with Android SDK 35 and JDK 17."""
from pathlib import Path
from subprocess import run
import os
import sys
import zipfile

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "dist/android-review"
SDK = Path(os.environ["ANDROID_HOME"])
JAR = SDK / "platforms/android-35/android.jar"
TOOLS = SDK / "build-tools/35.0.0"
JAVA = Path(os.environ["JAVA_HOME"]) / "bin"
EXT = ".exe" if sys.platform == "win32" else ""


def invoke(*args, capture=False):
    return run(list(map(str, args)), cwd=OUT, check=True, capture_output=capture,
               encoding="utf-8", errors="replace").stdout


if not JAR.is_file() or not (OUT / "assets/site/index.html").is_file():
    raise RuntimeError("Build the local review site and install SDK platform 35 first")
aapt = TOOLS / ("aapt2" + EXT)
java = JAVA / ("java" + EXT)
signer = [java, "-jar", TOOLS / "lib/apksigner.jar"]
for name in ["compiled", "dex"]:
    (OUT / name).mkdir(exist_ok=True)

source_dir = Path(os.path.relpath(HERE, OUT))
for name, resources in [("icons", "res"), ("theme", source_dir / "res")]:
    invoke(aapt, "compile", "--dir", resources, "-o", name + ".zip")
invoke(aapt, "link", "-I", JAR, "--manifest", source_dir / "AndroidManifest.xml", "-A", "assets",
       "-o", "resources.apk", "--no-auto-version", "icons.zip", "theme.zip")
invoke(JAVA / ("javac" + EXT), "-encoding", "UTF-8", "--release", "8", "-classpath", JAR,
       "-d", "compiled", HERE / "MainActivity.java")
invoke(java, "-cp", TOOLS / "lib/d8.jar", "com.android.tools.r8.D8", "--release",
       "--lib", JAR, "--min-api", "26", "--output", "dex", *sorted((OUT / "compiled").rglob("*.class")))
with zipfile.ZipFile(OUT / "resources.apk") as resources, zipfile.ZipFile(OUT / "base.apk", "w") as package:
    # Keep the local and central directory headers in sync across aapt2 and zipalign.
    for member in resources.infolist():
        package.writestr(member.filename, resources.read(member), compress_type=member.compress_type)
    package.write(OUT / "dex/classes.dex", "classes.dex")
invoke(TOOLS / ("zipalign" + EXT), "-f", "4", "base.apk", "aligned.apk")

# Only a local, replaceable test signer. Never use this certificate for app registration.
keydir = Path(os.getenv("LOCALAPPDATA", Path.home())) / "LiyunPreview"
keydir.mkdir(parents=True, exist_ok=True)
key = keydir / "offline-preview-debug.p12"
if not key.exists():
    invoke(JAVA / ("keytool" + EXT), "-genkeypair", "-keystore", key, "-alias", "preview",
           "-storetype", "PKCS12", "-keyalg", "RSA", "-keysize", "2048", "-validity", "3650",
           "-dname", "CN=Android Debug,OU=Offline Preview,O=Liyun,C=CN", "-storepass", "android")
name = "Liyun-Android-Preview.apk"
invoke(*signer, "sign", "--ks", key, "--ks-key-alias", "preview", "--ks-pass", "pass:android",
       "--v4-signing-enabled", "false", "--out", name, "aligned.apk")
invoke(*signer, "verify", "--verbose", name)
invoke(TOOLS / ("zipalign" + EXT), "-c", "4", name)
summary = invoke(aapt, "dump", "badging", name, capture=True)
if "package: name='ltd.liyunzp.mall.preview'" not in summary or "uses-permission" in summary:
    raise ValueError("Wrong package or unexpected permissions")
with zipfile.ZipFile(OUT / name) as apk:
    if apk.testzip() or b"window.__LIYUN_OFFLINE_PREVIEW__=true" not in apk.read("assets/site/index.html"):
        raise ValueError("Missing offline entry")
    if any(path.endswith((".p12", ".pem", ".keystore", ".env", ".jks")) for path in apk.namelist()):
        raise ValueError("Unexpected signing or environment file in review APK")
    for source in (OUT / "assets/site").rglob("*"):
        if source.is_file() and apk.read(source.relative_to(OUT).as_posix()) != source.read_bytes():
            raise ValueError(f"Missing review asset {source.name}")
print("Signed offline review APK:", OUT / name)
