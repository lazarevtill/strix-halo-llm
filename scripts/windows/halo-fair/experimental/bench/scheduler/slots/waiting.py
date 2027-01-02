"""Extract the waiting loop from a verified, patched serving checkout."""
from hashlib import sha256
from pathlib import Path
import sys

PIN = "912c49da2010f615cd9de13ae96e8b6d5d0420732ce7f121f368f0b7b331c51a"


def generate(src):
    body = (src / 'tools/server/server-context.cpp').read_text(encoding='utf8')
    start = body.index("    void start_waiting_slots() {")
    end = body.index("    // save idle slots (except", start)
    loop = body[start:end].rstrip()
    if sha256(loop.encode()).hexdigest() != PIN:
        raise ValueError("Check the serving patch revision")
    test = Path(__file__).with_name("waiting.cpp.in").read_text(encoding="utf8")
    if test.count("@WAIT@") != 1:
        raise ValueError("Missing fixture marker")
    return test.replace("@WAIT@", loop)


if __name__ == "__main__":
    if len(sys.argv) == 3:
        data = generate(Path(sys.argv[1]))
        with Path(sys.argv[2]).open("xb") as out:
            out.write(data.encode("utf8"))
    elif len(sys.argv) == 2:
        if Path(sys.argv[1]).read_text(encoding="ascii").splitlines() != ["WAIT 912"]:
            raise ValueError("Incomplete waiting test")
        print("Passed all 912 waiting cases")
    else:
        raise SystemExit("Use waiting.py SRC OUT or waiting.py LOG")
