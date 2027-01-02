"""Exercise the pinned text checkpoint decisions without loading a server."""
import csv
import hashlib
import itertools
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = "0be126f6c54790ced59d23ecde07b6e21d0e9b81"
BLOCKS = {"PRUNE": (3027, 3079), "BREAK": (4872, 4901), "EARLY": (4909, 4913),
          "OLD": (4933, 4937), "VALID": (4943, 4956)}
HEADER = "length,batch,ubatch,cap,step,layout,tail,old_count,new_count,batches,stock,trial"


def generate(path):
    data = path.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() != SOURCE:
        raise ValueError("Wrong server-context.cpp revision")
    lines = data.decode().splitlines()
    template = (HERE / "tail.cpp.in").read_text(encoding="utf8")
    for name, (start, end) in BLOCKS.items():
        marker = f"@{name}@"
        if template.count(marker) != 1:
            raise ValueError(f"Missing or duplicated marker {marker}")
        template = template.replace(marker, "\n".join(lines[start - 1:end]))
    return template


def inputs():
    for (batch, ub), length, cap, step, layout, tail in itertools.product(
            ((512, 128), (1024, 256), (2048, 512)),
            (4096, 16384, 32768, 131072, 524288, 1000000), (3, 4, 8),
            (4096, 8192, 16384), range(3),
            (32, 128, 132, 133, 256, 260, 261, 512, 516, 517, 1024, 4096, 8192, 16384, 32768, 65536)):
        if tail + 128 < length:
            yield (length, batch, ub, cap, step, layout, tail)


def check(path):
    counts = {k: [0, 0] for k in (3, 4, 8)}
    with path.open(encoding="ascii", newline="") as f:
        reader = csv.reader(f)
        if next(reader) != HEADER.split(","):
            raise ValueError("Wrong header")
        for key, row in zip(inputs(), reader, strict=True):
            vals = tuple(map(int, row))
            size, batch, ub, cap, step, layout, tail = key
            old, new, batches, stock, trial = vals[7:]
            if vals[:7] != key or not (0 <= old <= new <= min(cap, old + 1)):
                raise ValueError(f"Wrong row at {key}")
            if not ((size + batch - 1) // batch <= batches <= size // batch + layout + 5
                    and 0 <= stock <= trial <= size - tail):
                raise ValueError(f"Bad batch count or restore point at {key}")
            if trial > stock and (new == old or trial > size - step - batch or tail <= ub + 4):
                raise ValueError(f"Inconsistent restore point at {key}")
            counts[cap][0] += 1
            counts[cap][1] += trial > stock
    if counts != {3: [2322, 0], 4: [2322, 246], 8: [2322, 618]}:
        raise ValueError("Result distribution changed")
    return counts


if __name__ == "__main__":
    if len(sys.argv) == 3:
        root, destination = map(Path, sys.argv[1:])
        code = generate(root / "tools/server/server-context.cpp")
        with destination.open("xb") as f:
            f.write(code.encode())
    elif len(sys.argv) == 2:
        print(check(Path(sys.argv[1])))
    else:
        raise SystemExit("Use tail.py SRC OUT.cpp or tail.py CSV")
