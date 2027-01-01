"""Build full source units for the CPU integration probe without editing the upstream tree."""
import argparse
import hashlib
from pathlib import Path
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
REV = "fa786e7e98e32a671afe3bdae7fefb98f21f2d8c"
HOST = "e4f378776f5709aae1cf813f39e7c79f86df3bd6f2f42022c6739dfa3812e2e0"
BEFORE = "ee818c077cd03b4bc513bb51ce3700f1c332a6b726a44601a6fc3f097654936c"
AFTER = "c70cdcad2282e4687743def22474161aae5761088e89ac1a3981f670a0172abb"
MARKER = "    st.n_new_g = std::max({st.n_new, 1u, std::min({bound, kpool_pad(st.n_pool_real) - 1, n_pool_max})});"
HOOK = "\n    extern void bm_observe(unsigned,bool,unsigned);\n    bm_observe(limit, st.compact, st.n_new);"


def fixture(bench):
    helper = bench / "pool-end" / "fixture.py"
    if hashlib.sha256(helper.read_text(encoding="utf-8").encode()).hexdigest() != (
        "06f5c4e1adbd29fd23b303696e2cdaed67c445a3dc0a0a116d302b12decab2ce"
    ):
        raise ValueError("Unexpected pool-end source recipe")
    return runpy.run_path(str(helper))


def generate(source, out, bench):
    f = fixture(bench)
    require, apply = f["require"], f["apply"]
    parts = f["recipe"](bench)
    rev = subprocess.check_output(["git", "-C", source, "rev-parse", "HEAD"], text=True)
    require(rev.strip() == REV, "Use the pinned upstream revision")
    subprocess.run(["git", "-C", source, "diff", "--quiet", "HEAD", "--"], check=True)
    code = f["pinned"](source / f["SOURCE"], f["UPSTREAM"])
    for patch in ("compact/compact.patch", "compact-offsets/compact80.patch", "limit.patch"):
        code = apply(code, parts[patch])
    files = {"host.cpp": f["pinned"](HERE / "host.cpp", HOST)}
    for name, data, pin in (("a", code, BEFORE), ("b", apply(code, parts["pool-end.patch"]), AFTER)):
        require(f["digest"](data) == pin and data.count(MARKER) == 1, "Input source " + name)
        files[name + ".cpp"] = data
        files["trace-" + name + ".cpp"] = data.replace(MARKER, MARKER + HOOK)
    out.mkdir()
    for name, data in files.items():
        (out / name).write_bytes(data.encode())
    print("Generated two normal and two traced sources plus the probe. No build or test run.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--bench", type=Path, default=HERE.parent)
    args = cli.parse_args()
    generate(args.source, args.out, args.bench)
