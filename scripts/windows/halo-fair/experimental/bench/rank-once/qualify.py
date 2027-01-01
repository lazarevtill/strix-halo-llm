"""Fail-closed synthetic row dispatch, timing and bytewise replay controls."""
from hashlib import sha256
from pathlib import Path
import io, re
groups={'tails': (0, 4), 'middle': (5, 9), 'deep': (10, 13), 'fallback': (14, 16)}
cases=[(8192, 8, 0), (8192, 12, 0), (8192, 16, 0), (8192, 24, 0), (8192, 32, 0), (33856, 8, 0), (33856, 12, 0), (33856, 16, 0), (33856, 24, 0), (33856, 32, 0), (262208, 8, 0), (524352, 16, 0), (524352, 32, 0), (1048640, 16, 0), (8192, 16, 4), (33856, 256, 4), (8192, 16, 3), (2112, 1, 0), (33792, 1, 0), (67584, 2, 0), (101376, 3, 0), (135104, 4, 0), (262208, 1, 0), (524352, 2, 0), (786496, 3, 0), (1048640, 4, 0), (33792, 256, 0), (8192, 3, 1), (8192, 2, 2), (8192, 1, 3), (8192, 4, 4), (8192, 1, 5), (8192, 2, 6), (8192, 3, 7), (1048641, 1, 8), (512, 1, 0), (8192, 257, 0), (8192, 7, 0), (8192, 9, 0), (8192, 15, 0), (8192, 17, 0), (8192, 31, 0), (8192, 33, 0), (8192, 16, 1), (8192, 16, 2), (8192, 16, 5), (8192, 16, 6), (8192, 16, 7), (1048641, 8, 8)]
test=[(*k,s) for k in cases for s in range(4)]
def labels(group):
    if group=="all":return test
    a,b=groups[group]
    return [(*k,0) for k in cases[a:b+1]]
def name(k):return f"p{k[0]}n{k[1]}m{k[2]}"
def layouts(group):
    if group=="all":return {"all":[list(k) for k in cases]}
    return {name(k):list(k) for k in labels(group)}
def flags(arm,mode):
    assert arm in ("stock","once") and mode in ("test","perf")
    env={"GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM":"1","GGML_VK_ROWS_PAIR_MIN":"4096"}
    if arm=="once":env["GGML_VK_ROWS_RANK_ONCE"]="1"
    if mode=="test":env["GGML_VK_BJ_TRACE"]="1"
    return env
def fmt(k):return " ".join(map(str,k))
def route(k,arm):
    p,n,m,s=k
    if s>=2:return ["BJ_REPLAY"]
    lines=[]
    for t in (0,2 if m==3 else 1):
        active=int(arm=="once" and 8<=n<=32 and p<=1048640 and (m in (0,1) or m==3 and t==0))
        g=2 if m==4 else 1
        y=1 if g==2 else 2 if active else 9
        lines.append(f"BJ_ROUTE {p} {n} {t} {active} {g} {int(g==2)} {n//g} {y}")
    return lines
def expected(arm):
    return [row for k in test for row in ["BJ_STEP "+fmt(k),*route(k,arm)]]
def size(k):
    _,n,m,_=k
    return n*(2051 if m==5 else 4608 if m==4 else 2304)*((2 if m==4 else 4)+(4 if m==3 else 2))
def parse(out,err,mode,arm,group):
    flags(arm,mode)
    assert not re.search(r"FAIL|ERROR|failed to|not supported|device lost|invalid graph|NaN|timeout|incomplete",out+'\n'+err,re.I)
    assert all(s in err for s in ("Found 1 Vulkan devices","8060S","uma: 1","KHR_coopmat"))
    lines=out.strip().splitlines()
    assert lines.pop()=="COMPLETE"
    trace=[l for l in err.splitlines() if "BJ_" in l]
    timing=mode=="perf"
    assert (group in groups if timing else group=="all")
    if timing:assert not trace
    else:
        wanted=expected(arm)
        for i in range(max(len(trace),len(wanted))):
            assert trace[i:i+1]==wanted[i:i+1],(i,wanted[i:i+1],trace[i:i+1])
    todo=labels(group)
    assert len(lines)==len(todo)*(1+timing)
    results={};last=0
    for k in todo:
        assert lines.pop(0)==f"BJ_OK {fmt(k)} {size(k)}"
        if timing:
            l=lines.pop(0).split()
            assert len(l)==9 and l[0]=="BJ_TIME" and tuple(map(int,l[1:5]))==k
            begin,end,runs,ns=map(int,l[5:])
            assert 10<=runs<1000000 and last<begin<end and 7.49e6<=end-begin<=60e6
            assert .995<=ns/((end-begin)*1000)<=1.001
            last=end
            results[name(k)]=dict(begin=begin/1e6,end=end/1e6,runs=runs,ns=ns,us=ns/runs/1e3,checked=size(k))
    if not timing:results["all"]=dict(trace=trace,checked=len(todo),bytes=sum(map(size,todo)))
    return dict(results=results,gather_trace_widths=[],layout=layouts(group))
