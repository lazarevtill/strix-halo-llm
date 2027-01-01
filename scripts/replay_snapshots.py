"""Replay two fixed public Git histories locally. No checkout, inference or network calls."""
import argparse
from collections import deque
from os.path import commonprefix
from pathlib import Path
import subprocess

from four_snapshots import distinct_bytes, split_four
from shared_context import advance_snapshot, split_snapshots

# Each row contains the label, snapshot count, unmatched bytes by filename and
# with unchanged files first, then the count of better and worse snapshots.
GUIDE = ("9ff7f8d2c9de5d2367592e3065099a29edd5643e", 116, {
    "": ("Field guide repo", 111, 66049477, 30180686, 94, 14),
})
UPSTREAM = ("f1abd29bce8675f9c57a8d970e8a520b37f87b2a", 160, {
    "tools/server": ("Server", 11, 15613468, 14668935, 4, 6),
    "ggml/src/ggml-vulkan": ("Vulkan", 19, 43774828, 36630727, 10, 8),
    "common": ("Common code", 21, 24449682, 24764754, 8, 12),
    "tools/llama-bench": ("Benchmark", 2, 206090, 216999, 0, 1),
    "examples": ("Examples", 2, 697547, 697719, 0, 1),
    "tests": ("Tests", 57, 145648105, 93516237, 33, 23),
})

# Four-version windows, improvements, grouped bytes and paired bytes.
FOUR = {
    "Field guide repo": (108, 38, 107511047, 106881807),
    "Server": (8, 0, 22601515, 22601515),
    "Vulkan": (16, 8, 98341971, 92504940),
    "Common code": (18, 5, 46382473, 46229535),
    "Benchmark": (0, 0, 0, 0),
    "Examples": (0, 0, 0, 0),
    "Tests": (54, 10, 271264573, 270434082),
}


# Windows, strict reductions, previous distinct bytes and optimal distinct bytes.
EDITS = {
    3: {
        "Field guide repo": (109, 88, 97649285, 96066473),
        "Server": (9, 3, 22932282, 22863887),
        "Vulkan": (17, 10, 84925924, 78628662),
        "Common code": (19, 12, 45861713, 45425964),
        "Benchmark": (0, 0, 0, 0),
        "Examples": (0, 0, 0, 0),
        "Tests": (55, 21, 260831129, 259193453),
    },
    4: {
        "Field guide repo": (108, 92, 106881807, 105256214),
        "Server": (8, 4, 22601515, 22274309),
        "Vulkan": (16, 13, 92504940, 89279458),
        "Common code": (18, 11, 46229535, 45752033),
        "Benchmark": (0, 0, 0, 0),
        "Examples": (0, 0, 0, 0),
        "Tests": (54, 30, 270434082, 268476540),
    },
}

def history(repo, project):
    def git(*args, data=None):
        return subprocess.check_output(["git", "-C", repo, *args], input=data)

    tip, count, folders = project
    commits = git("rev-list", "--reverse", "--first-parent", f"--max-count={count}", tip).decode().splitlines()
    if len(commits) != count:
        raise ValueError("Incomplete history. Fetch the required commits first.")
    guide = project is GUIDE
    extensions = (".md .py .ps1 .sh .cpp .h .js .ts .css .html" if guide else
                  ".h .hpp .c .cpp .comp .glsl .py .js .ts .ps1 .sh").split()
    states = []
    for commit in commits:
        state = {}
        paths = [] if guide else list(folders)
        for line in git("ls-tree", "-rlz", commit, "--", *paths).split(b"\0"):
            if not line:
                continue
            meta, path = line.split(b"\t", 1)
            mode, _, key, size = meta.split()
            name = path.decode()
            if (mode in (b"100644", b"100755") and Path(name).suffix in extensions
                    and (not guide or int(size) <= 100000)):
                state[name] = key
        states.append(state)
    keys = sorted({key for state in states for key in state.values()})
    packed = git("cat-file", "--batch", data=b"\n".join(keys) + b"\n")
    text, start = {}, 0
    for key in keys:
        end = packed.index(b"\n", start)
        digest, kind, length = packed[start:end].split()
        start = end + 1 + int(length)
        if key != digest or kind != b"blob" or packed[start:start+1] != b"\n":
            raise ValueError("Invalid Git blob stream")
        text[key] = packed[end+1:start].decode()
        start += 1
    for state in states:
        yield {p: text[k] for p, k in state.items()}


def compare(states, folder):
    previous, last = {}, ["", ""]
    count = win = loss = 0
    total = [0, 0]
    for state in states:
        files = {p: text for p, text in state.items() if not folder or p.startswith(folder + "/")}
        if files == previous:
            continue
        _, plain = advance_snapshot({}, files)
        previous, ordered = advance_snapshot(previous, files)
        if previous != files:
            raise ValueError("Snapshot changed")
        sizes = []
        for i, block in enumerate((plain, ordered)):
            shared = commonprefix([last[i], block])
            n = len(block[len(shared):].encode())
            sizes.append(n)
            total[i] += n
            last[i] = block
        count += 1
        win += sizes[1] < sizes[0]
        loss += sizes[1] > sizes[0]
    return count, *total, win, loss


def compare_four(states, folder):
    return compare_windows(states, folder, 4, edits=False)


def compare_windows(states, folder, width, *, edits=True):
    jobs = deque(maxlen=width)
    count = improved = original = paired = changed = 0
    for state in states:
        current = {k: v for k, v in state.items() if not folder or k.startswith(folder + "/")}
        if current == (jobs[-1] if jobs else {}):
            continue
        jobs.append(current)
        changed += 1
        if len(jobs) < width:
            continue
        if edits and width == 4:
            shared, old = split_four(jobs)
        else:
            shared, old = split_snapshots(jobs, group_related=True)
        if edits:
            same, new = split_snapshots(jobs, align_edits=True)
        else:
            same, new = split_four(jobs)
        prefix = len(shared.encode("utf-8"))
        prior = prefix + distinct_bytes(old)
        after = prefix + distinct_bytes(new)
        if shared != same or after > prior:
            raise ValueError("Grouping increased the number of distinct bytes")
        count += 1
        improved += after < prior
        original += prior
        paired += after
    return changed, count, improved, original, paired


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=["guide", "upstream"])
    parser.add_argument("repo", type=Path, help="Path to the local Git repository")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--edits", type=int, choices=(3, 4), help="Check exact text prefix ordering")
    mode.add_argument("--four", action="store_true", help="Compare overlapping groups of four revisions")
    args = parser.parse_args()
    project = GUIDE if args.project == "guide" else UPSTREAM
    states = list(history(args.repo, project))
    for folder, (name, *expected) in project[2].items():
        if args.edits:
            result = compare_windows(states, folder, args.edits)
            expected = [expected[0], *EDITS[args.edits][name]]
        elif args.four:
            result = compare_four(states, folder)
            expected = [expected[0], *FOUR[name]]
        else:
            result = compare(states, folder)
        print(name, *result)
        if list(result) != expected:
            raise SystemExit(f"Unexpected snapshot totals for {name}")
