import re,sys,glob,klayout.db as kdb
lef=glob.glob('tt_submission/*.lef')[0]; gds=glob.glob('tt_submission/*.gds')[0]
print(lef,gds)
t=open(lef).read(); pins={}
for m in re.finditer(r'^\s*PIN (\S+)(.*?)^\s*END \1\s*$',t,re.S|re.M):
    use=re.search(r'USE (\w+)',m[2]); layer=None; r=[]
    for l in m[2].splitlines():
        a=re.match(r'\s*LAYER (\S+)',l); b=re.match(r'\s*RECT ([-\d.]+) ([-\d.]+) ([-\d.]+) ([-\d.]+)',l)
        if a: layer=a[1]
        if b: r.append((layer,)+tuple(float(x) for x in b.groups()))
    pins[m[1]]=(use and use[1],r)
for p,(u,r) in pins.items():
    if u in('POWER','GROUND'): print('LEF',p,u,len(r),'rects',sorted({x[0] for x in r}),r[:2])
ly=kdb.Layout(); ly.read(gds); top=[c for c in ly.top_cells() if c.name.startswith('tt_um')][0]
N={8:'Metal1',10:'Metal2',30:'Metal3',50:'Metal4',67:'Metal5',126:'TopMetal1',134:'TopMetal2'}
bad=0
regs={}
def reg(l,dt):
    k=(l,dt)
    if k not in regs:
        i=ly.find_layer(l,dt); regs[k]=kdb.Region(top.begin_shapes_rec(i)).merged() if i is not None else kdb.Region()
    return regs[k]
inv={v:k for k,v in N.items()}
for p,(u,r) in pins.items():
    for l,x0,y0,x1,y1 in r:
        b=kdb.Region(kdb.DBox(x0,y0,x1,y1).to_itype(ly.dbu)); g=reg(inv[l],0)
        d=(b-g).area()
        if d: bad+=1; print('NOT COVERED by metal',p,l,x0,y0,x1,y1,d) if bad<20 else None
print('labels:')
for li in ly.layer_indexes():
    info=ly.get_info(li)
    for s in top.shapes(li).each():
        if s.is_text() and s.text_string in('VPWR','VGND','VDPWR','VAPWR'):
            pt=s.text.trans.disp; q=[(p,r2) for p,(u,rr) in pins.items() for r2 in rr if u in('POWER','GROUND') and r2[1]<=pt.x*ly.dbu<=r2[3] and r2[2]<=pt.y*ly.dbu<=r2[4]]
            print(info,s.text_string,pt.x*ly.dbu,pt.y*ly.dbu,'in LEF pin',{a for a,_ in q})
# pin-purpose shapes against the LEF, both ways
for l in {x[0] for p,(u,r) in pins.items() if u in('POWER','GROUND') for x in r}:
    pin=reg(inv[l],2); lefr=kdb.Region()
    for p,(u,r) in pins.items():
        for x in r:
            if x[0]==l: lefr.insert(kdb.DBox(*x[1:]).to_itype(ly.dbu))
    lefr.merge(); print(l,'GDS pin shapes',pin.count(),'LEF rects',lefr.count(),'xor area um2',(pin^lefr).area()*ly.dbu**2)
print('all pins:',len(pins),'LEF rects without metal:',bad)
i=ly.find_layer(50,2); t=kdb.Region(top.shapes(i)).merged(); a=kdb.Region(top.begin_shapes_rec(i)).merged()
print('top level only: GDS pin shapes',t.count(),'xor with LEF um2',(t^lefr).area()*ly.dbu**2)
rest=a-t; print('others',rest.count(),'bbox',rest.bbox().to_dtype(ly.dbu))
for inst in top.each_inst():
    if 'RM_IHP' in inst.cell.name: print(inst.cell.name,inst.bbox().to_dtype(ly.dbu)); print('others outside the macro:',(rest-kdb.Region(inst.bbox())).area())
