"""Public endpoint contract is specified in INTERFACE.txt."""
import random
from engine import decode, edges, terminal, read_header

def timing(seed,mode):
    if mode=='min': return min
    if mode=='max': return max
    if mode!='vary': raise ValueError(mode)
    return random.Random(seed).randint

def vectors(a,seed):
    r=random.Random(seed)
    kinds=['ok']*40
    # Preserve coverage anchors while independently moving the negative trials.
    anchors={0,1,3,5,6,8,9,12,16,24,28,32,35,39}
    slots=r.sample(sorted(set(range(40))-anchors),12)
    failures=['check','unknown','short','timing']*3
    if a.hard:
        for i in (1,8,16,24,32,39): kinds[i]='repair'
        failures[3]='restart'
    for i,kind in zip(slots,failures):
        kinds[i]=kind
    s=a.initial()
    for i,kind in enumerate(kinds):
        n={0:1,1:2,3:32,5:3,6:4,9:8,12:16,28:1,35:1,39:5}.get(i,r.randint(1,7))
        x=[r.randrange(256) for _ in range(n)]
        if i==0: x=[0x35]
        if i==5: x=[0,255,0]
        if i==9: x=[0x55,0xaa]*4
        if i in (12,28,35): x[0]=0x35
        if kind in ('ok','repair'):
            y,s=a.apply(s,x)
        else: y=None
        yield kind,x,y

def observe(current,wires,changes):
    for w,v in changes.items():
        bit=1<<wires.index(w)
        current=(current & ~bit) if v else (current | bit)
    return current

class Source:
    def __init__(self,a):
        self.spec=a
        self.queue=[]
        self.bus=self.drive=0
    def schedule(self,t,spans):
        self.queue=list(edges(t,spans))[::-1]
    def emit(self,t):
        _,new=self.queue.pop()
        diff=self.drive^new
        self.drive=new
        return {w:0 if new>>i&1 else None for i,w in enumerate(self.spec.wires) if diff>>i&1}

class Inbox:
    """Collect one closed turn after a local transmission."""
    def __init__(self,a,d,at,window,expected):
        self.a,self.d,self.at,self.window,self.expected=a,d,at,window,expected
        self.last=at
        self.start=None
        self.spans=[]
        self.closed=False

    def feed(self,t,old,new):
        if self.closed: return
        if self.start is None:
            self.start=t
        else:
            self.spans.append((old,t-self.last))
            if new==0 and terminal(self.a,self.spans[-1],self.d):
                self.closed=True
                lo,hi=self.window
                if lo<=self.start-self.at<=hi:
                    data=decode(self.a,self.spans,self.d)
                    if data is not None and data==self.expected: return data
        self.last=t

class Requester(Source):
    def __init__(self,a,seed,mode='vary'):
        super().__init__(a)
        self.cases=list(vectors(a,seed))
        self.pick=timing(seed^12389,mode)
        self.index=0
        self.next=a.quiet
        self.inbox=None
        self.finish=None
        self.sending_receipt=False

    def step(self,t,changes,wake):
        a=self.spec
        old=self.bus
        self.bus=observe(old,a.wires,changes)
        out={}
        if wake and not self.queue and self.next==t:
            kind,x,_=self.cases[self.index]
            self.index+=1
            self.inbox=None
            self.sending_receipt=False
            self.schedule(t,a.frame(x,0,self.pick,kind))
        if wake and self.queue:
            out=self.emit(t)
            self.next=self.queue[-1][0] if self.queue else None
            if not self.queue: self.finish=t
        if changes and not self.queue:
            self.next=None if self.bus or self.index==40 else t+a.quiet
            if t==self.finish:
                _,x,y=self.cases[self.index-1]
                if a.hard and not self.sending_receipt and y is not None:
                    self.inbox=Inbox(a,1,t,a.window(x),y)
            elif self.inbox:
                y=self.inbox.feed(t,old,self.bus)
                if y is not None:
                    self.inbox=None
                    self.sending_receipt=True
                    self.next=t+self.pick(*a.reverse)
                    self.schedule(self.next,a.frame(a.receipt(y),2,self.pick))
        return out,self.next

FAULTS=('wrong_value','late','bad_check','accept_unknown','cut_answer')

