const alarmUi=(()=>{
  const chart=pages.warning;
  const tape=Object.fromEntries(Object.entries(chart.tapes).map(([id,a])=>[id,Uint8Array.from(atob(a),c=>c.charCodeAt(0))]));
  let preset=[46,309,660,1494,1996],results;
  const originalNote=el('warnNote').textContent,originalHow=el('warnHow').textContent;
  const mode=()=>Number(fair)+''+Number(layers);
  const slider=el('warnSlider'),n=chart.n;
  let fair=true,layers=true,focus=660,firstDetail=0,zoom=1;
  const digit=n=>n.toString(16).toUpperCase();
  const pad=70;
  function overview(b){
    const w=width('warnAll'),span=w-pad-6;
    const x=t=>pad+span*t/n;
    let s='';
    const tracks=[['Request',0,1,blue],['SM3 busy',2,8,green],['GPIO14',1,64,gold]];
    tracks.forEach(([name,field,mask,color],i)=>{
      const y=5+27*i;
      s+=text(0,y+13,name)+rect(pad,y,span,18,grid,3);
      let a=-1;
      for(let t=0;t<=n;t++){
        const high=t<n&&(b[t*3+field]&mask);
        if(high&&a<0)a=t;
        if(!high&&a>=0){s+=rect(x(a),y,Math.max(1,x(t)-x(a)),18,color,2);a=-1}
      }
    });
    s+=line(x(focus+.5),1,x(focus+.5),82,'#fff',1.5);
    for(let t=0;t<=n;t+=w<390?1250:500)s+=text(x(t),96,fmt(t),'#b8ccc9',t===0?'start':t===n?'end':'middle',10);
    svg('warnAll',w,106,s);
  }
  function detail(value,live){
    const w=width('warnDetail'),span=w-pad-6;
    zoom=Math.min(23,Math.max(5,2*Math.floor(span/54)+1));
    firstDetail=clamp(focus-Math.floor(zoom/2),0,n-zoom);
    const pitch=span/zoom;
    let s=text(0,19,'Live')+text(0,49,'Display');
    for(let i=0;i<zoom;i++){
      const t=firstDetail+i,x=pad+i*pitch,selected=t===focus;
      const a=live(t),b=value(t);
      for(let row=0;row<2;row++){
        const color=row?gold:blue,y=30*row;
        s+=rect(x+1,y+1,pitch-2,25,selected?color:row&&a!==b?'#524630':grid,3);
        s+=text(x+pitch/2,y+18,digit(row?b:a),selected?paper:color,'middle',14);
      }
      if(selected||((i===0||i===zoom-1)&&Math.abs(t-focus)>1)){
        s+=text(x+pitch/2,74,t,selected?'#fff':'#b8ccc9','middle',10);
      }
    }
    svg('warnDetail',w,82,s);
    set('warnZoom',zoom+' consecutive clocks');
  }
  function draw(t=focus){
    focus=clamp(t,0,n-1);
    const b=results?results[mode()].samples:tape[chart.series[mode()]];
    if(results) {
      const run=results[mode()],t=run.request,a=run.release;
      const status=a===null?'Fixed priority kept SM3 waiting through clock 2,499.':
        'Fair order released SM3 at '+a+' after '+(a-t)+' clocks. Its first instruction ran on clock '+(a+1)+'.';
      set('warnNote','Input at '+(t-4)+' · Page request at '+t+' · '+status);
    }
    const value=i=>b[i*3+1]&15,live=i=>i>=2?(b[(i-2)*3]>>1)&15:0;
    slider.value=focus;
    el('warnPrev').disabled=focus===0;el('warnNext').disabled=focus===n-1;
    select('warnJump',preset.indexOf(focus));
    for(const [id,enabled] of [['warnFair',fair],['warnLayers',layers]]){
      el(id).setAttribute('aria-pressed',String(enabled));
      el(id).querySelector('span').textContent=enabled?'On':'Off';
    }
    const high=!!(b[focus*3+1]&64),busy=!!(b[focus*3+2]&8),request=!!(b[focus*3]&1);
    set('warnTime','Clock '+fmt(focus));
    set('warnLive',digit(live(focus)));set('warnActual',digit(value(focus)));
    set('warnFlag',high?'GPIO14 high':'GPIO14 low');
    set('warnState','Request '+(request?'high':'low')+' · SM3 '+(busy?'waiting for a page':'free to run'));
    let note;
    if(!fair)note='Fixed priority keeps serving SM0 and SM1. SM3 never loads the warning. Both settings of the output controls leave the live number visible.';
    else if(!layers)note='Both pages load. SM2 overwrites each warning on the next clock. At 660 and 1,996 a zero hides the live number for one clock.';
    else if(focus===660||focus===1996)note='The transparent OUT drops the warning and GPIO14 together. The current number '+digit(live(focus))+' is visible immediately. Turn output controls off to see the blank clock.';
    else if(high)note='SM3 keeps its last write. SM2 is still producing new values behind it. After the three opening F digits the display holds '+(focus<660?'A':'5')+' until release.';
    else if(busy)note='The live value stays visible during the page load. Each of the other machines can take at most one turn ahead of SM3.';
    else note='SM2 mirrors the input with two clocks of synchronizer latency. Select a warning or a release to inspect the shared outputs.';
    set('warnResult',note);overview(b);detail(value,live);
  }
  on('warnFair',()=>{fair=!fair;draw()});on('warnLayers',()=>{layers=!layers;draw()});
  on('warnPrev',()=>draw(focus-1));on('warnNext',()=>draw(focus+1));
  slider.oninput=()=>draw(Number(slider.value));
  group('warnJump',i=>draw(preset[i]));
  for(const id of ['warnAll','warnDetail']){
    el(id).onclick=e=>{
      const area=el(id).getBoundingClientRect();
      const ratio=clamp((e.clientX-area.left-pad)/(area.width-pad-6),0,1);
      const count=id==='warnAll'?n:zoom;
      draw((id==='warnAll'?0:firstDetail)+Math.min(count-1,Math.floor(ratio*count)));
    };
  }
  function apply(newData){
    results=newData;
    el('warnOriginal').hidden=el('warnSave').hidden=!results;
    set('warnSource',results?'Same program · Four new simulations':'Same program · Four recordings');
    set('warnHow',results?'Each clock reads the PAGE_LOAD register before the edge and samples the display after it. Save replay exports the selected mode including the upload.':originalHow);
    if(results){
      const run=results['11'];
      preset=[run.request,run.starts[0]+9,660,run.starts[1]+6,1996];
      draw(run.release);
    } else {
      set('warnNote',originalNote);
      preset=[46,309,660,1494,1996];
      draw(660);
    }
  }
  return {draw,apply,mode,current:()=>results[mode()]};
})();
