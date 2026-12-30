"""Verify practice timing bands, clock calibration extrema and negative stimuli."""
from engine import specs,decode
import batch1

def apart(bands):
    intervals=sorted(bands)
    for (_,right),(left,_) in zip(intervals,intervals[1:]):
        assert left-right>=100,(left,right)

def audit(a):
    if a.hard:
        lo,hi=(a.unit(b) for b in a.headers[0])
        bands=[(k*lo,k*hi+45) for k in (1,2,3,4)]
        apart(bands+[(a.illegal,a.illegal),a.closing,a.headers[0],a.unknown,(a.quiet,a.quiet)])
        apart(bands+[(580,580)])
        assert a.reverse[1]+200<=a.quiet
    else:
        bands=[(1000,1280),(2100,2350),(3200,3600)]
        apart(bands+[(a.illegal,a.illegal),a.closing,*a.headers,a.unknown,(a.quiet,a.quiet)])
    for v in range(256):
        low,high=a.window([v])
        assert 250<=low<=high and 2000<=high<=a.quiet-200
    for pick in (min,max):
        for kind in ('unknown','timing'):
            runs=a.frame([1,2,3],0,pick,kind)
            assert decode(a,runs,0) is None
            if kind=='timing': assert runs[2][1]==a.illegal

if __name__=='__main__':
    if not __debug__: raise SystemExit('Run without -O')
    for a in specs.values(): audit(a)
    print('Timing audits passed:',len(specs))
