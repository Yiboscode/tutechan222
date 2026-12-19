"""One disposable local RabbitMQ and a private loopback-only EPMD. No services installed."""

import os
import secrets
import subprocess
import time
from contextlib import closing, contextmanager
from pathlib import Path

import pika
import psutil
from localdb import free_port, isolated_directory, test_env

HOST = "127.0.0.1"


def wait_for(test, seconds=120):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        result = test()
        if result:
            return result
        time.sleep(0.25)
    raise TimeoutError("Timed out waiting for " + test.__name__)


def shutdown(proc):
    if proc is None or proc.poll() is not None:
        return
    parent = psutil.Process(proc.pid)
    if parent.ppid() != os.getpid():
        raise RuntimeError("Unexpected test process owner")
    children = parent.children(recursive=True)
    for child in reversed(children):
        try:
            child.terminate()
        except psutil.NoSuchProcess:
            pass
    _, alive = psutil.wait_procs(children, timeout=15)
    if proc.poll() is None:
        proc.terminate()
    proc.wait(timeout=15)
    if alive:
        raise RuntimeError("Local RabbitMQ process did not exit")


class LocalRabbit:
    def __init__(self, base):
        self.base = Path(base).resolve()
        self.port, self.epmd_port, self.dist_port = (
            free_port(),
            free_port(),
            free_port(),
        )
        assert len({self.port, self.epmd_port, self.dist_port}) == 3
        self.password = secrets.token_hex(24)
        self.proc = self.epmd = None
        self.rabbit = Path(os.environ["RABBITMQ_TEST_HOME"]).resolve(strict=True)
        self.otp = Path(os.environ["ERLANG_HOME"]).resolve(strict=True)
        suffix = ".exe" if os.name == "nt" else ""
        binaries = list(self.otp.glob("erts-*/bin/epmd" + suffix))
        self.epmd_exe = (
            binaries[0] if len(binaries) == 1 else self.otp / "bin" / ("epmd" + suffix)
        )
        self.server = (
            self.rabbit
            / "sbin"
            / ("rabbitmq-server.bat" if os.name == "nt" else "rabbitmq-server")
        )
        if not self.epmd_exe.is_file() or not self.server.is_file():
            raise RuntimeError(
                "Set ERLANG_HOME and RABBITMQ_TEST_HOME to portable distributions"
            )
        (self.base / "rabbitmq.conf").write_text(
            f"listeners.tcp.1 = {HOST}:{self.port}\n"
            f"distribution.listener.interface = {HOST}\n"
            f"distribution.listener.port_range.min = {self.dist_port}\n"
            f"distribution.listener.port_range.max = {self.dist_port}\n"
            "default_user = sandbox\n"
            f"default_pass = {self.password}\n"
            "log.console = true\nlog.console.level = warning\n"
            "log.file = false\n",
            encoding="ascii",
        )
        (self.base / "enabled_plugins").write_text("[].\n", encoding="ascii")
        env = {
            k: v
            for k, v in test_env().items()
            if not k.upper().startswith(
                (
                    "RABBITMQ",
                    "ERL_",
                    "ERLANG_",
                    "OTP_",
                    "HOME",
                    "USERPROFILE",
                    "APPDATA",
                )
            )
        }
        env.update(
            HOME=str(self.base),
            USERPROFILE=str(self.base),
            APPDATA=str(self.base),
            HOMEDRIVE=self.base.drive,
            HOMEPATH=str(self.base)[len(self.base.drive) :],
            ERLANG_HOME=str(self.otp),
            ERL_EPMD_ADDRESS=HOST,
            ERL_EPMD_PORT=str(self.epmd_port),
            RABBITMQ_BASE=str(self.base),
            RABBITMQ_NODENAME="mqfixture" + secrets.token_hex(6) + "@localhost",
            RABBITMQ_DIST_PORT=str(self.dist_port),
            RABBITMQ_CONFIG_FILE=str(self.base / "rabbitmq.conf"),
            RABBITMQ_ENABLED_PLUGINS_FILE=str(self.base / "enabled_plugins"),
            RABBITMQ_MNESIA_BASE=str(self.base / "data"),
            RABBITMQ_LOG_BASE=str(self.base / "log"),
            RABBITMQ_SERVER_ADDITIONAL_ERL_ARGS="+S 2:2 +A 4 -start_epmd false -kernel inet_dist_use_interface {127,0,0,1}",
            PATH=str(self.otp / "bin") + os.pathsep + env.get("PATH", ""),
        )
        self.env = env

    def launch(self, args):
        with (self.base / "console.log").open("ab") as out:
            return subprocess.Popen(
                args,
                cwd=self.base,
                env=self.env,
                stdout=out,
                stderr=out,
                stdin=subprocess.DEVNULL,
            )

    def connect(self):
        return pika.BlockingConnection(
            pika.ConnectionParameters(
                host=HOST,
                port=self.port,
                credentials=pika.PlainCredentials("sandbox", self.password),
                socket_timeout=3,
                stack_timeout=8,
                heartbeat=30,
                blocked_connection_timeout=10,
            )
        )

    def listening(self, proc, port):
        if proc.poll() is not None:
            raise RuntimeError(f"Test process exited ({proc.returncode})")
        parent = psutil.Process(proc.pid)
        listeners = []
        for owned in [parent, *parent.children(recursive=True)]:
            try:
                listeners.extend(
                    e.laddr
                    for e in owned.net_connections(kind="tcp")
                    if e.status == psutil.CONN_LISTEN
                )
            except psutil.NoSuchProcess:
                continue
        if any(addr.ip not in (HOST, "::1") for addr in listeners):
            raise RuntimeError("The isolated broker must only listen on loopback")
        return any(addr.ip == HOST and addr.port == port for addr in listeners)

    def start(self):
        if self.epmd is None:
            self.epmd = self.launch(
                [str(self.epmd_exe), "-address", HOST, "-port", str(self.epmd_port)]
            )
            wait_for(lambda: self.listening(self.epmd, self.epmd_port), 15)
        self.proc = self.launch([str(self.server)])
        wait_for(lambda: self.listening(self.proc, self.port))
        assert self.listening(self.proc, self.dist_port)
        with closing(self.connect()) as c:
            self.version = c._impl.server_properties["version"]
        print("Temporary RabbitMQ", self.version, "ready on loopback", flush=True)

    def stop(self):
        shutdown(self.proc)
        self.proc = None


@contextmanager
def rabbit_node():
    with isolated_directory() as base:
        node = LocalRabbit(base)
        try:
            node.start()
            yield node
        finally:
            try:
                node.stop()
            finally:
                shutdown(node.epmd)
