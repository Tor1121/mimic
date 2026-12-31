"""Run six misbehaving wire peers and controls against the sealed checkers."""
from importlib import import_module
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

here = Path(__file__).resolve().parent.parent
sys.path.insert(0,str(here))
import invented

def exercise(bundle, ids):
    sys.path.insert(0,str(bundle))
    import engine, link
    for batch in sorted(bundle.glob('batch*.py')):
        import_module(batch.stem)

    class Wrong(link.Device):
        def answer(self,t):
            a = self.spec
            x = engine.decode(a,self.spans,0)
            if x is None:
                if self.fault == 'answers damage':
                    # A well-formed reply to a fictitious one-byte payload.
                    x = [53]
                    y,_ = a.apply(a.initial(),x)
                    self.schedule(t+a.window(x)[0],a.route_answer(x,a.frame(y,1,min)))
                return
            if self.fault == 'silent':
                return
            if self.fault == 'reset':
                self.state = a.initial()
            y,self.state = a.apply(self.state,x)
            if self.fault == 'flip':
                y[0] ^= 1
            lo,hi = a.window(x)
            delay = {'early':lo-1, 'late':hi+1, 'upper':hi}.get(self.fault,lo)
            self.schedule(t+delay,a.route_answer(x,a.frame(y,1,self.pick)))
            if a.hard:
                self.receipt_due = self.queue[0][0]
                self.inbox = link.Inbox(a,2,self.receipt_due,a.reverse,a.receipt(x,y))

    class AlsoSinks(Wrong):
        # Sink one lane during the middle of the first request leader.
        def step(self,t,changes,wake):
            out,nxt = super().step(t,changes,wake)
            if t == self.spec.quiet and changes:
                self.lane = next(iter(changes))
                nxt = t+300
            elif wake and t == self.spec.quiet+300:
                out,nxt = {self.lane:0},t+300
            elif wake and t == self.spec.quiet+600:
                out = {self.lane:None}
                self.sank = True
            return out,nxt

    random = json.loads((here/'drand.json').read_text())['randomness']
    for n in ids:
        a = engine.specs[n]
        mode,seed,_ = invented.runs(random,n)[0]
        for fault,reason in [('lower','pass'),('upper','pass'),('flip','answer mismatch'),
                             ('late','turn time'),('early','turn time'),('answers damage','expected silence'),
                             ('reset','answer mismatch'),('silent','missing answer'),('overlap','pass')]:
            if fault=='reset' and a.initial() is None:
                continue
            peer = (AlsoSinks if fault=='overlap' else Wrong)(a,seed,mode,fault)
            requester = link.Requester(a,seed,mode)
            trace,end = link.run(a,requester,peer,100_000_000)
            if fault=='lower':
                control = trace,end
            if fault=='overlap':
                assert peer.sank and (trace,end)==control
            try:
                answers = link.check(a,trace,end)
                assert len(answers)==40 and answers==[y for _,_,y in requester.cases]
                result = 'pass'
            except link.Failure as e:
                result = str(e)
            print(f'{n:02}',seed,fault,result,sep='\t',flush=True)
            assert result.endswith(reason), result
    sys.path.pop(0)
    for name in ['engine','link']+[f.stem for f in bundle.glob('*.py')]:
        sys.modules.pop(name,None)

for file,ids in [('hidden-v3.zip',[4,18,21]),('hidden-hard2.zip',[53])]:
    with TemporaryDirectory() as path:
        exercise(invented.unpack(here/'sealed'/file,file,path),ids)
