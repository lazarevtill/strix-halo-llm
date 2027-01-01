"""Build the exact CPU source fixture in a new directory. Python 3.10+, no compiler."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
SOURCE = "src/llama-memory-hybrid-idx.cpp"
UPSTREAM = "f5057fcef3b05944301e7404f0cd960bd341e2d3d71c3a8719946c04ecf435a4"
DEPS = {
    "compact/compact.patch": "669db149ff1525f19648fc17ffa55a8ff9043acfe0ac436239f71d1689e24bdb",
    "compact-offsets/compact80.patch": "d6eb8ea2cce76d7971fada58535c6484196bde39ea4acc6111c9f46415e55ed4",
    "compact/test.cpp": "243dde21a98482cb20b92110197c4b9db84ca80d6ad7d5618a893a7276fe81a8",
    "compact/shim.inc": "b04320b9f440ecaa1682c8dd5ffdca9461ac19a0a498d343450453bc25a7d21e",
}
LOCAL = {
    "limit.patch": "f9fda502c738e5394bcd6f9b24113efd295893da174d69b3419cd741d8859e7c",
    "pool-end.patch": "ad0924d03b1444eb471afccecaae512d1c4accacb540fc781a2f2ff9dabe9533",
    "cases.inc": "33cf5c7a7527c12f9500b5ca180f704bdd9e9af98e23152b4c3b63e5992cb4a7",
}
FILES = {
    "base.inc": "2d155e469bf2809f3569fa2878ae42c95df44d30e76798dacaa7160f5d3ea920",
    "candidate.inc": "12592756dfc6af3a1bb90eabb2ae87589c703cd84a51c630d41d813bb76d77e4",
    "shim.inc": DEPS["compact/shim.inc"],
    "test.cpp": "46defcaee89242196e4234102b4e8a3b125d987bb6f854bf44fcb00ccff2d3d1",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(text):
    return sha256(text.encode("utf-8")).hexdigest()


def pinned(path, expected):
    text = path.read_text(encoding="utf-8")
    require(digest(text) == expected, "Source mismatch in " + path.name)
    return text


def apply(source, patch):
    """Only fixed single-file patches at their stated offsets, with LF line endings."""
    lines = source.splitlines(True)
    blocks = re.split(r"(?m)^@@ ", patch)
    require(len(blocks) > 1 and blocks[0].endswith(f"--- a/{SOURCE}\n+++ b/{SOURCE}\n"), "Patch target")
    shift = end = 0
    for block in blocks[1:]:
        head, *body = block.splitlines(True)
        pos, take, dest, put = map(int, re.match(r"-(\d+),(\d+) \+(\d+),(\d+) @@", head).groups())
        before = [s[1:] for s in body if s[0] in " -"]
        after = [s[1:] for s in body if s[0] in " +"]
        start = dest - 1
        require(dest == pos + shift and start >= end and (take, put) == (len(before), len(after))
                and lines[start:start+take] == before, f"Patch context at {pos}")
        lines[start:start+take] = after
        shift += put - take
        end = start + put
    return "".join(lines)


def recipe(bench, root=HERE):
    parts = {k: pinned(bench/k, v) for k, v in DEPS.items()}
    parts.update({k: pinned(root/k, v) for k, v in LOCAL.items()})
    parts["test.cpp"] = parts["compact/test.cpp"].split("void bench(", 1)[0] + parts["cases.inc"]
    require(digest(parts["test.cpp"]) == FILES["test.cpp"], "Driver mismatch")
    return parts


def excerpt(text):
    a = text.index("static uint32_t kpool_compact_limit()")
    b = text.index("bool llama_memory_hybrid_idx::kpool_shared_update(")
    c = text.index("void llama_memory_hybrid_idx_context::kpool_build_state(")
    require(a < b < c, "Unexpected source layout")
    return text[a:b] + text[c:]


def materialize(source, out, bench):
    parts = recipe(bench)
    host = pinned(source/SOURCE, UPSTREAM)
    for patch, expected in (
        ("compact/compact.patch", "944ceb6fae85893873a3379a72345e23aefa76e46eef7b0ce88af1a6d5e11a66"),
        ("compact-offsets/compact80.patch", "75a174d4bf3bdb75bded84ad761283f4fa2cf2839b3ee28d0c73e2a1b9a6f6b6"),
    ):
        host = apply(host, parts[patch])
        require(digest(host) == expected, "Source after " + patch)
    base = apply(host, parts["limit.patch"])
    changed = apply(base, parts["pool-end.patch"])
    files = {"base.inc": excerpt(base), "candidate.inc": excerpt(changed),
             "shim.inc": parts["compact/shim.inc"], "test.cpp": parts["test.cpp"]}
    require({k: digest(v) for k, v in files.items()} == FILES, "Fixture mismatch")
    out.mkdir()
    for name, text in files.items():
        (out/name).write_bytes(text.encode("utf-8"))


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--bench", type=Path, default=HERE.parent)
    args = cli.parse_args()
    materialize(args.source, args.out, args.bench)
    print("Verified all four generated files. No compiler invoked.")
