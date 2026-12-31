"""Check only the synthetic packet. --commands prints invocations without running them."""
import argparse, collections, csv, hashlib, io, json, math, re
from pathlib import Path

if not __debug__:
    raise RuntimeError("Assertions must be enabled")
HERE = Path(__file__).resolve().parent
EXPECTED = 'bf6b1312ba05cf75e6292a926bfa4bd815ad9465aa273f1a2b195e34deda8b3e'
BASE = ["01-base.patch", "02-fair.patch", "experimental/03-prefix.patch", "experimental/04-vulkan.patch",
        "experimental/bench/gather/indexer.patch", "experimental/bench/compact/compact.patch",
        "experimental/bench/gather-guard/gather-guard.patch"]
EXTRA = ["register-pack.patch", "../topk-masked/masked-topk-fixture.patch",
         "../pooled-decode/pooled-decode.patch", "register-check.patch", "selector-stamps.patch"]
REV = "fa786e7e98e32a671afe3bdae7fefb98f21f2d8c"
TREE = "08b7996bf08dd9c0659f13f6bd2cb6e2636df612"
FLAGS = dict(GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM="1", GGML_VK_SPARSE_TOPK="1",
             GGML_VK_ROWS_PAIR_MIN="8191", GGML_VK_ROWS_DIRECT="1",
             GGML_VK_TINY_TILES="1", GGML_VK_INDEXER_GATHER="1")
AMD = "unix_ms adlx_ms usage_pct usage_status clock_mhz clock_status vram_clock_mhz vram_clock_status temp_c temp_status power_w power_status".split()
HOST = "time host_visible host_available working_set peak_working_set private_bytes cpu_seconds".split()
PAGE = "PagesInputPersec PagesOutputPersec PageReadsPersec PageWritesPersec CommittedBytes".split()
GPU = "DedicatedUsage SharedUsage TotalCommitted".split()
OTHERS = "other_processes other_allocations_over_100MiB".split()
SHAPE = "run columns rows pattern_or_skew"
STATS = "numUsedVgprs numUsedSgprs ldsSizePerLocalWorkGroup ldsUsageSizeInBytes scratchMemUsageInBytes".split()
FIELDS = {"statistics":["run","pipeline"]+STATS, "adlx": ["run"] + AMD, "memory": ["run"] + HOST + PAGE + GPU + OTHERS,
          "checks": (SHAPE + " cpu_ok scores_exact rows_exact worst_query_nmse_limit ordered_match").split(),
          "routes": "run columns rows pass_input pipeline indexer records".split(),
          "timings": (SHAPE + " iterations graph_us begin end adlx windows").split()}
MATRIX = {
    "selector": [(n,1,p) for n in (16384,16448,250112,262144) for p in range(12)] +
                [(n,1,0) for n in (8192,16320,16385,262208)] + [(250112,w,1) for w in (2,3,4)],
    "graph": [(n,w,0) for n in (8192,250112) for w in range(1,5)] +
             [(250112+320*(w-1),w,1) for w in (2,3,4)],
    "focus": [(8192,1,0),(250112,1,0),(250432,2,1)],
    "picks": [(n,1,p) for n in (16384,250112,262144) for p in (0,2,9)] + [(8192,1,0)]
}
MATRIX["diagnostic"] = MATRIX["selector"]
ABBA = ["off","on","on","off"]

def schedule():
    return [(g,a) for g in ("selector","graph") for a in ABBA[:2]] + [
        (g,a) for g in ("focus","picks") for a in ABBA] + [("diagnostic",arm) for arm in ABBA[:2]]

def sha(raw):
    return hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()

def flags(group, arm):
    selector = group in ("selector","picks","diagnostic")
    f = FLAGS.copy()
    if selector:
        f.update(HALO_TOPK_MASKED_PROBES="1", HALO_TOPK_REGISTER_PROBES="1")
    else:
        f["HALO_POOLED_DECODE"] = "1"
    if arm == "on":
        f["GGML_VK_TOPK_REGISTER"] = "1"
    if group in ("selector","graph","diagnostic"):
        f["HALO_TOPK_REGISTER_TRACE"] = "1"
        if not selector:
            f["GGML_VK_INDEXER_TRACE"] = "1"
    if group == "diagnostic":
        f["GGML_VK_PIPELINE_STATS"] = pipeline((250112,1,0),arm)
    return f

