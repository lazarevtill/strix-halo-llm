# Removing a CPU pool-end copy

When a batch has one query per sequence, the CPU walks every visible pool to fill the inputs. The [patch](pool-end.patch) removes a second array of end positions. In this synthetic test the median elapsed time for that fill fell **25.88% at limit 16** and **25.98% at limit 80**. The limit controls inline marks. Both versions within a pair use the same limit.

For 256 total queries the median reductions were 6.79% and 10.57%. The short, wide case at limit 16 was **0.20% slower** overall. Its sign reversed with order. Of 528 narrow pairs, 3 were slower after the change. Of 528 wide pairs, 87 were slower.

[Results by length and order](results.md) · [All 1,056 pairs](timings.csv) · [Checks and coverage](runs.json)

## What changed

A builds a vector of final positions every time `set_input_kpool` runs. B counts the real pools, keeps the same sequence offsets and searches the sorted pool indices using the last cell of each complete pool. The rank path still caps by the number of pools in that sequence. At four cells per pool, a million complete pools would require about 4 MB of position writes per fill in A. B trades those writes and the temporary allocation for indirect loads during position searches. Large masks and many searches can reduce the benefit.

Only the CPU input fill is timed. The fixture retains state and preallocates outputs. It excludes layout preparation, state construction, allocation of outputs, comparisons, device transfers and inference. These elapsed times cannot predict server throughput, first-token latency or multi-user scheduling. The two limits ran in different process windows. Use the within-limit A/B comparisons.

## Reproduce or verify

Run from this directory with Python 3.10 or newer. The archive check uses the sibling [compact](../compact/) and [compact-offsets](../compact-offsets/) source files. It checks digests, all 66 shapes at both limits, padding, fresh marks, repeat counts, timing order, coverage and regenerated tables. It needs no checkout, binary, model or GPU.

```powershell
python -IB -X utf8 verify.py
```

For a new source fixture, supply an unmodified [upstream checkout](https://github.com/ggml-org/llama.cpp/commit/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c). [fixture.py](fixture.py) reads one C++ file, applies the [compact patch](../compact/compact.patch), [capacity patch](../compact-offsets/compact80.patch) and [limit selector](limit.patch) in memory, then applies [the measured change](pool-end.patch) to B alone. It checks all four generated files against the measured hashes before creating a new directory. Runtime excerpts follow the [upstream license](https://github.com/ggml-org/llama.cpp/blob/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c/LICENSE).

Use an x64 Developer PowerShell with the Windows SDK. The recorded compiler was MSVC 14.44.35207. Allow several GiB of free memory. Use a disposable shell and a fresh output directory.

```powershell
python -IB fixture.py ../llama.cpp work
if ($LASTEXITCODE) { throw "Fixture mismatch" }
Push-Location work
try {
    cl.exe /nologo /TP /std:c++17 /MD /O2 /Ob2 /DNDEBUG /EHsc /bigobj /utf-8 /D_CRT_SECURE_NO_WARNINGS test.cpp /Fe:probe.exe
    if ($LASTEXITCODE) { throw "Compile failed" }
    foreach ($mode in 'check16','bench16','check80','bench80','check0') {
        $env:GGML_KPOOL_COMPACT = @{ '16'='1'; '80'='80'; '0'='0' }[$mode.Substring(5)]
        .\probe.exe ($mode.Substring(0,5)) | Out-File "$mode.csv" -Encoding ascii
        if ($LASTEXITCODE) { throw "Failed $mode" }
        python -IB ../verify.py --raw $mode "$mode.csv"
        if ($LASTEXITCODE) { throw "Invalid $mode" }
    }
} finally {
    Pop-Location
}
```

Each `check` expects 450 cases. The dense control (`check0`) has no timing arm. A `bench` invocation produces 528 pairs followed by its 66-case PASS line. The raw-file check validates the fixture output alone. Record separate ADLX and Windows traces if comparing coverage.

## Reading the data

- One CPU thread builds inputs for one, two or four sequences. Each uses 8,192, 135,094 or 1,048,576 positions before drops. The mock has one stream of 4,194,304 cells and a pool size of four. Inactive sequences retain up to 8,193 positions. Queries arrive in reverse sequence order.
- Layout 0 is contiguous. Layout 1 shifts positions, drops cells and permutes physical blocks. Layout 2 uses tied positions and rank order. Layout 3 shares physical prefix cells between sequences. The 256-query cases use dense tracking at 16 and inline tracking at 80.
- [The driver](cases.inc) checks byte equality, guard bytes and an independently reconstructed mask before timing each shape. It compares both arms again after each pair. Timed cases use F16 masks. Short checks also exercise F32 and optional outputs. The source comment referring to staging describes the original generation step. Here `fixture.py` performs it.
- Each shape has a warm fill and eight alternating AB/BA pairs using separate output buffers. Wall spans are in microseconds relative to the run start. The last two columns are steady-clock nanoseconds per fill, averaged over `repeat`. The reduction is `100 × (1 − B/A)` per pair. Pairs share warm state, have a fixed order and are correlated. Other host activity, cache effects and buffer placement can affect small differences.
- [ADLX](adlx.csv) retains all five readings and return codes. [Windows](memory.csv) retains process and host memory in bytes, process CPU seconds and host paging rates. Sample times share the run origin. Negative values precede the window. Device milliseconds start at the first device sample. A blank CPU field outside a window means unavailable. `other_allocations` counts other GPU allocation records over 100 MiB. It does not measure their activity.
- [The manifest](runs.json) gives per-window counts, first and last samples, gaps and collector digests. The two timing windows contain 23 ADLX and 21 Windows samples. Other allocations and page input were observed. ADLX is adapter-wide. Two-second sampling cannot attribute power, clocks or memory to individual pairs. The archive preserves normalized readings and checksums. Original clocks and machine-specific receipts stay local.
