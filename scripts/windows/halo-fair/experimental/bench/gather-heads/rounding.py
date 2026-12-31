"""Scalar replay of the rejected synthetic four-head reduction. No device needed."""
from functools import lru_cache
import math
import random
import struct


def mt():
    words=[3491]
    for i in range(1,624):
        a=words[-1]
        words.append((1812433253*(a^(a>>30))+i)&0xffffffff)
    s=random.Random()
    s.setstate((3,tuple(words+[624]),None))
    return lambda:s.getrandbits(32)
def H(x):return struct.unpack('e',struct.pack('e',x))[0]
def F(x):return struct.unpack('f',struct.pack('f',x))[0]
def outputs(values):
    w=F(1/F(math.sqrt(128.0)))
    s1=s2=0.0
    for val in values:
        v=max(val,0.0)
        s1=F(s1+v*w)
        s2=F(s2+v)
    return (s1,F(s2*w))

@lru_cache(None)
def generate(n, duplicate):
    # initialize_tensors creates the 128-wide query first, then 16,384 cache blocks.
    # A row is eight blocks. The synthetic fixture gathers every fourth row.
    count=13 if duplicate else 512
    rand=mt()
    queries=[H((rand()%8191-4095)/4096.) for _ in range(n*512)]
    words=[rand() for _ in range(5*count*4*8)]
    scale,bias=H(F(.012345)),H(F(-.1764))
    code=[H(F(z*scale+bias)) for z in range(32)]
    rows=[]
    for i in range(count):
        row=4*((i*7)%13 if duplicate else i)+3
        key=[]
        for b in range(4):
            block=5*(row*8+4+b)
            for j in range(32):
                bits=words[block+1+(j%16)//4] >> (8*(j%4)+4*(j//16))
                high=(words[block]>>j)&1
                key.append(code[(bits&15)+16*high])
        rows.append(key)
    values=[]
    for t in range(n):
        query=queries[t*512:(t+1)*512]
        scores=[]
        for key in rows:
            clamped=[]
            for h in range(4):
                q=query[128*h:128*(h+1)]
                acc=0.
                for j in range(0,128,4):
                    x=H(key[j]*q[j])
                    x=H(x+H(key[j+1]*q[j+1]))
                    x=H(x+H(key[j+2]*q[j+2]))
                    x=H(x+H(key[j+3]*q[j+3]))
                    acc=F(acc+x)
                clamped.append(acc)
            scores.append(outputs(clamped))
        values.append(scores)
    return values


CASES = [(32831, 2, 6), (65535, 3, 0), (131071, 4, 0), (250112, 2, 0),
         (250112, 3, 0), (250112, 4, 0), (262208, 4, 0)]


@lru_cache(None)
def compare(keys, width, mode, folders=None):
    """Count differences using the joint key and mask period. Optionally match all bytes."""
    values = generate(width, mode == 6)
    period = len(values[0]) * 19
    mismatch = 0
    worst = 0.0
    for t, row in enumerate(values):
        seq = [(-math.inf, -math.inf) if (i + keys*t) % 19 == 1 else row[i % len(row)]
               for i in range(period)]
        for i, (a, b) in enumerate(seq):
            if a != b:
                mismatch += (keys + period - 1 - i) // period
                worst = max(worst, abs(a - b))
        for j, root in enumerate(folders or ()):
            path = root / f"{keys}_{width}_{mode}" / "scores.f32"
            span = struct.pack(f"<{period}f", *(x[j] for x in seq))
            expected = (span * ((keys + period - 1)//period))[:keys*4]
            with path.open("rb") as f:
                f.seek(keys*t*4)
                if path.stat().st_size != keys*width*4 or f.read(keys*4) != expected:
                    raise ValueError("scalar replay differs")
    return mismatch, worst


if __name__ == "__main__":
    for shape in CASES:
        print(*shape, *compare(*shape))
