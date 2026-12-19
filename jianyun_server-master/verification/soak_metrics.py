"""Sample only the local fixture. Values are point samples, not high-water marks."""
import asyncio
import time

from preview_stack import fetch_http


def parse_metrics(data):
    values = {}
    names = {"hikaricp_connections_active": "active", "hikaricp_connections_pending": "pending",
             "hikaricp_connections_max": "pool_max", "jvm_memory_used_bytes": "heap_mib"}
    for line in data.splitlines():
        field = names.get(line.partition("{")[0])
        if not field or (field == "heap_mib" and 'area="heap"' not in line):
            continue
        value = float(line.split("} ", 1)[1].split()[0])
        values[field] = values.get(field, 0) + int(value)
    if set(values) != set(names.values()):
        raise ValueError("Incomplete pool or heap metrics")
    values["heap_mib"] = round(values["heap_mib"] / 2**20, 2)
    return values


def sample(port):
    status, body = fetch_http(port, "/actuator/prometheus")
    if status != 200:
        raise OSError("Local metrics endpoint unavailable")
    return parse_metrics(body.decode("utf8"))


async def monitored(port, exercise):
    started = time.monotonic()
    samples, failures = [], []

    async def collect():
        try:
            point = await asyncio.to_thread(sample, port)
            samples.append(dict(seconds=round(time.monotonic() - started, 2), **point))
        except (OSError, ValueError, IndexError) as error:
            failures.append(type(error).__name__)

    async def watch():
        while True:
            await asyncio.sleep(10)
            await collect()

    await collect()
    task = asyncio.create_task(watch())
    try:
        trial = await exercise()
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    await collect()
    trial["monitoring"] = dict(samples=samples, failures=failures,
                               complete=not failures and len(samples) >= trial["seconds"] // 11)
    return trial
