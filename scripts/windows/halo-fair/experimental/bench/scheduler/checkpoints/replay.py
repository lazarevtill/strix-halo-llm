"""Replay only checkpoint retention from server-context.cpp, without a server or weights."""
from pathlib import Path
from hashlib import sha256
import csv
import sys

ROOT = Path(__file__).resolve().parent
PIN = "1427cf76f9a462e1b5ab015b3bf81120b6afed5e84e4522206e55292a517ec3d"
CSV = "3c1f510a5208e0b21ecd7d6e525fa98f7a5036b51def1ac10a3fb5bf9fbe8756"
FIXTURE = "689545938f4017517783df60f90b17cb5a7385f4f89e8f465defad9a3e138eec"
NAMES = ("stock", "forward", "replace", "spread")


def prune(source):
    start = source.index("    void create_checkpoint(")
    a = source.index("        const int id_task = slot.task->id;", start)
    b = source.index("        auto ckpt = std::make_shared<common_prompt_checkpoint>", a)
    chunk = source[a:b]
    if sha256(chunk.encode()).hexdigest() != PIN:
        raise ValueError("Checkpoint source changed")
    return chunk


def variants(chunk):
    tail = chunk.index("        while (slot.prompt.checkpoints.size()")
    move = chunk.index("        // replace an existing checkpoint")
    spacing, evict, refresh = chunk[:tail], chunk[tail:move], chunk[move:]
    forward = spacing.replace("int64_t next = n_tokens_new;", "int64_t prev = 0;").replace(
        "checkpoints.end(); it != slot.prompt.checkpoints.begin(); ) {\n                --it;",
        "checkpoints.begin(); it != slot.prompt.checkpoints.end(); ) {").replace(
        "cur.n_tokens + params_base.checkpoint_min_step <= next;",
        "cur.n_tokens >= prev + params_base.checkpoint_min_step;").replace(
        "next = cur.n_tokens;", "prev = cur.n_tokens;\n                ++it;")
    replace = spacing + refresh + evict
    spread = refresh + (ROOT / "spread.cpp.in").read_text(encoding="utf-8")
    return chunk, forward + evict + refresh, replace, spread


def generate(chunk):
    src = (ROOT / "replay.cpp.in").read_text(encoding="utf-8")
    cases = []
    select = []
    for i, (name, code) in enumerate(zip(NAMES, variants(chunk), strict=True)):
        fn = f"    void {name}(server_slot & slot, int64_t n_tokens_cur) {{\n"
        cases.append(fn + code.rstrip() + "\n    }\n")
        select.append(f"            case {i}: {name}(held,added); break;")
    return (src.replace("@POLICIES@", "\n".join(cases)).replace("@SELECT@", "\n".join(select))
            .replace("@COUNT@", str(len(cases))).replace("@HEADER@", ",".join(NAMES)))


def summarize(path):
    if sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != CSV:
        raise ValueError("Checkpoint replay differs from the measured grid")
    with path.open(encoding="utf8", newline="") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or []) != ("cap", "initial", "step", "turns", "branch", "depth", "user", *NAMES):
            raise ValueError("Column set")
        rows = [{k: int(v) for k, v in row.items()} for row in reader]
    from itertools import product
    grid = product((4, 8, 32), (1024, 16384, 131072), (320, 512, 2048, 8192),
                   (2048, 8192, 16384, 65536), (1, 2, 4), (4, 24), (1, 0))
    for r, (cap, start, step, branch, depth, turns, user) in zip(rows, grid, strict=True):
        if list(r.values())[:7] != [cap, start, step, turns, branch, depth, user]:
            raise ValueError("Unexpected fixture order")
        if not all(0 <= r[name] <= start + step * turns for name in NAMES) or r["stock"] != r["replace"]:
            raise ValueError("Unexpected retained depth")
    result = {}
    for cap in (4, 8, 32):
        batch = [r for r in rows if r["cap"] == cap]
        for name in NAMES:
            result[cap, name] = (sum(r[name] < r["stock"] for r in batch),
                                 sum(r[name] > r["stock"] for r in batch),
                                 sum(r[name] == r["initial"] + r["turns"] * r["step"] for r in batch),
                                 sum(r[name] for r in batch))
    return result


if __name__ == "__main__":
    if len(sys.argv) == 3:
        root, target = map(Path, sys.argv[1:])
        chunk = prune((root / "tools/server/server-context.cpp").read_text(encoding="utf-8"))
        fixture = generate(chunk).encode()
        if sha256(fixture).hexdigest() != FIXTURE:
            raise ValueError("Generated fixture drift")
        with target.open("xb") as out:
            out.write(fixture)
    elif len(sys.argv) in (1, 2):
        data = Path(sys.argv[1]) if len(sys.argv) == 2 else ROOT / "branches.csv"
        print("cap policy ahead behind no_hit total_gap")
        for key, row in summarize(data).items():
            print(*key, *row)
    else:
        raise SystemExit("Use replay.py SRC OUT.cpp or replay.py [CSV]")
