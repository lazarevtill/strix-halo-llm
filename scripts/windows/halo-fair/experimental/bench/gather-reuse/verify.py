"""Offline verifier for the two physical-row reuse trials. Only the Python standard library is required."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import runpy
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parent
SIB=ROOT.parent/"gather-heads"

def require(ok,what):
    if not ok:raise ValueError(what)

def sha(raw):return hashlib.sha256(raw).hexdigest()

require(sha((SIB/"sensors.py").read_bytes())=="6c4827e175334097f6593df71f0d500de0434f0e8c99fa758bc8dad3da78873a","sensor helper")
require(sha((SIB/"manifest.json").read_bytes())=="6093a1ea4f366e8821dcd1b87ae4592c2083089203cc8361df15d9268561e248","wide dependency")
s=SimpleNamespace(**runpy.run_path(str(SIB/"sensors.py")))
PIN="c16ba7f40cb9636ecaeb01d8e00e7b9ad7414354274c3162f8ff3ef281a0465c"
SCORES=[(8192,2,0),(250112,1,0),(262209,4,1),(312512,2,7),(500031,2,1),(500032,2,0),
        (500033,2,6),(500864,4,0),(750016,3,0),(1000064,4,0),(1048640,4,1),(1048641,4,0),
        (32768,5,1),(32771,2,5),(65537,2,11),(65567,3,11),(65599,4,11),(500034,2,12),(1000063,4,12)]
GRAPH=[(8192,2,0),(250112,1,0),(250432,2,1),(312512,2,1),(500032,2,0),(500864,4,1),(750016,3,0),(1000064,4,0)]
SHAPES={"scores":SCORES,"graph":GRAPH,"focus":[GRAPH[0]]+GRAPH[3:],"picks":[SCORES[i] for i in (0,1,5,7,8,9,14,16,17,18)]}
ARMS=("off","on","on","off")
VARIANTS=("search","probe")
SERIES={"order":["off","on","on","off"],"groups":4,"constant_observed_owner_per_group":True,
        "constant_service_counters_per_group":True,"no_cross_group_pairing":True}

CHECKS="run keys width mode_or_skew route pass cpu_ok replay_events equal_bytes_off output_class".split()
TIMING="run keys width mode_or_skew begin_us end_us repetitions graph_us adlx windows".split()
SUMMARY="variant group keys width mode_or_skew on_route off1_us on1_us on2_us off2_us saved1_pct saved2_pct median_saved_pct off_slope_us_per_min on_slope_us_per_min".split()

def groups(variant,complete):
    for g in ("scores","graph"):
        for a in ARMS[:2]:yield f"{g}-{a}",g,a
    for g in ("focus","picks"):
        if g=="picks" and variant=="probe" and not complete:continue
        for i,a in enumerate(ARMS,1):yield f"{g}{i}-{a}",g,a

def label(shape,group):
    pattern="keys=%d,nb=%d,mode=%d" if group in ("scores","picks")else "keys=%d,width=%d,skew=%d"
    return pattern%shape

def route(variant,group,arm,shape):
    k,w,m=shape
    if group in ("scores","picks"):
        if w>4 or m in (5,7):return "unfused"
        rows=k if m in (11,12)else 4*min(k,262144)
    else:
        shared={312512:62310,500032:249819,500864:249808,750016:499620,1000064:749463}.get(k,0)
        rows=4*(k-9-shared)
    return selected(variant,arm,k,w,rows)

def selected(variant,arm,k,w,rows):
    if w>4:return "unfused"
    if not 32768<=k<=1048640 or w<2:return "stock"
    if arm=="off" or k<=rows//4+64 or (variant=="probe" and w==2 and 8*k<3*rows):return "heads"
    return "reuse"

def capacity():
    rows=4194304
    require(rows//4+64==1048640,"row threshold")
    for variant in VARIANTS:
        for w in (2,3,4):
            for k in (32768,65536,750016,1048640):
                require(selected(variant,"on",k,w,rows)=="heads","ineligible full table")
            require(selected(variant,"on",1048641,w,rows)=="stock","head cap")
        require(selected(variant,"on",1048640,4,rows-4)=="reuse","smaller table control")
    require(selected("probe","on",1048640,2,rows-4)=="heads","pair restriction")

def checks(name,arm,group,shape,path):
    k,w,m=shape
    direct=group=="scores"
    for step in range(6 if direct and m==11 else 1):
        yield [name,*shape,path,step,1,int(step>=2),4*k*w if direct and arm=="on" else "",(step%5) if direct else ""]

def table(header,rows):
    f=io.StringIO(newline="")
    w=csv.writer(f,lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return f.getvalue().encode("ascii")

def summary(times):
    result=[]
    for (variant,group,shape),points in times.items():
        require(len(points)==4,"incomplete pair")
        (a,t0),(b,t1),(c,t2),(d,t3)=points
        require(t0<t1<t2<t3,"arm times")
        x,y=100*(1-b/a),100*(1-c/d)
        result.append([variant,group,*shape,route(variant,group,"on",shape),
             *[f"{v:.2f}" for v in (a,b,c,d)],*[f"{v:.4f}"for v in (x,y,(x+y)/2,60*(d-a)/(t3-t0),60*(c-b)/(t2-t1))]])
    return result

def check(files,meta):
    capacity()
    if meta.get("complete") is True:require(meta.get("series")==SERIES,"series continuity receipt")
    require(type(meta["complete"]) is bool and meta["sensors"]==s.META,"monitor settings")
    require(meta["before"]==json.loads((SIB/"manifest.json").read_bytes())["source"]["wide"],"before")
    tools=meta["tool_sha256"]
    for variant in VARIANTS:
        require(set(tools[variant])==set("glslc.exe spirv-val.exe spirv-dis.exe spirv-opt.exe test-ops.exe ggml-vulkan.dll stock.spv heads.spv mirror.spv".split()),"toolchain")
        require(all(re.fullmatch("[0-9a-f]{64}",v) for v in tools[variant].values()),"tool digest")
    for key in ("heads.spv","stock.spv","glslc.exe","spirv-val.exe","spirv-dis.exe","spirv-opt.exe"):
        require(tools["search"][key]==tools["probe"][key],"different baseline")
    require(tools["search"]["mirror.spv"]!=tools["probe"]["mirror.spv"],"same candidate")
    spec={v+"-"+n:(v,g,a) for v in VARIANTS for n,g,a in groups(v,meta["complete"])}
    require([q["run"]for q in meta["runs"]]==list(spec),"run order")
    data=s.load(files,spec)
    entries=csv.reader(io.StringIO(files["timings.csv"].decode("ascii")))
    require(next(entries)==TIMING,"timing header")
    times={}
    controls=[]
    end=0
    for info in meta["runs"]:
        name=info["run"]
        v,g,a=spec[name]
        perf=g in ("focus","picks")
        require(info["start"]>end and info["total_adlx"]==info["snapshot_adlx"],"overlap or sensor drain")
        end=info["end"]
        at,wt,win=s.samples(data,info,perf)
        prev=info["start"]
        for shape in SHAPES[g]:
            if not perf:
                controls.extend(checks(name,a,g,shape,route(v,g,a,shape)))
                continue
            row=next(entries)
            require(len(row)==len(TIMING) and row[:4]==[name,*map(str,shape)],"shape or serial order")
            require(all(x.isdigit() for x in row[4:7]+row[8:]),"integers")
            start,stop=[int(x)/1e6 for x in row[4:6]]
            n=int(row[6])
            cost=s.numeric(row[7])
            require(cost>0 and n>0 and prev<=start<stop<=end and stop-start>=6.49,"window")
            require(n*(cost+.006)>=6500000 and n*(cost-.006)<=1e6*(stop-start+.02),"repetition count")
            s.coverage(dict(start=start,end=stop,adlx=int(row[8]),windows=int(row[9])),at,wt,win,True)
            times.setdefault((v,g,shape),[]).append((cost,(start+stop)/2))
            prev=stop
    require(next(entries,None) is None and files["checks.csv"]==table(CHECKS,controls),"extra row or correctness mismatch")
    paired=summary(times)
    require(len(paired)==(32 if meta["complete"] else 22),"shape count")
    return paired

def verify(root=ROOT):
    raw=(root/"manifest.json").read_bytes()
    require(sha(raw)==PIN,"manifest")
    meta=json.loads(raw)
    files={k:(root/k).read_bytes()for k in meta["sha256"]}
    require(all(sha(v)==meta["sha256"][k]for k,v in files.items()),"artifact digest")
    capacity()
    if meta.get("scope")=="source":
        require(set(meta)=={"scope","sha256","base","tree","before","source","tool_sha256"},"unexpected source fields")
        require(set(files)=={".gitattributes","README.md","replay.patch","search.patch","probe.patch"},"unexpected source artifacts")
        require(meta["before"]==json.loads((SIB/"manifest.json").read_bytes())["source"]["wide"],"source base")
        require(set(meta["source"])==set(VARIANTS),"missing alternative")
        return meta,[]
    require(meta.get("complete") is True and len(meta["runs"])==24,"requires four complete series")
    paired=check(files,meta)
    require(table(SUMMARY,paired)==files["summary.csv"],"summary")
    return meta,paired


def source(folder,stamps):
    for path,want in stamps.items():
        data=(Path(folder)/path).read_text(encoding="utf8").encode()
        require(sha(data)==want,"source mismatch: "+path)

def readfile(path):
    raw=path.read_bytes()
    text=raw.decode("utf16" if raw.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig",errors="replace")
    return re.sub(r"\x1b\[[0-9;]*m","",text).replace("\r","")

def arrays(folder,shape,step):
    key="_".join(map(str,shape))+("_"+str(step) if step else "")
    p=folder/key/"scores.f32"
    require(p.is_file() and p.resolve().parent.parent==folder.resolve() and p.stat().st_size==4*shape[0]*shape[1],"score array size")
    return p

def same(x,y):
    h=hashlib.sha256()
    with x.open("rb")as f,y.open("rb")as g:
        while True:
            buf=f.read(262144)
            require(buf==g.read(262144),"score byte mismatch")
            if not buf:return h.digest()
            h.update(buf)

def check_log(out,err,variant,group,arm):
    shapes=SHAPES[group]
    op="GATHER_HEADS" if group=="scores" else "POOLED_DECODE"
    passed=re.findall(r"(?m)^\s*(\d+/\d+) tests passed\s*$",out)
    require(out.count("2/2 backends passed")==1 and passed==[f"{len(shapes)}/{len(shapes)}"]
        and not re.search(r"\bFAIL\b|not supported|unsupported intermediate|failed to|ERR =",out+"\n"+err,re.I),"backend failed")
    tests=re.findall(r"(?m)^\s*(?:GATHER_HEADS|POOLED_DECODE)\([^\n]+",out)
    require([" ".join(l.split())for l in tests]==[op+"("+label(t,group)+"): OK"for t in shapes],"control output")
    marks=[]
    routes=set()
    for t in shapes:
        k,w,m=t
        sel=route(variant,group,arm,t)
        if sel!="unfused":routes.add(f"ggml_vulkan: gather_route keys={k} tokens={w} heads={int(sel!='stock')} mirror={int(sel=='reuse')}")
        if group=="scores":
            marks.append(f"gather_scores keys={k} tokens={w} mode={m} count={k*w}")
            if m==11:
                for i in range(1,6):
                    marks += [f"mirror_step keys={k} tokens={w} pass={i} count={k*w}",
                              f"ggml_vulkan: mirror_replay keys={k} tokens={w}"]
    lines=err.splitlines()
    got=[l for l in lines if "gather_route" in l]
    require(set(got)==routes and len(got)==len(routes),"route mismatch")
    require([l for l in lines if re.search("gather_scores|mirror_step|mirror_replay",l)]==marks,"changed replay trace")

def controls(paths,variant,logs=("stdout","trace")):
    require(len(paths)==4 and len({p.resolve()for p in paths})==4,"independent controls")
    for folder,(_,group,arm) in zip(paths,groups(variant,True)):
        check_log(*(readfile(folder/name)for name in logs),variant,group,arm)
    for t in SCORES:
        states=[same(*(arrays(p,t,i)for p in paths[:2]))for i in range(6 if t[2]==11 else 1)]
        if t[2]==11:
            require(len(set(states[:5]))==5 and states[0]==states[-1],"state diversity or restoration")
            for p in paths[:2]:same(arrays(p,t,0),arrays(p,t,5))

def coverage(root,meta):
    data=s.load({k:(root/k).read_bytes()for k in s.FIELDS},[x["run"]for x in meta["runs"]])
    rows=list(csv.DictReader(io.StringIO((root/"timings.csv").read_text(encoding="ascii"))))
    print("First delay, final delay, maximum adjacent gap in seconds. '-' means one sample.")
    for item in meta["runs"]:
        name=item["run"]
        at,wt,win=s.samples(data,item,"focus" in name or "picks" in name)
        scopes=[("full",item["start"],item["end"])]+[(x["keys"]+"/"+x["width"]+"/"+x["mode_or_skew"],
            int(x["begin_us"])/1e6,int(x["end_us"])/1e6)for x in rows if x["run"]==name]
        for key,left,right in scopes:
            def details(times):
                t=[u for u in times if left<=u<=right]
                gap=f"{max(b-a for a,b in zip(t,t[1:])):.3f}" if len(t)>1 else "-"
                return f"{len(t)} {t[0]-left:.3f} {right-t[-1]:.3f} {gap}"
            print(name,key,"ADLX",details(at),"Windows",details(wt))

if __name__=="__main__":
    arg=argparse.ArgumentParser()
    arg.add_argument("--variant",choices=VARIANTS)
    opts=arg.add_mutually_exclusive_group()
    opts.add_argument("--source",type=Path)
    opts.add_argument("--before",type=Path)
    opts.add_argument("--controls",type=Path)
    opts.add_argument("--coverage",action="store_true")
    opts.add_argument("--filter",choices=("focus","picks"))
    a=arg.parse_args()
    meta,pairs=verify()
    if a.filter:
        print("^("+"|".join(label(x,a.filter)for x in SHAPES[a.filter])+")$")
    else:
        if a.coverage:
            require("runs" in meta,"no coverage in the source-only package")
            coverage(ROOT,meta)
        if a.before:source(a.before,meta["before"])
        if a.source or a.controls:
            require(a.variant,"specify --variant")
            if a.source:source(a.source,meta["source"][a.variant])
            else:controls([a.controls/n for n in ("scores-off","scores-on","graph-off","graph-on")],a.variant)
        if "runs" in meta:print("Verified",len(meta["runs"]),"runs,",len(pairs),"matched sets.")
        else:print("Verified the source-only package. No timing records included.")