def params(group):
    fmt = "cols=%d,rows=%d,pattern=%d" if group in ("picks","selector","diagnostic") else "keys=%d,width=%d,skew=%d"
    return [fmt % x for x in MATRIX[group]]

def arguments(group):
    perf = group in ("focus","picks")
    op = "TOP_K_MASKED_TILES" if group in ("selector","picks","diagnostic") else "POOLED_DECODE"
    match = ["-p","^("+"|".join(params(group))+")$"] if perf else []
    return ["perf" if perf else "test","-b","Vulkan0","-o",op,*match,"-j","1"]

def pipeline(shape, arm):
    n,w,_ = shape
    if n <= 8192*w:
        return "radix"
    if arm == "on" and w == 1 and 16384 <= n <= 262144 and n % 64 == 0:
        return "topk_register_1024"
    return "topk_f32_10"

def trace(group, arm):
    want = collections.Counter()
    for shape in MATRIX[group]:
        pipe = pipeline(shape,arm)
        if pipe == "radix":
            continue
        n,w,_ = shape
        x = n
        while x > 512:
            want[(n,w,x,pipe,int(group=="graph"))] += 1
            x = x//1024*512 + min(x%1024,512)
    return want

def number(val):
    assert re.fullmatch(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", str(val)), val
    x = float(val)
    assert math.isfinite(x)
    return x

def strictly_increasing(values):
    assert all(a < b for a,b in zip(values, values[1:]))

def coverage(adlx, mem, start, end, perf):
    assert number(start) < number(end)
    def count(stamps):
        ss = [t for t in stamps if start <= t <= end]
        assert len(ss) >= (2 if perf else 1) and ss[0]-start <= 5 and end-ss[-1] <= 5
        assert all(0 < b-a <= 10 for a,b in zip(ss,ss[1:]))
        return len(ss)
    if perf:
        assert any(start <= float(r["time"]) <= end and r[GPU[0]] for r in mem)
    return [count([int(r["unix_ms"])/1000 for r in adlx]), count([float(r["time"]) for r in mem])]

def sensors(adlx, mem, start, end):
    for key,rows in [("unix_ms",adlx),("adlx_ms",adlx),("time",mem)]:
        strictly_increasing([number(r[key]) for r in rows])
    for r in adlx:
        assert all(r[k]=="0" for k in AMD[3::2])
        assert all(number(r[k]) >= 0 for k in AMD[::2]) and 0 <= float(r["usage_pct"]) <= 100
    for r in mem:
        in_span = start <= number(r["time"]) <= end
        assert (not in_span and r["cpu_seconds"]=="") or number(r["cpu_seconds"])>=0
        assert all(number(r[k]) >= 0 for k in HOST[:-1]+PAGE+OTHERS) and 0 < int(r["host_available"]) <= int(r["host_visible"])
        assert all(r[k]=="" for k in GPU) or all(number(r[k]) >= 0 for k in GPU)

def compare(times):
    for key,(a,b,c,d) in times.items():
        yield (key, a,b,c,d, 100*(1-b/a), 100*(1-c/d))

def verify(files, bench=None):
    if EXPECTED:
        assert sha(files["runs.json"])==EXPECTED, "Manifest changed"
    meta = json.loads(files["runs.json"])
    assert (meta["source"]["revision"],meta["source"]["guarded_tree"]) == (REV,TREE)
    patches = meta["source"]["patches"]
    assert list(patches) == BASE+EXTRA
    for path,digest in patches.items():
        if path in EXTRA and "/" not in path:
            blob = files[path]
        elif bench is not None:
            folder = bench/"topk-register" if path.startswith("../") else bench.parents[1]
            blob = (folder/path).resolve().read_bytes()
        else:
            continue
        assert sha(blob)==digest, path
    assert set(meta["collector"])=={"amd-metrics.cpp","amd-metrics.exe","memory.ps1"}
    assert all(re.fullmatch("[0-9a-f]{64}",v) for v in meta["collector"].values())
    assert (meta["driver"],meta["interval_s"],meta["memory_start_delay_s"]) == ("32.0.32031.5009",2,0.49)
    assert meta["common"]==FLAGS
    runs = meta["runs"]
    assert [(r["group"],r["arm"]) for r in runs] == schedule()
    assert set(meta["tables"]) == {name+".csv" for name in FIELDS}
    tables = {}
    for name,header in FIELDS.items():
        key = name+".csv"
        assert sha(files[key]) == meta["tables"][key], key
        data = csv.DictReader(io.StringIO(files[key].decode("ascii")))
        assert data.fieldnames == header
        table = tables[name] = collections.defaultdict(list)
        for row in data:
            assert None not in row and None not in row.values()
            run = int(row["run"])
            assert 1 <= run <= len(runs) and row["run"] == str(run)
            table[run].append(row)
    times = collections.defaultdict(list)
    finish = 0
    for i,run in enumerate(runs,1):
        group,arm = run["group"],run["arm"]
        perf = group in ("focus","picks")
        assert run["run"]==i and run["start"]>finish
        finish = run["end"]
        adlx,mem,checks,routes,timings = [tables[t][i] for t in ("adlx","memory","checks","routes","timings")]
        stats = tables["statistics"][i]
        if group == "diagnostic":
            assert len(stats)==1 and stats[0]["pipeline"]==pipeline((250112,1,0),arm)
            assert [int(stats[0][k]) for k in STATS] == ([55,62,65536,8704,0] if arm=="off" else [51,63,65536,512,0])
        else:
            assert not stats
        sensors(adlx,mem,run["start"],finish)
        assert coverage(adlx,mem,run["start"],finish,perf) == [run["adlx"],run["windows"]]
        assert (perf and not checks and not routes) or (not perf and not timings)
        assert run["gather_widths"] == ([1,2,3,4] if group=="graph" else [])
        if not perf:
            counts = {}
            for r in routes:
                key = int(r["columns"]),int(r["rows"]),int(r["pass_input"]),r["pipeline"],int(r["indexer"])
                assert key not in counts
                counts[key] = int(r["records"])
            need = trace(group,arm)
            assert set(counts)==set(need) and all(counts[k]>=n for k,n in need.items())
        rows = timings if perf else checks
        assert [tuple(int(r[k]) for k in ("columns","rows","pattern_or_skew")) for r in rows]==MATRIX[group]
        last = run["start"]
        for r,shape in zip(rows,MATRIX[group]):
            if not perf:
                graph = group=="graph"
                assert r["cpu_ok"]=="1"
                assert [r[k] for k in ("scores_exact","rows_exact","worst_query_nmse_limit")] == (
                    ["1","1","0.0005"] if graph else ["","",""])
                assert r["ordered_match"] == ("1" if not graph and shape[0]>8192*shape[1] else "")
                continue
            assert shape in MATRIX["graph" if group=="focus" else "selector"]
            a,b = number(r["begin"]),number(r["end"])
            assert last <= a < b <= finish and b-a >= 6.49
            last = b
            assert coverage(adlx,mem,a,b,True)==[int(r["adlx"]),int(r["windows"])]
            n,u = int(r["iterations"]),number(r["graph_us"])
            assert u>0 and n>0 and n*(u+.006)>=6500000 and n*(u-.006) <= (b-a+.02)*1e6
            times[(group,*shape)].append(u)
    assert len(times)==13 and all(len(v)==4 for v in times.values())
    return times

def results(bench=None):
    names = ["runs.json",*(p for p in EXTRA if "/" not in p),*(k+".csv" for k in FIELDS)]
    return verify({k:(HERE/k).read_bytes() for k in names},bench)

if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench", type=Path, help="Also check external patches under this experimental/bench directory")
    parser.add_argument("--commands", action="store_true", help="Print the invocation for each fresh monitored process")
    opt = parser.parse_args()
    times = results(opt.bench.resolve() if opt.bench else None)
    print("14 runs, 132 checks, 54 matched ordered selectors, 52 timed cases, 2 separate diagnostics and telemetry OK.")
    print("group columns rows pattern/skew | off on on off in us | paired time reductions")
    for (group,n,w,p),a,b,c,d,x,y in compare(times):
        print(f"{group} {n} {w} {p} | {a:.2f} {b:.2f} {c:.2f} {d:.2f} | {x:+.2f}% {y:+.2f}%")
    if opt.commands:
        for i,(group,arm) in enumerate(schedule(),1):
            print(f"\n# {i} {group} {arm}, clean environment, fresh process")
            for k,v in flags(group,arm).items():
                print(f"$env:{k}='{v}'")
            args = (f"'{val}'" if val.startswith("^") else val for val in arguments(group))
            print("& $probe",*args)
