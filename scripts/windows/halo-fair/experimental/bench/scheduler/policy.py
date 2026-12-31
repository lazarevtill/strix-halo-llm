"""Generate the CPU scheduler test from a prepared checkout. No inference or downloads."""
from hashlib import sha256
from pathlib import Path
import sys

EXPECTED = "2a9e2bdfc2b7c0739bddc81c8a198fc829bc39c4d82610d14b189d414dfad6c5"

def extract(source, template):
    sections = [
        ("FIELDS", "    int mixed_cap = 0;", "    bool mtp_paused = false;"),
        ("ITERATE", "    void iterate(std::vector<server_slot> & slots", "    void abort_all_slots("),
        ("HEAD", "        const int32_t started = batch.size();", "            const auto add_prompt = [&]"),
        ("TAIL", "            if (rotate_prefill && plain && n_pending > 1 && (next_prefill || priority < slots.size()))",
         "    // see https://github.com/ggml-org/llama.cpp/pull/29969"),
    ]
    for name, start, end in sections:
        tag = f"@{name}@"
        if any(text.count(key) != 1 for text, key in [(source, start), (source, end), (template, tag)]):
            raise ValueError(f"Unexpected {name} boundary")
        section = source[source.index(start):source.index(end)].rstrip()
        if not section or "llama_decode(" in section:
            raise ValueError(f"Unexpected {name} content")
        template = template.replace(tag, section)
    if sha256(template.encode()).hexdigest() != EXPECTED:
        raise ValueError("Scheduler fixture differs from the verified source")
    return template

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: policy.py SRC OUTPUT.cpp")
    root, target = map(Path, sys.argv[1:])
    code = extract((root / "tools/server/server-context.cpp").read_text(encoding="utf-8"),
                   Path(__file__).with_name("policy.cpp.in").read_text(encoding="utf-8"))
    if target.exists():
        if target.read_bytes() != code.encode():
            raise SystemExit("Output already exists with different contents")
    else:
        with target.open("xb") as out:
            out.write(code.encode())
    print("Verified the scheduler fixture")