def stream(a,b=None,nbytes=size):
    prev=[]
    for k in test:
        d=a.read(nbytes(k))
        assert len(d)==nbytes(k)
        if b is not None:assert d==b.read(len(d)),"changed bytes"
        s=sha256(d).digest()
        if k[-1]==0:prev.clear()
        if k[-1]==3:assert s==prev[0]
        else:assert s not in prev
        prev.append(s)
    assert not a.read(1) and (b is None or not b.read(1))
def verify_dump(p):
    assert p.stat().st_size==sum(map(size,test))
    with p.open("rb") as f:stream(f)
def equal_controls(p,q):
    with p.open("rb") as a,q.open("rb") as b:stream(a,b)
def check():
    raw=(Path(__file__).parent/"probe.cpp").read_text('utf8')
    pairs=re.findall(r"\{(\d+),(\d+),(\d+)\}",raw.split("shapes[]={")[1].split("};")[0])
    assert [tuple(map(int,x)) for x in pairs]==cases
    for a,b in groups.values():assert f"(a=={a}&&b=={b})" in raw
    assert len(cases)==49 and len(test)==196
    assert all(len(layouts(g))==len(labels(g)) for g in groups)
    stem="Found 1 Vulkan devices\n8060S uma: 1 KHR_coopmat\n"
    def success(k):return f"BJ_OK {fmt(k)} {size(k)}\n"
    out="".join(map(success,test))+"COMPLETE\n"
    count=0
    def reject(f,*args):
        nonlocal count
        try:f(*args)
        except (AssertionError,ValueError,IndexError):count+=1
        else:raise AssertionError("accepted corruption")
    raw=bytes([k[-1]%3 for k in test])
    stream(io.BytesIO(raw),io.BytesIO(raw),lambda k:1)
    for d in [raw[:-1],raw+b'X',b'X'+raw[1:],raw[:-1]+b'J',b'\0'+raw[2:]]:
        reject(stream,io.BytesIO(raw),io.BytesIO(d),lambda k:1)
        reject(stream,io.BytesIO(d),None,lambda k:1)
    for arm in ("stock","once"):
        lines=expected(arm)
        err=stem+"\n".join(lines)
        assert parse(out,err,"test",arm,"all")["results"]["all"]["checked"]==196
        alt=[l for l in lines if l.startswith("BJ_ROUTE") and l.split()[4]=="1"]
        assert len(alt)==(78 if arm=="once" else 0)
        assert lines.count("BJ_REPLAY")==98
        for i in range(1,len(lines),7):
            reject(parse,out,stem+"\n".join(lines[:i]+lines[i+1:]),"test",arm,"all")
        reject(parse,out,err,"test","stock" if arm=="once" else "once","all")
        for orig,bad in [("BJ_ROUTE","BJ_REPLAY"),(" 2 1 2 1"," 1 1 2 1"),("8060S","?"),("8192 1 2 0","8192 1 2 1")]:
            assert orig in err
            reject(parse,out,err.replace(orig,bad,1),"test",arm,"all")
        for x in (out[:-1]+"FAIL",out.replace("BJ_OK","BJ_BAD",1),out.replace(str(size(test[0])),"1",1)):
            reject(parse,x,err,"test",arm,"all")
        for group in groups:
            x="".join(success(k)+f"BJ_TIME {fmt(k)} {i*8000000} {i*8000000+7500000} 500 7500000000\n" for i,k in enumerate(labels(group),1))+"COMPLETE\n"
            assert len(parse(x,stem,"perf",arm,group)["results"])==len(labels(group))
            reject(parse,x,err,"perf",arm,group)
            reject(parse,x.replace("7500000000","7000000000"),stem,"perf",arm,group)
    print("PASS trace, output, time and",count,"refusal controls.",sum(map(size,test)),"bytes per test")
