"""Run one batch with python3 verify.py 1, or omit the number for the full suite."""
import importlib
from multiprocessing import Pool
import sys
from engine import specs
from link import Requester, Device, run, check, FAULTS, Failure

def test(task):
    number,mode,seed=task
    importlib.import_module('batch%d'%((number-1)//10+1))
    a=specs[number]
    rejections=[]
    for fault in (None,)+FAULTS:
        r=Requester(a,seed,mode)
        dev=Device(a,seed,mode,fault)
        trace,end=run(a,r,dev)
        expected=[y for _,x,y in r.cases]
        assert len(expected)==40 and expected.count(None)==12
        try: actual=check(a,trace,end)
        except Failure as error:
            if not fault: raise
            rejections.append(str(error))
        else:
            assert not fault and actual==expected,(task,fault)
            if a.hard: assert dev.receipts==[a.receipt(y) for y in expected if y is not None]
            events=len(trace)
    assert len(rejections)==5
    return number,mode,seed,events,rejections

if __name__=='__main__':
    if not __debug__: raise SystemExit('Run without -O')
    batches=[int(sys.argv[1])] if len(sys.argv)>1 else range(1,5)
    for batch in batches:
        tasks=[(i,m,s) for i in range(batch*10-9,min(batch*10,2)+1)
               for m,s in ([('vary',j) for j in range(20)]+[('min',-1),('max',2**100+1)])]
        if not tasks: continue
        with Pool(4) as pool:
            for result in pool.imap(test,tasks):
                print(*result,flush=True)
