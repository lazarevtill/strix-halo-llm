"""Independent scalar oracle for addressing and weighted rows at the last key tile."""
import math
from array import array

def test():
    keys=8193
    wp,mp=11,keys+7
    weights=array("f",[4.0])*(wp*256)
    mask=array("f",[7.0])*(mp*256)
    rows=(0,63,64,keys-66,keys-65,keys-2,keys-1)
    def w(t,h):return (1+(t*5+h*3)%13)/64
    def m(t,k):
        if t==31 or t==255 or k>=keys-(255-t)//4 or (k+t)%19==1:return -math.inf
        return ((k+3*t)%9-4)/32
    for t in range(256):
        for h in range(4):weights[t*wp+h]=w(t,h)
        for k in rows:mask[t*mp+k]=m(t,k)
    # Small products of powers-of-two fractions. A hardware dot has its own rounding.
    key=lambda k,c: ((k+c*7)%11-5)/32
    query=lambda t,h,c: ((t*3+h*7+c)%13-6)/32
    refs={}
    for k in rows:
        for t in range(256):
            refs[k,t]=sum(max(0,sum(key(k,c)*query(t,h,c) for c in range(128)))*w(t,h)
                          for h in range(4))+m(t,k)
    for spans in (2,4):
        scores={}
        for k in rows:
            fragments=[tuple(key(k,c+j) for j in range(4)) for c in range(0,128,4)]
            for y in range(32//spans):
                for span in range(spans):
                    for tid in range(k%64,256,64):
                        t0=(y*spans+span)*8+tid//64
                        for token in (t0,t0+4):
                            score=0.
                            for h in range(4):
                                dot=0.
                                for group,vec in enumerate(fragments):
                                    dot+=sum(x*query(token,h,group*4+j) for j,x in enumerate(vec))
                                score+=max(dot,0.)*weights[token*wp+h]
                            assert (k,token) not in scores
                            scores[k,token]=score+mask[token*mp+k]
        assert scores==refs
    assert all(refs[k,t]==-math.inf for k in rows for t in (31,255))
    assert any(math.isfinite(refs[k,t]) for k in rows for t in range(256))
    assert any(weights[t*wp+h]!=weights[t*4+h] for t in range(256) for h in range(4))
    assert any(mask[t*mp+k]!=mask[t*keys+k] for k in rows for t in range(256))
    print(len(refs),"pitched, weighted outputs per span variant matched. No device arithmetic tested.")

if __name__=="__main__":
    if not __debug__:raise SystemExit("assertions required")
    test()
