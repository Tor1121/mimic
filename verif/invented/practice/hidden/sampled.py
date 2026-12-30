"""48 MHz endpoint and reproducible timing trials. Only resolved levels enter."""
import sys
from multiprocessing import Pool
from engine import specs,decode
from link import Source,Requester,run,check,Failure,observe
import batch1,batch2,batch3,batch4

PAD=42
PHASES=(0,7,14)
SEEDS=range(5)

def clamp(t,l,r): return min(r,max(l,t))

def closing(a, mask, duration, d):
    return mask==a.seal[d] and a.closing[0]-PAD<=duration<=a.closing[1]+PAD

def received(a, spans, d):
    if len(spans)<5 or spans[0][0]!=a.lead[d]: return None
    length=spans[0][1]
    low,high=a.headers[d]
    if not low-PAD<=length<=high+PAD: return None
    if a.hard:
        units=range(max(low,length-PAD)//8,min(high,length+PAD)//8+1)
    else:
        units=[1]
    for u in units:
        first=clamp(length,8*u,8*u+7) if a.hard else clamp(length,low,high)
        fixed=[(a.lead[d],first)]
        bands=[(k*u,k*u+45) for k in (1,2,4)] if a.hard else [(1000,1280),(2100,2350),(3200,3600)]
        for m,t in spans[1:-1]:
            for l,r in bands:
                if l-PAD<=t<=r+PAD:
                    t=clamp(t,l,r)
                    break
            fixed.append((m,t))
        m,t=spans[-1]
        if not closing(a,m,t,d): return None
        fixed.append((m,clamp(t,*a.closing)))
        value=decode(a,fixed,d)
        if value is not None: return value
    return None


class Sampled(Source):
    """Absolute times are integer ns. Edges are floor(phase + n * 125/6).
    Quantize by index, with no cumulative period rounding. A coincident
    change is visible at that edge, but output is scheduled in the future.
    """
    def __init__(self,a,phase=0):
        super().__init__(a)
        self.phase=phase
        self.state=a.initial()
        self.last=0
        self.pending=None
        self.locked=True
        self.buf=[]
        self.accepted=[]
        self.receipts=[]
        self.reply_end=None
        self.want=None

    def edge(self,t):
        # First rational edge at or after t, represented in whole ns.
        return self.phase+(((t-self.phase)*6+124)//125)*125//6

    def schedule_answer(self,t,x):
        a=self.spec
        y,self.state=a.apply(self.state,x)
        self.accepted.append(x)
        lo,hi=a.window(x)
        start=self.edge(t+(lo+hi)//2)
        # The simulated circuit knows only the sampled end, never the
        # physical request end. Leave room for the full receive latency.
        assert lo<=start-t and start-t+PAD<=hi
        cursor=start
        def choose(left,right):
            nonlocal cursor
            following=self.edge(cursor+left)
            width=following-cursor
            assert left<=width<=right
            cursor=following
            return width
        spans=a.frame(y,1,choose)
        self.schedule(start,a.route_answer(x,spans))
        self.reply_end=cursor
        if hasattr(a,'receipt'):
            self.want=a.receipt(y)
        self.locked=True
        self.buf=[]

    def sample(self,t,changes):
        a=self.spec
        old=self.bus
        self.bus=observe(old,a.wires,changes)
        duration=t-self.last
        self.last=t
        if old==0 and duration>=a.quiet-PAD:
            self.locked=False
            self.buf=[]
            self.want=None
            return
        if self.locked:
            if self.want is None or t<=self.reply_end: return
            if not self.buf:
                self.receipt_delay=t-self.reply_end
                self.buf=[None]
                return
            self.buf.append((old,duration))
            if not self.bus and closing(a,old,duration,2):
                actual=received(a,self.buf[1:],2)
                if actual==self.want and a.reverse[0]-PAD<=self.receipt_delay<=a.reverse[1]+PAD:
                    self.receipts.append(actual)
                self.want=None
                self.buf=[]
            return
        self.buf.append((old,duration))
        if not self.bus and closing(a,old,duration,0):
            self.locked=True
            x=received(a,self.buf,0)
            self.buf=[]
            if x is not None: self.schedule_answer(t,x)

    def step(self,t,changes,wake):
        out={}
        if changes:
            sampled=self.edge(t)
            assert self.pending is None and t<=sampled<=t+PAD
            if sampled==t: self.sample(t,changes)
            else: self.pending=(sampled,changes.copy())
        if wake:
            if self.pending and self.pending[0]==t:
                _,changes=self.pending
                self.pending=None
                self.sample(t,changes)
            if self.queue and self.queue[-1][0]==t:
                assert self.edge(t)==t
                out=self.emit(t)
        deadline=self.queue[-1][0] if self.queue else None
        if self.pending:
            deadline=self.pending[0] if deadline is None else min(deadline,self.pending[0])
        return out,deadline

def trial(task):
    i,seed,phase,mode=task
    a=specs[i]
    src=Requester(a,seed,mode)
    peer=Sampled(a,phase)
    expected=[y for kind,x,y in src.cases]
    wanted=[x for kind,x,y in src.cases if y is not None]
    try:
        capture,end=run(a,src,peer)
        answers=check(a,capture,end)
        if answers!=expected or wanted!=peer.accepted: raise Failure('trial sequence')
        if hasattr(a,'receipt') and peer.receipts!=[a.receipt(y) for y in expected if y is not None]:
            raise Failure('receipt sequence')
    except Failure as exc:
        diagnostic=str(exc)
        if diagnostic.startswith('request '):
            index=int(diagnostic.split(',')[0].split()[1])-1
            diagnostic+=' ['+src.cases[index][0]+']'
        return task,diagnostic
    return task,'PASS'

if __name__=='__main__':
    if not __debug__: raise SystemExit('Run without -O')
    modes=sys.argv[1:] or ['vary']
    jobs=[(i,s,p,m) for i in sorted(specs) for m in modes for s in SEEDS for p in PHASES]
    failed=set()
    with Pool(4) as pool:
        for task,status in pool.imap(trial,jobs,chunksize=3):
            print(*task,status,flush=True)
            if status!='PASS': failed.add(task[0])
    print('Passed all schedules:',len(specs)-len(failed),'of',len(specs))
    if failed: sys.exit(1)
