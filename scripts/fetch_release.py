"""Install one upstream Linux or Apple Silicon archive beside its libraries."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tarfile
import tempfile
from urllib.request import urlopen
import zipfile

API = "https://api.github.com/repos/ggml-org/llama.cpp/releases/"
DOWNLOAD = "https://github.com/ggml-org/llama.cpp/releases/download/"
PLATFORMS = {
    "vulkan": r"(?:ubuntu|linux)-vulkan-x64",
    "cpu": r"(?:ubuntu|linux)(?:-cpu)?-x64",
    "macos": r"macos-(?:arm64|aarch64)",
}


def read(url):
    with urlopen(url, timeout=90) as response:
        return response.read()


def download(tag, asset):
    url = f"{DOWNLOAD}{tag}/{asset['name']}"
    if url != asset["browser_download_url"]:
        raise ValueError("Unexpected release URL")
    data = read(url)
    if len(data) != asset["size"]:
        raise ValueError("Incomplete release download")
    if asset.get("digest"):
        if "sha256:" + hashlib.sha256(data).hexdigest() != asset["digest"]:
            raise ValueError("Release SHA-256 mismatch")
    else:
        print("Upstream provides no digest. Checked size only.", file=sys.stderr)
    return data


def release(build, platform):
    for hop in range(2):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]*", build):
            raise ValueError("Invalid release tag")
        rel = json.loads(read(API + ("latest" if build == "latest" else "tags/" + build)))
        tag = rel["tag_name"]
        if (build != "latest" and tag != build) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]*", tag):
            raise ValueError("Unexpected release tag")
        pointers = [a for a in rel["assets"] if a["name"] == "nightly-tag.txt"]
        if not pointers:
            break
        if hop or len(pointers) != 1 or not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
            raise ValueError("Unexpected release pointer")
        build = download(tag, pointers[0]).decode("ascii").strip()
        if not re.fullmatch(r"b[0-9]+", build):
            raise ValueError("Invalid binary tag")
        print(f"{tag} -> {build}")
    pattern = r"[A-Za-z0-9._+-]*-" + PLATFORMS[platform] + r"\.(?:tar\.gz|zip)"
    assets = [a for a in rel["assets"] if re.fullmatch(pattern, a["name"])]
    if len(assets) != 1:
        raise ValueError(f"Expected one {platform} archive in {tag}")
    print(f"Downloading {assets[0]['name']}")
    return download(tag, assets[0])


def install(build, platform, dest, force):
    if (dest / "llama-server").exists() and not force:
        print(f"Keeping existing installation in {dest}")
        return
    data = release(build, platform)
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        archive = Path(tmp) / "download"
        archive.write_bytes(data)
        stage = Path(tmp) / "stage"
        if zipfile.is_zipfile(archive):
            with zipfile.ZipFile(archive) as package:
                package.extractall(stage)
        else:
            if not hasattr(tarfile, "data_filter"):
                raise RuntimeError("Install a Python 3 version with tarfile.data_filter")
            with tarfile.open(archive, "r:gz") as package:
                package.extractall(stage, filter="data")
        servers = list(stage.rglob("llama-server"))
        if len(servers) != 1 or servers[0].is_symlink() or not servers[0].is_file():
            raise ValueError("Expected one llama-server executable")
        files = list(servers[0].parent.iterdir())
        for entry in files:
            if not entry.is_file():
                raise ValueError(f"Unexpected archive entry {entry.name}")
            if entry.is_symlink() and (Path(os.readlink(entry)).name != os.readlink(entry) or
                                       entry.resolve().parent != entry.parent.resolve()):
                raise ValueError(f"Unexpected library link {entry.name}")
            if not force and os.path.lexists(dest / entry.name):
                raise FileExistsError(f"Choose a fresh directory to avoid replacing {entry.name}")
        for entry in files:
            if entry.name.startswith("llama-") and entry.suffix == "" and not entry.is_symlink():
                entry.chmod(entry.stat().st_mode | 0o111)
            entry.replace(dest / entry.name)
    print(f"Installed llama.cpp in {dest}. Check llama-server --version.")


if __name__ == "__main__":
    build, platform, directory, replace = sys.argv[1:]
    install(build, platform, Path(directory), replace == "1")
