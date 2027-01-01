"""Check the exact patch chain, with optional pre-overlay or post-overlay source comparison."""
from hashlib import sha256
import json
from pathlib import Path
import re

PARENT = "b9b6d7cbc986d83ba5ee7bef541ca5707174ff07a8abd2c4883bbaaaa0cfad01"
DELTA = "a2b37025607cda7f5ea22b64a5af72c21b492c6b66356fdf604523b37a11eb7d"
PATCHES = {
    "spans.patch": "8c60939ca36802bc15d25cad9484982c7a53c297a74afebfb11191a455f024f3",
    "spans-fixture.patch": "bd306059d5c19f20f3766bec676206989f555dab56d1a4e7e5f0f169cbae657f",
}


def check(ok, label):
    if not ok:
        raise ValueError(label)


def digest(path):
    return sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def object_hash(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def upstream(bench):
    parent = json.loads((bench/"prefill/runs.json").read_bytes())
    source = parent["source"]
    check(object_hash(source) == PARENT, "Parent revision, trees or patch mapping")
    for name, pin in source["patches"].items():
        base = bench/"prefill" if name.startswith("prefill") else bench.parents[1]
        check(digest(base/name) == pin, "Parent patch " + name)
    return parent


def overlay(source, block, reverse=False):
    """No filesystem mutations. Require each line and offset, including the hunk context."""
    lines = source.splitlines(True)
    shift = end = 0
    for hunk in re.split(r"(?m)^@@ ", block)[1:]:
        header, *body = hunk.splitlines(True)
        pos, old, dest, new = map(int, re.match(r"-(\d+),(\d+) \+(\d+),(\d+) @@", header).groups())
        before = [line[1:] for line in body if line[0] in " -"]
        after = [line[1:] for line in body if line[0] in " +"]
        if reverse:
            before, after, pos, dest, old, new = after, before, dest, pos, new, old
        start = dest - 1
        check(start >= end and dest == pos + shift and (len(before), len(after)) == (old, new)
              and lines[start:start+old] == before, f"Wrong hunk at {pos}")
        lines[start:start+old] = after
        shift += new-old
        end = start+new
    return "".join(lines)


def sources(root, bench, delta, before=None, after=None):
    parent = upstream(bench)
    check(object_hash(delta) == DELTA, "Source manifest")
    seen = set()
    for name, pin in PATCHES.items():
        path = root/name
        check(digest(path) == pin, name)
        for section in re.split(r"(?m)^diff --git ", path.read_text(encoding="utf-8"))[1:]:
            f = section.splitlines()[0].split()[0][2:]
            check(f not in seen and f in delta, "Unexpected patch target")
            seen.add(f)
            for reverse, folder in ((False, before), (True, after)):
                if folder is not None:
                    check(digest(folder/f) == delta[f][int(reverse)], "Wrong input " + f)
                    out = overlay((folder/f).read_text(encoding="utf-8"), section, reverse)
                    check(sha256(out.encode()).hexdigest() == delta[f][int(not reverse)], "Output " + f)
    check(seen == set(delta), "Patch coverage")
    return parent
