"""Run a monitored two- and four-client recall check against the local server."""

import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import subprocess
import threading
import time
import uuid

import psutil
import requests

import probe_support as b
from probe_support import write_json, read_rows, summarize_rows, METRICS

here = Path(__file__).resolve().parent
repo = here.parents[2]
telemetry = here.parent / "telemetry"


def identity(pid):
    p = psutil.Process(pid)
    return dict(pid=pid, create_time=p.create_time(), exe=p.exe())


def main():
    if not __debug__ or os.name != "nt":
        raise SystemExit("Use Windows Python without -O")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--port",
        type=int,
        default=8080,
        help="Port of an existing, idle four-slot loopback server",
    )
    port = parser.parse_args().port
    if not 1 <= port <= 65535:
        parser.error("Invalid port")
    b.BASE = f"http://127.0.0.1:{port}"
    client = requests.Session()
    client.trust_env = False

    def get(path):
        res = client.get(b.BASE + path, timeout=8, allow_redirects=False)
        assert res.status_code == 200
        return res.json()

    def idle():
        slots = get("/slots")
        assert len(slots) == 4 and all(s["n_ctx"] == 1048576 for s in slots)
        return not any(s["is_processing"] for s in slots)

    (pid,) = {
        c.pid
        for c in psutil.net_connections("tcp")
        if c.laddr.port == port and c.status == "LISTEN"
    }
    if pid is None:
        raise SystemExit("Unable to determine listener ownership")
    server = identity(pid)
    assert Path(server["exe"]).name == "llama-server.exe"
    args = psutil.Process(pid).cmdline()
    target = json.loads((here / "parallel.json").read_bytes())
    for opt in (
        "-c",
        "-np",
        "--kv-unified-per-slot",
        "--ctx-checkpoints",
        "-ctk",
        "-ctv",
        "-ub",
        "-b",
    ):
        assert (
            args[args.index(opt) + 1] == target["args"][target["args"].index(opt) + 1]
        ), opt
    assert "-kvu" in args
    if not (telemetry / "runtime/telemetry/amd-metrics.exe").is_file():
        raise SystemExit(
            "Build scripts/windows/telemetry/build-amd-metrics.cmd before starting the probe."
        )
    quiet_since = time.monotonic()
    for _ in range(150):
        if idle():
            if time.monotonic() - quiet_since >= 10:
                break
        else:
            quiet_since = time.monotonic()
        time.sleep(1)
    else:
        raise SystemExit("Server busy. No test started.")
    (model,) = get("/v1/models")["data"]
    assert (
        model["meta"]["n_ctx"]
        == get("/props")["default_generation_settings"]["n_ctx"]
        == 1048576
    )
    assert not any(p.name() == "amd-metrics.exe" for p in psutil.process_iter())
    amd = telemetry / "runtime/telemetry/amd-metrics.exe"
    assert amd.is_file()
    create = subprocess.CREATE_NO_WINDOW
    driver = subprocess.check_output(
        [
            "powershell.exe",
            "-NoProfile",
            "-Command",
            "Get-CimInstance Win32_VideoController | Where-Object Name -match 'AMD' | Select-Object -ExpandProperty DriverVersion",
        ],
        creationflags=create,
        text=True,
    ).strip()
    assert driver
    out = repo / "logs/bench" / ("check-" + uuid.uuid4().hex)
    (out / "runtime").mkdir(parents=True)
    active = out / "runtime/active-processes.json"
    state = dict(observed_server=server, benchmark_client=identity(os.getpid()))
    write_json(active, state)
    print(out, flush=True)
    try:
        with (out / "amd.csv").open("xb") as raw, (out / "amd.err").open("xb") as err:
            collector = subprocess.Popen(
                [amd, "--watch-pid", str(os.getpid())],
                stdout=raw,
                stderr=err,
                creationflags=create,
            )
        state["amd_collector"] = identity(collector.pid)
        write_json(active, state)
        memory = out / "memory.jsonl"
        monitor = subprocess.Popen(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                telemetry / "memory.ps1",
                str(pid),
                str(server["create_time"]),
                memory,
                str(os.getpid()),
            ],
            creationflags=create,
        )
        state["windows_monitor"] = identity(monitor.pid)
        write_json(active, state)
        files = [
            amd,
            telemetry / "amd-metrics.cpp",
            telemetry / "memory.ps1",
            Path(__file__),
            Path(b.__file__),
            Path(server["exe"]).with_name("llama-server-impl.dll"),
            Path(server["exe"]).with_name("ggml-vulkan.dll"),
        ]
        write_json(
            out / "provenance.json",
            dict(
                driver=driver,
                interval_s=2,
                source="ADLX adapter-wide",
                hashes={
                    p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files
                },
            ),
        )
        for _ in range(40):
            if read_rows(out / "amd.csv") and memory.exists() and memory.stat().st_size:
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("Missing telemetry")

        def ready():
            assert server == identity(pid)
            if not idle():
                raise SystemExit(
                    "New traffic arrived. Discard this comparison and keep the partial traces."
                )
            assert monitor.poll() is None and time.time() - memory.stat().st_mtime < 7
            row = read_rows(out / "amd.csv")[-1]
            assert (
                collector.poll() is None
                and time.time() - int(row["unix_ms"]) / 1000 < 6
            )
            assert int(row["adlx_ms"]) >= 0 and all(
                int(row[k]) == 0 for k in METRICS.values()
            )

        ready()
        start = time.time()
        groups = []
        try:
            for width in (2, 4):
                cases = [
                    b.make_context(1400, i, uuid.uuid4().hex) for i in range(width)
                ]
                for phase in ("cold", "reuse"):
                    ready()
                    barrier = threading.Barrier(width, timeout=20)

                    def ask(i):
                        q = b.retrieval_payload(cases[i]["messages"])
                        q.update(
                            model=model["id"],
                            max_tokens=256,
                            reasoning_budget_tokens=32,
                        )
                        return b.stream_request(q, out, f"{width}-{phase}-{i}", barrier)

                    peak = 0
                    with concurrent.futures.ThreadPoolExecutor(width) as pool:
                        jobs = [pool.submit(ask, i) for i in range(width)]
                        while not all(job.done() for job in jobs):
                            peak = max(
                                peak, sum(s["is_processing"] for s in get("/slots"))
                            )
                            time.sleep(0.1)
                        rows = [job.result() for job in jobs]
                    begin = min(r["submitted_at"] for r in rows)
                    end = max(r["finished_at"] for r in rows)
                    cached = [r["timings"].get("cache_n", 0) for r in rows]
                    matches = [
                        json.loads(r["content"]) == case["expected"]
                        for r, case in zip(rows, cases)
                    ]
                    entry = dict(
                        width=width,
                        phase=phase,
                        start=begin,
                        end=end,
                        peak=peak,
                        matched=matches,
                        cached=cached,
                        extra_slots_observed=peak > width,
                        ttft_s=[r["ttft_s"] for r in rows],
                        decode=[r["timings"]["predicted_per_second"] for r in rows],
                        wall_tps=sum(r["timings"]["predicted_n"] for r in rows)
                        / (end - begin),
                    )
                    groups.append(entry)
                    write_json(out / "groups.json", groups)
                    print(entry, flush=True)
                    if peak > width:
                        raise SystemExit(
                            "Other requests overlapped the probe. Excluding the run from comparisons."
                        )
                    assert peak == width and all(matches)
                    if phase == "reuse":
                        assert min(cached) > 1000
        finally:
            end = time.time()
            time.sleep(2.2)
            raw = read_rows(out / "amd.csv")
            cov = summarize_rows(raw, start, end)
            cov["windows_samples"] = sum(
                1 for line in memory.read_text().splitlines() if line.endswith("}")
            )
            write_json(out / "coverage.json", cov)
        assert (
            cov["status"] == "complete"
            and not cov["stale_pairs"]
            and cov["windows_samples"]
        )
        assert all(cov[k]["invalid_samples"] == 0 for k in METRICS)
    finally:
        state["finished"] = time.time()
        state["benchmark_client"] = None
        write_json(active, state)


if __name__ == "__main__":
    main()
