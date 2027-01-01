"""Check diagnostic CPU comparisons, exact GPU fingerprints and every scored shape."""
from pathlib import Path
from argparse import ArgumentParser
import re

def layout(long=False):
    if long:
        return [(131072,256,0),(262144,256,0)]
    return [(8192,4,0),(8192,128,0),(8192,255,14),(8192,257,14),(8191,256,0),
            (8194,256,11),(8257,256,16),(8192,256,0),(8193,256,15),(8255,256,1),(32768,256,14)]

def active(spans,long):
    if not spans:return set()
    return {(spans,k,n,11 if m==15 else 4,k+7 if m==15 else k)
            for k,n,m in layout(long) if n==256 and k>=8192 and m not in (11,16)}

def check(ok,reason):
    if not ok:raise ValueError(reason)

def parse_text(out,err,spans,long=False):
    check(spans in (0,2,4),"unknown arm")
    output=re.sub(r"\x1b\[[\d;]+m","",out)
    check("AMD Radeon(TM) 8060S Graphics" in output,"unexpected adapter")
    expected={f"keys={k},nb={n},mode={m}" for k,n,m in layout(long)}
    passed=re.findall(r"(?m)^\s*INDEXER_GATHER\((keys=\d+,nb=\d+,mode=\d+)\):\s*OK\s*$",output)
    check(len(passed)==len(expected) and set(passed)==expected,"CPU suite")
    check(len(re.findall(r"(?m)^\s*INDEXER_GATHER\(",output))==len(expected),"unexpected case")
    stamps=re.findall(r"INDEXER_GATHER (keys=\d+,nb=\d+,mode=\d+) output=([0-9a-f]{16})\b",err)
    check(len(stamps)==len(expected) and set(dict(stamps))==expected,"fingerprint coverage")
    seen=re.findall(r"indexer spans=(\d+) keys=(\d+) tokens=(\d+) w_pitch=(\d+) m_pitch=(\d+)\b",err)
    check(len(seen)==err.count("indexer spans="),"incomplete trace")
    check({tuple(map(int,o)) for o in seen}==active(spans,long),"wrong accepted shape or pitch")
    check("prefill indexer tokens=" not in err and "short indexer tokens=" not in err,"mixed experiments")
    decode=set(map(int,re.findall(r"gathered indexer tokens=(\d+)",err)))
    check(decode==(set() if long else {4}),"decode control")
    return dict(stamps)

def parse(path,spans,long=False):
    return parse_text(*( (path/name).read_text(encoding="utf8",errors="replace")
                         for name in ("out.log","err.log") ),spans,long)

def compare(paths,long=False):
    check(len(paths)==3 and len(set(p.resolve() for p in paths))==3,"use three fresh records")
    tags=[parse(path,n,long) for path,n in zip(paths,(0,2,4))]
    check(tags[0]==tags[1]==tags[2],"score fingerprint mismatch")
    return len(tags[0])

def self_test():
    refused=0
    for long in (False,True):
        for span in (0,2,4):
            cases=[f"keys={k},nb={n},mode={m}" for k,n,m in layout(long)]
            out="AMD Radeon(TM) 8060S Graphics\n"+"".join(f"INDEXER_GATHER({case}): OK\n" for case in cases)
            err="".join(f"INDEXER_GATHER {case} output=0000000000000001\n" for case in cases)
            if not long:err+="gathered indexer tokens=4\n"
            base=err
            err+="".join("indexer spans=%d keys=%d tokens=%d w_pitch=%d m_pitch=%d\n"%args
                         for args in sorted(active(span,long)))
            tags=parse_text(out,err,span,long)
            assert len(tags)==len(cases)
            assert parse_text(out,err.replace("0000000000000001","0000000000000002",1),span,long)!=tags
            bad=[(out.replace("OK","FAILED",1),err),(out,err.replace("output=","missing=",1)),
                 (out,err+"prefill indexer tokens=256"),(out,err+"indexer spans=2 keys=8194 tokens=256 w_pitch=3 m_pitch=8194\n"),
                 (out,err+"indexer spans=bad"),(out+out,err)]
            if span:
                bad.extend([(out,base),(out,err.replace("tokens=256","tokens=255",1))])
                if not long:
                    bad.extend([(out,err.replace("w_pitch=11","w_pitch=4")),(out,err.replace("m_pitch=8200","m_pitch=8193"))])
            if not long:bad.append((out,err.replace("tokens=4","tokens=3")))
            for report,trace in bad:
                try:parse_text(report,trace,span,long)
                except ValueError:refused+=1
                else:raise AssertionError("accepted malformed diagnostic")
    print("6 synthetic profiles passed,",refused,"refusals. No hardware proof.")

if __name__=="__main__":
    if not __debug__:raise SystemExit("assertions required")
    ap=ArgumentParser(description=__doc__)
    ap.add_argument("records",nargs="*",type=Path)
    ap.add_argument("--long",action="store_true")
    ap.add_argument("--self-test",action="store_true")
    args=ap.parse_args()
    if args.self_test:
        check(not args.records and not args.long,"bad self-test args")
        self_test()
    else:
        print(compare(args.records,args.long),"arrays per arm. Verify telemetry and ownership independently.")
