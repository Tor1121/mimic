"""Recreate the draws using the sealed reference peer, independently of candidate scoring."""
from collections import Counter
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

here=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(here))
import invented

def check(bundle,ids):
    sys.path.insert(0,str(bundle))
    import engine, link
    for batch in sorted(bundle.glob('batch*.py')):
        import_module(batch.stem)
    response=json.loads((here/'drand.json').read_text())
    beacon=invented.beacon(response)
    for n in ids:
        spec=engine.specs[n]
        for i,(mode,seed,phase) in enumerate(invented.runs(beacon,n)):
            digest=sha256(f'invented:{beacon}:{n}:{i}'.encode()).digest()
            assert seed==int.from_bytes(digest[:4],'big') and phase==digest[4]%21
            requester=link.Requester(spec,seed,mode)
            device=link.Device(spec,seed,mode)
            trace,end=link.run(spec,requester,device,100_000_000)
            expected=[y for _,_,y in requester.cases]
            assert len(expected)==40 and expected.count(None)==12
            assert link.check(spec,trace,end)==expected
            assert requester.cases[0][1]==[53]
            kinds=Counter(k for k,_,_ in requester.cases)
            receipts=len(getattr(device,'receipts',[]))
            assert receipts==(28 if n>40 else 0)
            print(f'{n:02}',i,mode,seed,phase,*[kinds[k] for k in
                ('ok','repair','check','unknown','short','timing','restart')],receipts,
                len(trace),end,sep='\t',flush=True)
    sys.path.pop(0)
    for name in ['engine','link']+[f.stem for f in bundle.glob('*.py')]:
        sys.modules.pop(name,None)

print('id\trun\tmode\tseed\tphase\tok\trepair\tcheck\tunknown\tshort\ttiming\trestart\treceipts\tevents\tend_ns')
for file,ids in [('hidden-v3.zip',range(1,27)),('hidden-hard2.zip',range(41,55))]:
    with TemporaryDirectory() as path:
        check(invented.unpack(here/'sealed'/file,file,path),ids)
