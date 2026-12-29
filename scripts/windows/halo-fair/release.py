"""Create or verify a Halo Fair Windows archive. No inference or network calls."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
NAME = "halo-fair-13733.4.1-win64-vulkan.zip"
TOOLS = (
    "llama-server.exe",
    "llama-server-impl.dll",
    "llama-bench.exe",
    "llama-bench-impl.dll",
    "test-backend-ops.exe",
    "ggml.dll",
    "ggml-base.dll",
    "ggml-cpu.dll",
    "ggml-vulkan.dll",
    "llama.dll",
    "llama-common.dll",
    "mtmd.dll",
)
PUBLIC = ("parallel.json", "revision.txt", "run.ps1", "README.md")
NOTICES = (
    "LICENSE",
    "licenses/LICENSE-jsonhpp",
    "licenses/LICENSE-shaderc",
    "vendor/cpp-httplib/LICENSE",
    "vendor/wuffs/LICENSE",
    "vendor/hash/rotate-bits/LICENSE.md",
    "vendor/hash/sha256/LICENSE",
    "vendor/hash/xxhash/LICENSE",
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def contents():
    files = {name: HERE / name for name in PUBLIC}
    files["LICENSE"] = HERE.parents[2] / "LICENSE"
    for name in TOOLS:
        files["bin/" + name] = HERE / "build" / "bin" / name
    for name in NOTICES:
        files["upstream/" + name] = HERE / "src" / name
    return files


def verify(path, checksum):
    digest = sha256(path.read_bytes()).hexdigest()
    require(digest == checksum, "Archive digest differs from the trusted manifest")
    with ZipFile(path) as bundle:
        require(
            sorted(bundle.namelist()) == sorted(contents()),
            "Unexpected archive contents",
        )
        require(bundle.testzip() is None, "Corrupt ZIP member")
        for name in PUBLIC:
            actual = bundle.read(name).replace(b"\r\n", b"\n")
            require(actual == (HERE / name).read_bytes().replace(b"\r\n", b"\n"), name)
        for name in TOOLS:
            require(bundle.read("bin/" + name).startswith(b"MZ"), name)
        profile = json.loads(bundle.read("parallel.json"))
        args = profile["args"]
        slots = int(args[args.index("-np") + 1])
        window = int(args[args.index("--kv-unified-per-slot") + 1])
        require(slots == 4 and window == 1048576 and "-kvu" in args, "Slot profile")
        require(int(args[args.index("-c") + 1]) == slots * window, "KV capacity")
        require(profile["env"]["LLAMA_HALO_MIXED_BATCH"] == "512", "Mixed batch")
    print(f"Verified {path.name} for {slots} slots of {window:,} tokens")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory for the Windows ZIP")
    parser.add_argument(
        "--pack", action="store_true", help="Create a NEW archive from a local build"
    )
    args = parser.parse_args()
    archive = args.directory / NAME
    if args.pack:
        files = contents()
        for path in files.values():
            require(path.is_file() and path.stat().st_size > 0, str(path))
        args.directory.mkdir(exist_ok=True, parents=True)
        with ZipFile(archive, "x", ZIP_DEFLATED, compresslevel=9) as bundle:
            for name, path in files.items():
                bundle.write(path, name)
        digest = sha256(archive.read_bytes()).hexdigest()
        verify(archive, digest)
        print(f"{digest}  {NAME}")
    else:
        digest, name = (HERE / "SHA256SUMS").read_text(encoding="ascii").split()
        require(name == NAME, "Unexpected manifest entry")
        verify(archive, digest)


if __name__ == "__main__":
    main()
