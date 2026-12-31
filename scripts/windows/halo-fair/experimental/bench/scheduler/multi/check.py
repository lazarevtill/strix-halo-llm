"""Verify the optional scheduler change and generate a C++17 CPU-only test."""
from hashlib import sha256
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent


def verify(data, expected, name):
    if sha256(data.encode()).hexdigest() != expected:
        raise ValueError(f"Unexpected {name}")
    return data


def section(text, start, end):
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) >= text.index(end):
        raise ValueError(f"Ambiguous source boundaries near {start!r}")
    return text[text.index(start):text.index(end)].rstrip()


def baseline(source):
    # Reconstruct the control in memory. Require every complete patched hunk,
    # including the idle reset, exactly once. No checkout files are changed.
    patch = verify((HERE / "multi-prefill.patch").read_text(encoding="utf-8"),
                   "4b6560a134f9555a1e3404811d3accb7913088678a66a29b105e9b1fa8644974", "patch")
    for hunk in re.split(r"^@@ .*? @@\n", patch, flags=re.M)[1:]:
        lines = hunk.splitlines(keepends=True)
        old = "".join(s[1:] for s in lines if s[0] != "+")
        new = "".join(s[1:] for s in lines if s[0] != "-")
        if source.count(new) != 1 or old in source:
            raise ValueError("Expected exactly one application of the multi-prefill patch")
        source = source.replace(new, old)
    return source


def fixture(source, template, expected):
    regions = [
        ("FIELDS", "    int mixed_cap = 0;", "    bool mtp_paused = false;"),
        ("ITERATE", "    void iterate(std::vector<server_slot> & slots", "    void abort_all_slots("),
        ("HEAD", "        const int32_t started = batch.size();", "            const auto add_prompt = [&]"),
        ("TAIL", "            if (rotate_prefill && plain && n_pending > 1 && (next_prefill || priority < slots.size()))",
         "    // see https://github.com/ggml-org/llama.cpp/pull/29969"),
    ]
    for name, start, end in regions:
        template = template.replace(f"@{name}@", section(source, start, end))
    return verify(template, expected, "scheduler regions or CPU fixture")


def generate(source, template):
    old = fixture(baseline(source), template, "2a9e2bdfc2b7c0739bddc81c8a198fc829bc39c4d82610d14b189d414dfad6c5")
    extra = (HERE / "multi-tests.inc").read_text(encoding="utf-8")
    marker = "    bool is_processing() const"
    template = template.replace(marker, """    int id_slot_donor = -1;
    bool shares_cells = false;
    bool unbatch = false;
    bool can_batch_with(server_slot & s) const { return !s.unbatch && !unbatch; }
""" + marker)
    marker = '    std::printf("pressure policy checks'
    template = template.replace(marker, extra + "\n" + marker)
    new = fixture(source, template, "df74242ff2a9ff0949b4be3239a56b461b0205ff5f05dbb5434ddc5b1e430e55")
    parser = section(source, "        mixed_wait = 0;\n        auto setting",
                     "        mtp_paused = false;\n        if (spec_mtp)")
    verify(parser, "084917845dbe715fee4a4f9fafd643fda91cf4d31e79da66a0639c080422b881", "startup parser")
    reset = section(source, "                next_prefill = 0;\n                short_turn = 0;",
                    "                return; // skip further processing")
    controls = (HERE / "controls.cpp.in").read_text(encoding="utf-8")
    for key, body in {
        "BASE_TEST": section(old, "struct Test {", "int checks ="),
        "FIELDS": section(source, "    int mixed_cap = 0;", "    bool mtp_paused = false;"),
        "PARSE": parser.replace("std::getenv(name)", "setting_input(name)"),
        "RESET": reset,
        "GATE": section(new, "        const int32_t started = batch.size();", "        if (!mixed) mixed_wait = 0;"),
    }.items():
        controls = controls.replace(f"@{key}@", body)
    code = new.replace("int main() {", "int exercise_multi() {") + "\n" + controls
    return verify(code, "cfcc88b3cf8eae26818d352debabb07ac50a40d80c1b7e12875854c70c11219d", "configuration, controls or combined test")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        raise SystemExit("Usage: check.py PATCHED_SOURCE_DIR [NEW_OUTPUT.cpp]")
    source = Path(sys.argv[1]) / "tools/server/server-context.cpp"
    code = generate(source.read_text(encoding="utf-8"), (HERE.parent / "policy.cpp.in").read_text(encoding="utf-8"))
    if len(sys.argv) == 3:
        output = Path(sys.argv[2])
        if output.exists():
            if output.read_bytes() != code.encode():
                raise SystemExit("Output already exists with different contents")
        else:
            with output.open("xb") as out:
                out.write(code.encode())
    print("Verified the optional patch, control, scheduler and CPU test source")
