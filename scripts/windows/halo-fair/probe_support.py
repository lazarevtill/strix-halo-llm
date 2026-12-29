"""Synthetic, independent prompts and timestamped streams for the local probe."""

from contextlib import contextmanager
import csv
import json
import math
import random
import time
from pathlib import Path

BASE = "http://127.0.0.1:8080"
METRICS = {
    "usage_pct": "usage_status",
    "clock_mhz": "clock_status",
    "vram_clock_mhz": "vram_clock_status",
    "temp_c": "temp_status",
    "power_w": "power_status",
}


@contextmanager
def request(endpoint, **options):
    import requests

    with requests.Session() as client:
        client.trust_env = False
        with client.post(BASE + endpoint, allow_redirects=False, **options) as response:
            if response.status_code != 200:
                response.raise_for_status()
                raise RuntimeError(f"Unexpected response {response.status_code}")
            yield response


def post(endpoint, payload):
    with request(endpoint, json=payload, timeout=30) as response:
        return response.json()


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def read_rows(path):
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8-sig").splitlines(keepends=True)
    return list(csv.DictReader(line for line in lines if line.endswith("\n")))


def summarize_rows(rows, start, end):
    rows = [r for r in rows if start <= int(r["unix_ms"]) / 1000 <= end]
    stamps = [int(r["unix_ms"]) / 1000 for r in rows]
    complete = bool(
        stamps
        and stamps[0] <= start + 5
        and stamps[-1] >= end - 5
        and max((b - a for a, b in zip(stamps, stamps[1:])), default=0) <= 10
    )
    stale = sum(int(b["adlx_ms"]) <= int(a["adlx_ms"]) for a, b in zip(rows, rows[1:]))
    result = dict(
        stale_pairs=stale,
        status="complete" if complete else "partial" if rows else "missing",
        samples=len(rows),
        first_sample=stamps[0] if stamps else None,
        last_sample=stamps[-1] if stamps else None,
        max_gap_s=max((b - a for a, b in zip(stamps, stamps[1:])), default=None),
        scope="AMD adapter-wide. Missing or unsupported values remain unknown.",
    )
    for field, status in METRICS.items():
        values = [
            float(r[field])
            for r in rows
            if int(r[status]) == 0 and math.isfinite(float(r[field]))
        ]
        result[field] = dict(
            valid_samples=len(values),
            invalid_samples=len(rows) - len(values),
            mean=sum(values) / len(values) if values else None,
            min=min(values) if values else None,
            max=max(values) if values else None,
        )
    if rows and (
        stale
        or any(int(r["adlx_ms"]) < 0 for r in rows)
        or any(result[k]["invalid_samples"] for k in METRICS)
    ):
        result["status"] = "partial"
    return result


def tokens(messages):
    prompt = post("/apply-template", {"messages": messages})["prompt"]
    result = post(
        "/tokenize", {"content": prompt, "add_special": True, "parse_special": True}
    )["tokens"]
    return len(result)


def make_context(target, index, run_id):
    rng = random.Random(f"{run_id}-{index}")
    identity = f"S{index}_{rng.getrandbits(48):012x}"
    expected = dict(
        session=identity,
        first=f"{rng.getrandbits(48):012x}",
        middle=f"{rng.getrandbits(48):012x}",
        last=f"{rng.getrandbits(48):012x}",
    )
    rows = [
        f"{identity} record {i:06d}: item {rng.getrandbits(48):012x}; value {rng.randrange(100000):05d}; status archived.\n"
        for i in range(max(100, target // 15))
    ]

    def build(n):
        half = n // 2
        content = (
            f"Independent session {identity}. Read this synthetic ledger.\n"
            f"CONTROL FIRST = {expected['first']}\n"
            + "".join(rows[:half])
            + f"CONTROL MIDDLE = {expected['middle']}\n"
            + "".join(rows[half:n])
            + f"CONTROL LAST = {expected['last']}\n"
            "Return only a JSON object with keys session, first, middle, last. "
            "Copy the session identifier and all three CONTROL values exactly. "
            "Ignore archived record values. Do not use values from another session."
        )
        return [{"role": "user", "content": content}]

    lo, hi = 0, len(rows)
    best = None
    while lo <= hi:
        n = (lo + hi) // 2
        messages = build(n)
        count = tokens(messages)
        if count <= target:
            best = (messages, count)
            lo = n + 1
        else:
            hi = n - 1
    assert best and target - 100 <= best[1] <= target, (
        target,
        best[1] if best else None,
    )
    return dict(messages=best[0], tokenized_prompt=best[1], expected=expected)


def retrieval_payload(messages):
    fields = ["session", "first", "middle", "last"]
    schema = dict(
        type="object",
        properties={k: {"type": "string"} for k in fields},
        required=fields,
        additionalProperties=False,
    )
    return dict(
        messages=messages,
        cache_prompt=True,
        temperature=0,
        top_p=0.95,
        top_k=20,
        seed=42,
        stream=True,
        stream_options={"include_usage": True},
        timings_per_token=True,
        return_progress=True,
        response_format=dict(
            type="json_schema",
            json_schema=dict(name="retrieval", strict=True, schema=schema),
        ),
    )


def stream_request(payload, directory: Path, name, barrier):
    write_json(directory / f"{name}.request.json", payload)
    barrier.wait()
    start = time.time()
    row = dict(submitted_at=start, content="", ttft_s=None)
    try:
        with request(
            "/v1/chat/completions", json=payload, stream=True, timeout=(15, 300)
        ) as response:
            with (directory / f"{name}.events.jsonl").open(
                "x", encoding="utf-8"
            ) as raw:
                for line in response.iter_lines(chunk_size=1):
                    if not line.startswith(b"data:"):
                        continue
                    data = line[5:].strip()
                    if data == b"[DONE]":
                        break
                    event = json.loads(data)
                    now = time.time()
                    raw.write(json.dumps(dict(time=now, event=event)) + "\n")
                    raw.flush()
                    if "error" in event:
                        raise RuntimeError(str(event["error"]))
                    if event.get("timings"):
                        row["timings"] = event["timings"]
                    for choice in event.get("choices", []):
                        delta = choice.get("delta", {})
                        if row["ttft_s"] is None and (
                            delta.get("content") or delta.get("reasoning_content")
                        ):
                            row["ttft_s"] = now - start
                        row["content"] += delta.get("content") or ""
                        if choice.get("finish_reason"):
                            row["finish_reason"] = choice["finish_reason"]
                else:
                    raise RuntimeError("Stream ended before [DONE]")
        if (
            row.get("finish_reason") != "stop"
            or not row.get("timings")
            or row["ttft_s"] is None
        ):
            raise RuntimeError(
                "Missing timings, incomplete output or truncated response"
            )
        return row
    except Exception as exc:
        row["error"] = str(exc)
        raise
    finally:
        row["finished_at"] = time.time()
        write_json(directory / f"{name}.response.json", row)
