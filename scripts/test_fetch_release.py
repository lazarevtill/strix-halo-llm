"""Offline fixtures for upstream Linux and macOS releases."""
import hashlib
import io
import json
import os
from pathlib import Path
import tarfile
import tempfile
import unittest
import zipfile
from unittest.mock import patch

import fetch_release as fetch


class Upstream(unittest.TestCase):
    def setUp(self):
        self.data = {}
        mock = patch.object(fetch, "read", side_effect=self.data.__getitem__)
        mock.start()
        self.addCleanup(mock.stop)

    def fixture(self, tag, name, content, latest=False):
        url = f"{fetch.DOWNLOAD}{tag}/{name}"
        self.data[url] = content
        self.data[fetch.API + ("latest" if latest else "tags/" + tag)] = json.dumps({
            "tag_name": tag, "assets": [dict(name=name, browser_download_url=url,
                size=len(content), digest="sha256:" + hashlib.sha256(content).hexdigest())]})
        return url

    def test_platforms(self):
        self.fixture("v1.2.3", "nightly-tag.txt", b"b123\n", True)
        for platform, suffix in [("cpu", "ubuntu-x64.tar.gz"), ("macos", "macos-arm64.tar.gz"),
                                 ("vulkan", "ubuntu-vulkan-x64.zip")]:
            url = self.fixture("b123", "llama-b123-bin-" + suffix, b"archive")
            self.assertEqual(fetch.release("latest", platform), b"archive")
            self.data[url] = b"corrupt"
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                fetch.release("b123", platform)
        with self.assertRaisesRegex(ValueError, "Expected one"):
            fetch.release("b123", "cpu")
        self.fixture("v1.2.3", "nightly-tag.txt", b"../invalid", True)
        with self.assertRaisesRegex(ValueError, "Invalid binary"):
            fetch.release("latest", "cpu")

    def test_pinned_zip(self):
        blob = io.BytesIO()
        with zipfile.ZipFile(blob, "w") as archive:
            archive.writestr("bin/llama-server", b"fixture")
        self.fixture("b123", "llama-b123-bin-linux-cpu-x64.zip", blob.getvalue())
        with tempfile.TemporaryDirectory() as dest:
            fetch.install("b123", "cpu", Path(dest), False)
            self.data.clear()
            fetch.install("latest", "cpu", Path(dest), False)
            self.assertEqual((Path(dest) / "llama-server").read_bytes(), b"fixture")

    @unittest.skipIf(os.name == "nt", "Unix library symlinks")
    def test_library_links(self):
        blob = io.BytesIO()
        with tarfile.open(fileobj=blob, mode="w:gz") as tar:
            for filename in ("llama-server", "libggml.so.1"):
                entry = tarfile.TarInfo("build/" + filename)
                entry.size = 1
                tar.addfile(entry, io.BytesIO(b"x"))
            link = tarfile.TarInfo("build/libggml.so")
            link.type, link.linkname = tarfile.SYMTYPE, "libggml.so.1"
            tar.addfile(link)
        self.fixture("b123", "llama-b123-bin-ubuntu-vulkan-x64.tar.gz", blob.getvalue())
        with tempfile.TemporaryDirectory() as dest:
            fetch.install("b123", "vulkan", Path(dest), False)
            self.assertTrue(os.access(Path(dest) / "llama-server", os.X_OK))
            library = Path(dest) / "libggml.so"
            self.assertTrue(library.is_symlink())
            self.assertEqual(library.read_bytes(), b"x")


if __name__ == "__main__":
    unittest.main()
