"""Supplemental bounds, independence of clocks and recovery tests."""
from engine import specs,decode,edges
from link import Device,Requester,check,run,Failure,timing
import sys,importlib

def stress(a):
    # All lengths in both directions including outside the payload limits.
    for d in (0,1):
        for n in range(1,34):
            x=[(j*87+n*3)%256 for j in range(n)]
            for pick in (min,max):
                raw=a.frame(x,d,pick)
                assert decode(a,raw,d)==(x if n<=32 else None)
                if n<=32:
                    first,last=raw[0],raw[-1]
                    diff=-100 if pick==min else 100
                    assert decode(a,[(first[0],first[1]+diff)]+raw[1:],d) is None
                    assert decode(a,raw[:-1]+[(last[0],last[1]+diff)],d) is None
        for val in range(256):
            assert decode(a,a.frame([val],d,min),d)==[val]
    for rmode,dmode in [('max','min'),('min','max')]:
        source=Requester(a,987654321,rmode)
        tr,end=run(a,source,Device(a,89,dmode))
        assert check(a,tr,end)==[y for kind,x,y in source.cases]
    # Lost reply and damaged trace controls. Failure must come from the observer.
    class Silent:
        def step(self,t,changes,wake): return {},None
    def reject(trace,end,reason,count=40):
        try: check(a,trace,end,count)
        except Failure as e:
            assert reason in str(e),e
        else: raise AssertionError(reason)
    reject(*run(a,Requester(a,44),Silent()),'missing answer')
    tr,end=run(a,Requester(a,44),Device(a))
    reject(tr,tr[-1][0]+a.quiet-100,'unfinished observation')
    reject(tr[:1]+[(tr[0][0]+150,{w:1 for w in tr[0][1]})]+tr[1:],end,'too fast')
    if a.hard:
        for pick in (min,max):
            for n in (1,2,32):
                x=list(range(n))
                raw=a.frame(x,0,pick,'repair')
                assert decode(a,raw,0)==x
                assert decode(a,a.frame(x,0,pick,'restart'),0) is None
                # Repeated prefix erasure, damaged marker, damaged committed prefix.
                idx=next(i for i,(mask,_) in enumerate(raw) if mask==a.marker)
                twice=raw[:idx+1]+raw[idx-2:]
                assert decode(a,twice,0)==x
                damaged=raw[:]
                damaged[idx]=(a.marker,580)
                assert decode(a,damaged,0) is None
                damaged=raw[:]
                damaged[2]=(damaged[2][0],620)
                assert decode(a,damaged,0) is None
            for v in range(256):
                assert decode(a,a.frame([v],2,pick),2)==[v]
                assert decode(a,a.frame([v],2,pick,'check'),2) is None
            # Capture the first complete exchange then remove or damage its receipt.
            src=Requester(a,44,'min')
            dev=Device(a,44,'min')
            t,e=run(a,src,dev)
            assert len(dev.receipts)==28
            x=src.cases[0][1]
            y=src.cases[0][2]
            cut=2+len(a.frame(x,0,min))+len(a.frame(y,1,min))
            prefix=t[:cut]
            at=prefix[-1][0]
            reject(prefix,at+a.quiet,'missing receipt',1)
            for z,kind,delay,reason in [(a.receipt(y),'check',800,'receipt mismatch'),
                                        ([a.receipt(y)[0]^1],'ok',800,'receipt mismatch'),
                                        (a.receipt(y),'ok',2350,'receipt time')]:
                old=0
                capture=prefix[:]
                for ns,m in edges(at+delay,a.frame(z,2,pick,kind)):
                    changes={w:int(not (m>>i&1)) for i,w in enumerate(a.wires)
                             if (old^m)>>i&1}
                    capture.append((ns,changes))
                    old=m
                reject(capture,capture[-1][0]+a.quiet,reason,1)
    print(a.id,a.name,'PASS')

if __name__=='__main__':
    if not __debug__: raise SystemExit('Run without -O')
    for j in (sys.argv[1:] or '1234'):
        importlib.import_module('batch'+j)
    for a in specs.values(): stress(a)