class Device(Source):
    def __init__(self,a,seed=0,mode='vary',fault=None):
        super().__init__(a)
        self.pick=timing(seed^827737,mode)
        self.state=a.initial()
        self.fault=fault
        self.last=0
        self.spans=[]
        self.done=False
        self.inbox=None
        self.receipts=[]
        self.receipt_due=None

    def answer(self,t):
        a=self.spec
        buf=self.spans
        x=decode(a,buf,0)
        if self.fault=='accept_unknown' and not x:
            x=decode(a,a.relabel(buf),0)
        if x is None: return
        y,self.state=a.apply(self.state,x)
        if self.fault=='wrong_value': y[0]^=1
        window=a.window(x)
        start=t+(window[1]+100 if self.fault=='late' else self.pick(*window))
        reply=a.frame(y,1,self.pick,'check' if self.fault=='bad_check' else 'ok')
        if self.fault=='cut_answer': reply=reply[:-2]
        self.schedule(start,a.route_answer(x,reply))
        if a.hard:
            self.receipt_due=self.queue[0][0]
            self.inbox=Inbox(a,2,self.receipt_due,a.reverse,a.receipt(y))

    def step(self,t,changes,wake):
        a=self.spec
        if changes:
            old=self.bus
            self.bus=observe(old,a.wires,changes)
            length=t-self.last
            self.last=t
            if not old and length>=a.quiet:
                self.done=False
                self.inbox=None
                self.spans=[]
            elif self.inbox and t>self.receipt_due:
                z=self.inbox.feed(t,old,self.bus)
                if z is not None: self.receipts.append(z)
            elif not self.done:
                self.spans.append((old,length))
                if not self.bus and terminal(a,self.spans[-1]):
                    self.done=True
                    self.answer(t)
                    self.spans=[]
        out=self.emit(t) if wake and self.queue else {}
        return out,self.queue[-1][0] if self.queue else None

class Failure(ValueError):
    pass

def require(test,message):
    if not test: raise Failure(message)

def check(a,trace,end,count=40):
    """Only the resolved level changes, end of observation and fixed test size enter."""
    s=a.initial()
    last=0
    m=0
    recent={}
    spans=[]
    frames=[]
    for t,changes in trace:
        require(type(t)==int and last<t<=end and changes,'event order')
        for w,v in changes.items():
            require(isinstance(w,str) and len(w)==1 and w in a.wires and v in (0,1),'wire or level')
            require(t-recent.get(w,-250)>=250,'too fast')
            recent[w]=t
        new=observe(m,a.wires,changes)
        require((m^new).bit_count()==len(changes),'redundant edge')
        if not m and t-last>=a.quiet:
            if spans: frames.append(spans)
            spans=[]
        else:
            require(last!=0,'initial quiet')
            spans.append((m,t-last))
        m,last=new,t
    require(not m and end-last>=a.quiet,'unfinished observation')
    if spans: frames.append(spans)
    require(len(frames)==count,'request count')
    answers=[]
    for idx,frame in enumerate(frames,1):
        prefix='request %d, '%idx
        cut=next((j+1 for j,w in enumerate(frame) if terminal(a,w) and
                  (j+1==len(frame) or frame[j+1][0]==0)),len(frame))
        req=frame[:cut]
        x=decode(a,req,0)
        if x is None and cut==len(frame):
            # A second leader on any eligible answer lane is outside the test
            # generator's damaged-request alphabet, even on a routed return.
            lanes=[a.lead[1]]
            for m,t in req[1:]:
                if m in lanes and m.bit_count()==1:
                    require(not read_header(a,[(a.lead[1],t)],1),prefix+'extra leader')
        tail=frame[cut:]
        if x is None:
            require(not tail,prefix+'expected silence')
            answers.append(None)
            continue
        y,s=a.apply(s,x)
        require(len(tail)>1,prefix+'missing answer')
        idle,delay=tail[0]
        lo,hi=a.window(x)
        require(not idle and lo<=delay<=hi,prefix+'turn time')
        answer=tail[1:]
        if a.hard:
            split=next((j+1 for j,w in enumerate(answer) if terminal(a,w,1)
                        and (j+1==len(answer) or answer[j+1][0]==0)),len(answer))
            receipt=answer[split:]
            answer=answer[:split]
        require(decode(a,a.route_answer(x,answer,True),1)==y,prefix+'answer mismatch')
        if a.hard:
            require(len(receipt)>1,prefix+'missing receipt')
            m,delay=receipt[0]
            require(not m and a.reverse[0]<=delay<=a.reverse[1],prefix+'receipt time')
            require(decode(a,receipt[1:],2)==a.receipt(y),prefix+'receipt mismatch')
        answers.append(y)
    return answers

def run(a,requester,device,limit=1000000):
    """Wake both endpoints on the same clock and merge their contributions atomically."""
    peers=(requester,device)
    drives=[{},{}]
    due=[0,0]
    levels=dict.fromkeys(a.wires,1)
    trace=[]
    for cycle in range(limit):
        t=min((v for v in due if v is not None),default=None)
        if t is None:
            return trace,(trace[-1][0] if trace else 0)+a.quiet
        changes={}
        for phase in range(2):
            changed=set()
            for i,side in enumerate(peers):
                wake=due[i]==t
                if wake or changes:
                    out,nxt=side.step(t,changes.copy(),wake)
                    require(nxt is None or type(nxt)==int and nxt>t,'invalid wake time')
                    due[i]=nxt
                    require(not out or wake,'unscheduled output')
                    for w,v in out.items():
                        require(w in levels and v in (None,0),'open drain')
                        drives[i][w]=v
                        changed.add(w)
            changes={}
            for w in sorted(changed):
                v=int(all(side.get(w) is None for side in drives))
                if v!=levels[w]:
                    changes[w]=levels[w]=v
            if not changes: break
            trace.append((t,changes))
    raise Failure('event limit')
