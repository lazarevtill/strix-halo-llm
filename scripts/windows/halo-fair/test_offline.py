"""Exercise the release and probe logic without a server, GPU or API keys."""

from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

import probe_support as probe
import release


class OfflineChecks(unittest.TestCase):
    def test_zip_integrity_and_extra_files(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / release.NAME
            with ZipFile(path, "x") as archive:
                for name, original in release.contents().items():
                    archive.writestr(
                        name,
                        original.read_bytes()
                        if name in release.PUBLIC
                        else b"MZfixture",
                    )
            digest = sha256(path.read_bytes()).hexdigest()
            release.verify(path, digest)
            with ZipFile(path, "a") as archive:
                archive.writestr("unexpected", b"")
            with self.assertRaisesRegex(ValueError, "digest"):
                release.verify(path, digest)
            with self.assertRaisesRegex(ValueError, "contents"):
                release.verify(path, sha256(path.read_bytes()).hexdigest())

    def test_experimental_zip_has_its_own_readme_and_cpu_checks(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / release.EXPERIMENTAL_NAME
            with ZipFile(path, "x") as archive:
                for name, original in release.contents(True).items():
                    archive.writestr(name, original.read_bytes() if name in release.PUBLIC else b"MZfixture")
            digest = sha256(path.read_bytes()).hexdigest()
            release.verify(path, digest, True)
            with self.assertRaisesRegex(ValueError, "contents"):
                release.verify(path, digest)

    def test_sensor_failures_are_unknown(self):
        self.assertEqual(probe.summarize_rows([], 0, 10)["status"], "missing")
        row = dict.fromkeys(probe.METRICS, "7")
        row.update(dict.fromkeys(probe.METRICS.values(), "0"))
        rows = [dict(row, unix_ms=t, adlx_ms=t) for t in (1000, 3000, 5000)]
        self.assertEqual(probe.summarize_rows(rows, 0, 6)["status"], "complete")
        rows[1]["adlx_ms"] = rows[0]["adlx_ms"]
        self.assertEqual(probe.summarize_rows(rows, 0, 6)["stale_pairs"], 1)
        for sample in rows:
            sample["usage_status"] = "1"
        result = probe.summarize_rows(rows, 0, 6)
        self.assertEqual(result["status"], "partial")
        self.assertIsNone(result["usage_pct"]["mean"])

    def test_markers_and_unpinned_prefix(self):
        with patch.object(
            probe, "tokens", side_effect=lambda m: len(m[0]["content"]) // 4
        ):
            cases = [probe.make_context(1400, i, "fixture") for i in range(4)]
        self.assertEqual(len({case["expected"]["session"] for case in cases}), 4)
        for case in cases:
            for marker in case["expected"].values():
                self.assertIn(marker, case["messages"][0]["content"])
            payload = probe.retrieval_payload(case["messages"])
            self.assertTrue(payload["cache_prompt"])
            self.assertNotIn("id_slot", payload)

    def test_stream_requires_a_complete_reply(self):
        event = {
            "choices": [{"delta": {"content": "ok"}, "finish_reason": "stop"}],
            "timings": {"predicted_n": 1},
        }
        frame = b"data: " + json.dumps(event).encode()
        with TemporaryDirectory() as directory:
            response = Mock()

            def run(name, frames):
                response.iter_lines.return_value = frames
                with patch.object(probe, "request", return_value=nullcontext(response)):
                    return probe.stream_request(
                        {}, Path(directory), name, threading.Barrier(1)
                    )

            self.assertEqual(run("complete", [frame, b"data: [DONE]"])["content"], "ok")
            with self.assertRaisesRegex(RuntimeError, "before"):
                run("truncated", [frame])


if __name__ == "__main__":
    unittest.main()
