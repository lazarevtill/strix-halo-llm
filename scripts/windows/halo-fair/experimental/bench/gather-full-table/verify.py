"""Check the full-table archive or freshly generated synthetic controls. Python 3.10+."""
import argparse, csv, hashlib, io, json, re, runpy
from pathlib import Path
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parent
PRIOR=ROOT.parent/"gather-reuse"
def sha(raw): return hashlib.sha256(raw).hexdigest()
if sha((PRIOR/"verify.py").read_bytes())!="6a19f88d1ef77716204b81efa1ae300fe6a3d1b4068fef88b12d669fa76f377f":
    raise ValueError("Use the matching gather-reuse verifier")
r=SimpleNamespace(**runpy.run_path(str(PRIOR/"verify.py")))
require,s=r.require,r.s
require(sha((PRIOR/"manifest.json").read_bytes())==r.PIN,"gather-reuse manifest")
parent=json.loads((PRIOR/"manifest.json").read_bytes())
for bit in ("probe.patch","replay.patch"):
    require(sha((PRIOR/bit).read_bytes())==parent["sha256"][bit],"source prerequisite")
PIN="75bccbf2464b761e91c31ce4c44241fab20a9001814a5de8a6809beb89418611"
ROWS=4194304
PAIRED=[(span*w//4+64+64*d,w,d) for span in (65536,135168) for w in (2,3,4) for d in (0,1)]
GRAPH=r.GRAPH+PAIRED+[(250176,4,1)]
SHAPES={"scores":r.SCORES,"graph":GRAPH,"priority":[GRAPH[i]for i in (7,12,13,18,19,20)],
        "compact":PAIRED[:6],"larger":PAIRED[6:],"picks":r.SHAPES["picks"],"uncached":r.SHAPES["picks"],
        "stress":[GRAPH[i] for i in (2,3,4,5,6,7,20)]}
SERIES=list(SHAPES)[2:]
TESTS=[(g,a) for g in ("scores","graph") for a in ("tiled","reuse")]+[("scores","base"),("graph","base")]
CHECK="run keys width mode_or_skew route pass cpu_ok actual_changed_replay compared_bytes output_class".split()
TIME="run keys width mode_or_skew begin_us end_us repetitions graph_us adlx windows".split()
SUMMARY=("group baseline keys width mode_or_skew layout before_route candidate_route a1_us b1_us b2_us a2_us "
         "saved_ab_pct saved_ba_pct middle_pct gap_pp a_drift_pct b_drift_pct a_us_per_min b_us_per_min").split()
def direct(g):return g in ("scores","picks","uncached")
def label(g,t):return r.label(t,"scores" if direct(g) else "graph")
def arms(g):
    require(g in SERIES,"unknown group")
    a="base" if g in ("picks","uncached","stress") else "tiled"
    return (a,"reuse","reuse",a)
def order(groups):
    require(groups==[g for g in SERIES if g in groups],"duplicate, unknown or unordered groups")
    for g,a in TESTS:yield g+"-"+a,g,a
    for g in groups:
        for i,a in enumerate(arms(g),1):yield f"{g}{i}-{a}",g,a
def layout(g,t):
    k,w,m=t
    if direct(g):return {0:"disjoint",11:"replay-fixture",12:"high-disjoint"}.get(m,"other")
    if t in PAIRED:return "split" if m else "shared"
    if k==500864:return "two-forks"
    if k>262208:return "shared-skew" if m else "shared"
    return "single" if w==1 else "split"
def route(g,a,t):
    k,w,m=t
    if direct(g) and (w>4 or m in (5,7)):return "unfused"
    return a if 2<=w<=4 and 32768<=k<=1048640 else "base"
def checks(name,g,a,t):
    k,w,m=t
    for step in range(6 if g=="scores" and m==11 else 1):
        yield [name,*t,route(g,a,t),step,1,int(step>=2),4*k*w if g=="scores" and a!="tiled" else "",step%5 if g=="scores" else ""]

def paired(times):
    rows=[]
    for (g,t),observations in times.items():
        require(len(observations)==4,"incomplete pair")
        (a,u),(b,v),(c,w),(d,x)=observations
        require(u<v<w<x and min(a,b,c,d)>0,"bad order or duration")
        ab,ba=100*(1-b/a),100*(1-c/d)
        stats=(ab,ba,(ab+ba)/2,abs(ab-ba),100*(d/a-1),100*(c/b-1),60*(d-a)/(x-u),60*(c-b)/(w-v))
        first=arms(g)[0]
        rows.append([g,first,*t,layout(g,t),route(g,first,t),route(g,"reuse",t),
                     *[f"{z:.2f}" for z in (a,b,c,d)],*[f"{z:.4f}" for z in stats]])
    return rows

def check(files,meta,report=False):
    series=meta["series"]
    require(series and meta["sensors"]==s.META,"monitor settings")
    spec=list(order(series))
    require([x["run"] for x in meta["runs"]]==[x[0] for x in spec],"roster")
    require(meta["continuity"]=={g:True for g in series},"series continuity")
    tables=s.load(files,[x[0] for x in spec])
    lines=csv.reader(io.StringIO(files["timings.csv"].decode("ascii")),strict=True)
    require(next(lines)==TIME,"timing header")
    records=[]; times={}; end=0
    for item,(name,g,a) in zip(meta["runs"],spec,strict=True):
        perf=g in SERIES
        require(item["start"]>end,"overlap or order")
        end=item["end"]
        at,wt,win=s.samples(tables,item,perf)
        extra=len(at)-item["snapshot_adlx"]
        require(extra==0 or (extra==1 and end+1<=at[-1]<=end+4),"late sample outside drain")
        require(all(int(row["host_available"])>4*2**30 for row in win if item["start"]<=float(row["time"])<=end),"host reserve")
        def gap(scope,left,right):
            if not report:return
            def detail(ts):
                u=[v for v in ts if left<=v<=right]
                val=f"{max(b-a for a,b in zip(u,u[1:])):.3f}" if len(u)>1 else "-"
                return f"{len(u)} {u[0]-left:.3f} {right-u[-1]:.3f} {val}"
            print(name,scope,"ADLX",detail(at),"Windows",detail(wt))
        gap("run",item["start"],end)
        prev=item["start"]
        for t in SHAPES[g]:
            if not perf:
                records.extend(checks(name,g,a,t))
                continue
            row=next(lines)
            require(len(row)==len(TIME) and row[:4]==[name,*map(str,t)],"shape order")
            require(all(v.isdigit() for v in row[4:7]+row[8:]),"integer fields")
            left,right=[int(v)/1e6 for v in row[4:6]]
            n=int(row[6]); cost=s.numeric(row[7])
            require(prev<=left<right<=end and right-left>=6.49 and cost>0 and n>0,"timing window")
            require(n*(cost+.006)>=6500000 and n*(cost-.006)<=1e6*(right-left+.02),"work mismatch")
            s.coverage(dict(start=left,end=right,adlx=int(row[8]),windows=int(row[9])),at,wt,win,True)
            gap(label(g,t),left,right)
            times.setdefault((g,t),[]).append((cost,(left+right)/2))
            prev=right
    require(next(lines,None) is None and len(records)==165 and files["checks.csv"]==r.table(CHECK,records),"control rows")
    rows=paired(times)
    require(len(rows)==sum(len(SHAPES[g]) for g in series),"missing shape")
    return rows

def check_log(out,err,g,a):
    shapes=SHAPES[g]
    op="GATHER_HEADS" if g=="scores" else "POOLED_DECODE"
    require(out.count("2/2 backends passed")==1 and re.findall(r"(?m)^\s*(\d+/\d+) tests passed\s*$",out)==[f"{len(shapes)}/{len(shapes)}"]
            and not re.search(r"\bFAIL\b|not supported|failed to|unsupported intermediate|ERR =",out+"\n"+err,re.I),"CPU reference")
    passed=re.findall(r"(?m)^\s*(?:GATHER_HEADS|POOLED_DECODE)\([^\n]+",out)
    require([" ".join(l.split()) for l in passed]==[op+"("+label(g,t)+"): OK" for t in shapes],"case order")
    routes=set(); marks=[]
    for t in shapes:
        k,w,m=t
        sel=route(g,a,t)
        if sel!="unfused":
            routes.add(f"ggml_vulkan: gather_route keys={k} tokens={w} heads={int(sel!='base')} mirror={int(sel=='reuse')} rows={ROWS}")
        if g=="scores":
            marks.append(f"gather_scores keys={k} tokens={w} mode={m} count={k*w}")
            if m==11:
                for i in range(1,6):
                    marks.extend([f"mirror_step keys={k} tokens={w} pass={i} count={k*w}",f"ggml_vulkan: mirror_replay keys={k} tokens={w}"])
    lines=err.splitlines()
    got=[l for l in lines if "gather_route" in l]
    require(set(got)==routes and len(got)==len(routes),"dispatch or table size")
    require([l for l in lines if re.search("gather_scores|mirror_step|mirror_replay",l)]==marks,"score/replay markers")

def controls(paths,logs=("stdout","trace")):
    require(len(paths)==len({p.resolve() for p in paths})==6,"independent tests")
    for p,(g,a) in zip(paths,TESTS):
        check_log(*(r.readfile(p/l) for l in logs),g,a)
    for t in r.SCORES:
        seen=[]
        for j in range(6 if t[2]==11 else 1):
            x,y,z=[r.arrays(paths[i],t,j) for i in (0,1,4)]
            seen.append(r.same(x,y))
            r.same(x,z)
        if t[2]==11:
            require(len(set(seen[:5]))==5 and seen[-1]==seen[0],"input diversity")
            r.same(r.arrays(paths[0],t,0),r.arrays(paths[0],t,5))

def verify(report=False):
    raw=(ROOT/"manifest.json").read_bytes()
    require(sha(raw)==PIN,"manifest digest")
    meta=json.loads(raw)
    files={k:(ROOT/k).read_bytes() for k in meta["sha256"]}
    require(all(sha(v)==meta["sha256"][k] for k,v in files.items()),"artifact digest")
    require(meta["before"]==parent["source"]["probe"] and meta["tree"]==parent["tree"],"source lineage")
    require(set(meta["source"])==set(meta["before"]) and meta["rows"]==ROWS,"source or table")
    tool=meta["tool_sha256"]
    prior=parent["tool_sha256"]["probe"]
    require(set(tool)==set(prior) and all(re.fullmatch("[a-f0-9]{64}",v) for v in tool.values()),"toolchain")
    require(all(tool[k]==prior[k]for k in ("stock.spv","heads.spv")) and tool["mirror.spv"]!=prior["mirror.spv"],"shader lineage")
    rows=[]
    names={"README.md",".gitattributes","full-table.patch"}
    if meta["series"]:
        rows=check(files,meta,report)
        names.update((*s.FIELDS,"timings.csv","checks.csv","summary.csv"))
        require(r.table(SUMMARY,rows)==files["summary.csv"],"paired summary")
    require(set(files)==names,"unexpected file list")
    return meta,rows

if __name__=="__main__":
    arg=argparse.ArgumentParser()
    opt=arg.add_mutually_exclusive_group()
    opt.add_argument("--source",type=Path)
    opt.add_argument("--before",type=Path)
    opt.add_argument("--controls",type=Path)
    opt.add_argument("--coverage",action="store_true")
    opt.add_argument("--filter",choices=SERIES)
    a=arg.parse_args()
    meta,rows=verify(a.coverage)
    if a.filter:
        print("^("+"|".join(label(a.filter,t) for t in SHAPES[a.filter])+")$")
    else:
        if a.source:r.source(a.source,meta["source"])
        if a.before:r.source(a.before,meta["before"])
        if a.controls:controls([a.controls/n for n,g,b in order([])])
        print("OK",len(rows),"matched comparisons")
