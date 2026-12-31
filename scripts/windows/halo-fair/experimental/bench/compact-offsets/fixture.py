"""Regenerate only the two C++ source fixtures in a fresh directory. Requires Git."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent


def fixtures(compact, extra, original, limit16, limit80):
    def text(file):
        return file.read_text(encoding="utf8")

    checks = text(compact/"checks.inc").replace("y.n_new<=16", "y.n_new<=80")
    checks = checks.replace("void check(){", '#include "extra.inc"\n#include "offset_checks.inc"\nvoid check(){')
    checks = checks.replace('    printf("PASS mode=', '''    GGML_ASSERT(counts.compact+counts.dense==counts.cases);
    unsigned extra=threshold_checks();
    unsigned phases=offset_checks();
    printf("PASS mode=''')
    checks = checks.replace("compact=%u dense=%u", "threshold=%u offsets=%u")
    checks = checks.replace("counts.cases,counts.compact,counts.dense", "counts.cases,extra,phases")
    driver = text(compact/"test.cpp").split("int main(", 1)[0] + '#include "mask-cases.inc"\n'
    common = {name: text(extra/name) for name in ("extra.inc", "offset_checks.inc", "mask-cases.inc")}
    common.update({"shim.inc": text(compact/"shim.inc"), "checks.inc": checks, "candidate.inc": limit80})
    return {
        "paired": {**common, "base.inc": limit16, "test.cpp": driver},
        "replay": {**common, "base.inc": original, "test.cpp": "#define REPLAY_ONLY 1\n"+driver},
    }


def verify_sources(files, meta):
    for role, src in files.items():
        if {k: sha256(s.encode()).hexdigest() for k, s in src.items()} != meta["builds"][role]["files"]:
            raise ValueError("Reconstructed fixture mismatch in " + role)


def materialize(source, output, bench, root=HERE):
    meta = json.loads((root/"runs.json").read_text(encoding="utf8"))
    compact = bench/"compact"
    cpu = runpy.run_path(str(compact/"verify.py"))
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        cpu["reproduce"](source.resolve(), work, False)
        host = work/cpu["meta"]["source"]
        patch = work/"compact80.patch"
        patch.write_bytes(cpu["normalized"](root/patch.name))
        subprocess.run(["git", "apply", patch.name], cwd=work, check=True)
        if cpu["digest"](host) != meta["host80_sha256"]:
            raise ValueError("Unexpected patched source")
        files = fixtures(compact, root, (work/"base.inc").read_text(encoding="utf8"),
                         (work/"candidate.inc").read_text(encoding="utf8"), cpu["extract"](host, True))
    verify_sources(files, meta)
    output.mkdir()
    for role, src in files.items():
        (output/role).mkdir()
        for name, text in src.items():
            (output/role/name).write_bytes(text.encode())


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--bench", type=Path, default=HERE.parent)
    args = cli.parse_args()
    materialize(args.source, args.out, args.bench)
    print("Matched both archived source manifests. No compiler invoked.")
