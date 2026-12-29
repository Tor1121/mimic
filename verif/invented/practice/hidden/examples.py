"""Replay the public worked examples from their absolute pin traces."""
from pathlib import Path
import re
import sys
from engine import specs
import batch1, batch2, batch3, batch4
from link import check, Device

def verify(folder,a):
    text=next(folder.glob('%02d_*.txt'%a.id)).read_text()
    pages=text.split('\f')
    assert len(pages)==2
    assert all(len(p.splitlines())<=58 and max(map(len,p.splitlines()))<=84 for p in pages)
    answer=re.search(r'Answer +([0-9A-F ]+) +coded',pages[1]).group(1)
    events=[]
    state=set()
    for time,pins in re.findall(r'(\d+)/([A-D]+|-)',pages[1].split('REQUEST    ')[1]):
        new=set(pins)-{'-'}
        events.append((int(time),{w:int(w not in new) for w in state^new}))
        state=new
    assert check(a,events,events[-1][0]+a.quiet,1)==[list(bytes.fromhex(answer))]
    device=Device(a,mode='min')
    assert device.step(0,{},True)==({},None)
    alarm=None
    for t,edges in events:
        if alarm is not None:
            assert t==alarm
            out,alarm=device.step(t,{},True)
            assert out=={w:None if v else 0 for w,v in edges.items()}
        out,alarm=device.step(t,edges,False)
        assert not out
    assert alarm is None
    print(a.id,a.name,len(events),'printed events passed')

if __name__=='__main__':
    if not __debug__: raise SystemExit('Run without -O')
    for a in specs.values(): verify(Path(sys.argv[1]),a)
