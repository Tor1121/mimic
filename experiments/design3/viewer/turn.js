const turns=@@TURNS@@;
const routeUi=(()=>{
  const red="#ffac82";
  let trial=0,zoom=0,tick=612,clock=null,low=0,high=10240;
  const order=[6,0,1,2,3,4,5];
  let live;
  const record=()=>trial<0?live:turns[trial];
  const over=()=>record().overlap.reduce((s,[a,b])=>s+b-a,0);
  const usb=()=>record().usb;
  const scale=()=>high-low;
  const duration=()=>record().clocks;
  const rx=()=>record().rx;
  const tx=()=>record().tx;
  const active=e=>e&&e.start<=tick&&tick<e.stop;
  const activeUsb=()=>usb().find(active);
  const damaged=()=>record().fault;
  const markers=()=>{
    const values=[0,...[...usb(),tx(),rx()].filter(Boolean).flatMap(p=>[p.start,p.stop]),duration()-1];
    return [...new Set(values.filter(v=>v!==undefined))].sort((a,b)=>a-b);
  };
  function stamp(p){return p?'CLK '+fmt(p.start):'—'}
  function bytesAt(packet,start){
    if(!packet)return '';
    const data=packet.bytes;
    return data.slice(start*2,(start+4)*2)+data.slice((start+8)*2,(start+12)*2);
  }
  function octets(id,value,kind=''){
    const items=value?value.match(/../g):Array(8).fill('·');
    el(id).innerHTML=items.map(v=>'<b class="'+(value?kind:'absent')+'">'+v.toUpperCase()+'</b>').join('');
  }
  function card(){
    const d=record(),end=usb().at(-1),bad=damaged();
    const corrupt=bad==='usb_crc',drop=bad==='udp',lost=bad==='no_ack';
    el('labShow').setAttribute('aria-pressed',String(trial<0));
    set('turnIntro',trial<0?'Your simulation ran the compiled circuit from reset. The USB peripheral and network peer responded to its pins.':d.kernel?'A USB report reached a local UDP socket. The reply returned to the same USB port. The network stack was live and the chip was simulated.':
      'A USB report leaves as a network frame. The reply brings eight different bytes back to the same USB port.');
    set('turnVerdict',d.completed?'Exchange complete':lost?'Delivery unconfirmed':'Packet rejected');
    set('turnOutcome',d.completed?'Peripheral sent ACK':corrupt?'USB CRC16 failed':drop?'UDP checksum failed':'No ACK on the return');
    el('outcome').classList.toggle('fault',!!bad);
    const overlap=over();
    el('turnOver').innerHTML=fmt(overlap)+' <em>clocks</em>';
    const last=drop?rx().stop:end.stop;
    el('turnTime').innerHTML=(last/48).toFixed(3)+' <em>µs</em>';
    set('turnTimeLabel',d.completed?'Simulated through ACK':corrupt?'Through bad report':drop?'Through FCS':'Through USB data');
    set('reqBadge',corrupt?'CRC error':tx().bytes.length/2+' B frame');
    el('reqBadge').classList.toggle('damaged',corrupt);
    set('ansBadge',!rx()?'No reply':drop?'UDP error':lost?'No ACK':rx().bytes.length/2+' B frame');
    el('ansBadge').classList.toggle('damaged',!!bad);
    set('reqUsbTime',stamp(usb()[1]));set('reqNetTime',stamp(tx()));
    set('ansNetTime',stamp(rx()));set('ansUsbTime',stamp(usb()[3]));
    octets('reqUsb',d.request,corrupt?'damaged':'');octets('reqNet',bytesAt(tx(),54));
    octets('ansNet',bytesAt(rx(),44),drop?'damaged':'');
    octets('ansUsb',usb()[4]?.bytes.slice(2,18));
    set('reqCheck',d.kernel?'A local server received these eight bytes on UDP port 48000. A damaged datagram was rejected.':corrupt?'The CRC16 is wrong. The chip withholds ACK and leaves the Ethernet outputs idle.':
      'Both four-byte words reach the network with their complements. The outgoing FCS is valid.');
    set('ansCheck',d.auto&&d.completed?'The simulated peer reversed the bytes it decoded and XORed each with A5. USB device 11 acknowledged the reply.':d.kernel?'The server reversed the bytes and XORed each with A5. USB device 11 acknowledged all eight bytes.':drop?'The Ethernet FCS is good. The UDP checksum is wrong, so the chip never issues USB OUT.':
      !rx()?'Without a network request, there is no reply or USB OUT transfer.':
      lost?'All eight bytes leave over USB. The peripheral stays silent.':
      'All eight bytes return to USB device 11, endpoint 1. The peripheral acknowledges DATA0.');
    el('turnStatus').classList.toggle('damaged',!!bad);
    set('turnStatus',bad?'Completion flag stays clear · IRQ6 set':'Completion flag set · Queues drained');
    const explanation=d.kernel?'<b>A reply from a real socket.</b> The simulator paused for the server. The chip checked the header for IP ID 0x'+d.kernel.ip_id.toString(16).toUpperCase()+', the UDP checksum and FCS before issuing USB OUT. The ACK and preamble drives overlap for '+fmt(overlap)+' clocks.':
      corrupt?'<b>No forwarding.</b> One flipped CRC bit stops the exchange before the network sees anything.':
      drop?'<b>Two independent checks.</b> The reply carries a correct Ethernet FCS over a datagram with an incorrect UDP checksum.':
      lost?'<b>Data sent, no confirmation.</b> The chip waits for the last ACK. A peer may have received the bytes even when its acknowledgement is lost.':
      trial===1?'<b>New request, same reply.</b> The all-zero report changes the USB stuffing and the outgoing Ethernet FCS. The peer chooses the same return value.':
      trial===2?'<b>Same request, new reply.</b> The Ethernet request stays identical. The chip sends 00 through 07 on the returning USB transfer.':
      '<b>'+fmt(overlap)+' clocks together.</b> The Ethernet preamble begins '+(tx().start-usb()[2].start)+' clocks after USB ACK drive starts. Ethernet continues alone for '+fmt(tx().stop-usb()[2].stop)+' clocks.';
    el('turnFact').innerHTML=explanation;
  }
  function map(){
    const w=width('routeMap'),small=w<470,x=w/2,box=small?64:100,gap=small?6:13;
    const centers=[box/2+2,x,w-box/2-2],p=activeUsb();
    const nodes=[['USB','Device 11'],['mimic','48 MHz'],['Ethernet',record().kernel?'UDP socket':'UDP peer']];
    const paths=[[p,p?.driver==='peer',green],[active(tx())||active(rx()),active(tx()),blue]];
    let s='';
    for(let i=0;i<2;i++){
      const [hot,forward,color]=paths[i];
      let a=centers[i]+box/2+gap,b=centers[i+1]-box/2-gap;
      s+=line(a,48,b,48,hot?color:'#416263',hot?2:1);
      if(hot){
        const dest=forward?b:a,sign=forward?-1:1;
        s+='<path d="M'+(dest+sign*6)+' 43L'+dest+' 48L'+(dest+sign*6)+' 53" fill="none" stroke="'+color+'" stroke-width="2"/>';
        const item=i===0?p:active(tx())?tx():rx();
        let pos=(tick-item.start)/(item.stop-item.start);
        if(!forward)pos=1-pos;
        s+='<circle cx="'+(a+(b-a)*pos)+'" cy="48" r="3.5" fill="'+color+'"/>';
      }
      if(b-a>43){
        const name=i===0?(p?p.packet.replace('damaged DATA','Bad CRC'):'USB idle'):(active(tx())?'Request':active(rx())?'Reply':'Link idle');
        s+=text((a+b)/2,35,name,hot?color:'#91aead','middle',b-a<72?9:11);
      }
    }
    nodes.forEach(([label,sub],i)=>{
      const cx=centers[i],hot=i===1||paths[i/2][0],fill=i===1?'#24494a':hot?'#1a3b40':'#193439';
      const c=i===0?green:i===1?'#edf6f0':blue;
      s+=rect(cx-box/2,21,box,54,fill,9,hot?c:'#446162');
      s+=text(cx,44,label,c,'middle',small?11:14);
      s+=text(cx,60,sub,'#c4d6d6','middle',small?9:11);
    });
    svg('routeMap',w,95,s);
  }
  function plot(){
    const w=width('turnTrace'),small=w<475,x0=small?59:86,span=w-x0-10;
    const x=n=>x0+span*(n-low)/scale();
    const lanes=small?['USB out','USB in','ETH out','ETH in']:['USB drive','USB peer','Ethernet TX','Ethernet RX'];
    const lines=small?4:6;
    let s='';
    for(let j=0;j<=lines;j++){
      let edge=Math.round(low+j*(scale()-1)/lines);
      s+=line(x(edge),20,x(edge),154,grid);
      s+=text(x(edge),171,fmt(edge),'#aec8c4',j===0?'start':j===lines?'end':'middle',10);
    }
    lanes.forEach((title,i)=>{
      const y=22+i*33;
      s+=text(0,y+14,title,i<2?green:blue,'start',small?10:11);
      s+=rect(x0,y,span,20,'#213b3e',3);
    });
    for(const [a,b] of record().overlap){
      const start=x(Math.max(low,a)),end=x(Math.min(b,high));
      if(end>start)s+=rect(start,14,Math.max(end-start,3),143,'#ffcb6c38',2)+line(start,14,start,157,gold,1.4);
    }
    function bar(p,lane,name,c){
      if(!p||p.stop<=low||p.start>=high)return;
      const a=x(Math.max(low,p.start)),b=x(Math.min(high,p.stop)),y=22+lane*33;
      const hot=active(p);
      s+=rect(a,y,Math.max(2,b-a),20,c,3,hot?'white':c);
      if(b-a>name.length*6.7+8)s+=text((a+b)/2,y+14,name,paper,'middle',11);
    }
    usb().forEach(p=>bar(p,p.driver==='chip'?0:1,p.packet.replace('damaged DATA','Bad CRC'),p.packet==='damaged DATA'?red:green));
    bar(tx(),2,'Request · 74 B',blue);bar(rx(),3,damaged()==='udp'?'Bad UDP':'Reply · 64 B',damaged()==='udp'?red:blue);
    const cx=x(tick);
    s+=line(cx,15,cx,154,'white',1.2)+'<path d="M'+(cx-4)+' 10h8l-4 6Z" fill="white"/>';
    s+=text(0,171,'Clock','#a4bfbc','start',10);
    svg('turnTrace',w,184,s);
  }
  function move(n){
    tick=clamp(Math.round(n),low,high-1);
    const p=activeUsb(),chip=p?.driver==='chip',both=p&&active(tx());
    const title=both?'Two outputs active':p?(chip?'Chip drives USB':'Peripheral drives USB'):active(tx())?'Network request':active(rx())?'Network reply':
      tick<5?'Ready':tick>=Math.max(usb().at(-1).stop,rx()?.stop??0)?record().completed?'Final ACK received':'Pairs idle':'Between packets';
    const usbText=p?.packet==='damaged DATA'?'DATA0 with a bad CRC16':p?.packet;
    const message=both?'USB ACK overlaps the Ethernet preamble.':p?usbText+' · clocks '+fmt(p.start)+'–'+fmt(p.stop-1):
      active(tx())?'Transmitting 74 bytes including FCS.':active(rx())?(damaged()==='udp'?'Good FCS, damaged UDP checksum.':'Receiving 64 bytes including FCS.'):
      tick<5?'The launch pulse starts the exchange.':tick<usb()[1].start?'Waiting for the USB report.':
      tick<(tx()?.start??0)?'Checking the report before ACK.':tick<(rx()?.start??0)?'Waiting for the remote peer.':
      usb()[3]&&tick<usb()[3].start?'Checking the reply before USB OUT.':
      usb()[4]&&tick<usb()[4].start?'Preparing USB DATA0.':
      usb()[4]&&tick<(usb()[5]?.start??duration())?'Waiting for a USB ACK.':'Neither output pair is driven.';
    set('turnMoment',title);set('turnReadingDetail',message);
    set('turnStamp','CLK '+fmt(tick)+' · '+(tick/48).toFixed(3)+' µs');
    el('turnClock').value=tick;
    const ms=markers();
    el('turnPrev').disabled=!ms.some(m=>m<tick);
    el('turnNext').disabled=!ms.some(m=>m>tick);
    map();plot();
  }
  function stop(){
    if(clock!==null)cancelAnimationFrame(clock);
    clock=null;set('turnPlay','▶︎ Play');el('turnPlay').setAttribute('aria-label','Play recorded exchange');
  }
  function windowAt(i,focus){
    stop();zoom=i;select('turnZoom',zoom);
    const ranges=[[0,duration()],[480,752],[0,7600],[7850,8920]];
    [low,high]=ranges[i];
    el('turnClock').min=low;el('turnClock').max=high-1;
    move(focus??[damaged()==='usb_crc'?412:612,612,5810,8410][i]);
  }
  function choose(i){
    trial=i;select('turnCases',order.indexOf(i));card();
    Array.from(el('turnZoom').children).forEach((b,j)=>b.disabled=(j===3&&!usb()[3])||((j===1||j===2)&&!tx()));
    let focus=[612,612,8400,446,5810,8630,612][i];
    if(i<0){
      const [a,b]=record().overlap[0]||[usb()[1].k,usb()[1].stop];
      focus=damaged()==='udp'?rx().start+1900:damaged()==='no_ack'?usb()[4].stop+24:Math.floor((a+b)/2);
    }
    windowAt(0,focus);
  }
  group('turnZoom',windowAt);group('turnCases',i=>choose(order[i]));
  el('turnClock').oninput=e=>{stop();move(Number(e.target.value))};
  on('turnPlay',()=>{
    if(clock!==null){stop();return}
    if(tick>=high-1||tick===612)move(low);
    const begin=performance.now(),first=tick,rate=scale()/10000;
    set('turnPlay','Ⅱ Pause');el('turnPlay').setAttribute('aria-label','Pause recorded exchange');
    const animate=now=>{
      move(first+(now-begin)*rate);
      if(tick>=high-1)stop();else clock=requestAnimationFrame(animate);
    };
    clock=requestAnimationFrame(animate);
  });
  for(const [id,step] of [['turnPrev',-1],['turnNext',1]]){
    on(id,()=>{
      const next=(step>0?markers():markers().reverse()).find(m=>(m-tick)*step>0);
      if(next!==undefined)windowAt(next<low||next>=high?0:zoom,next);
    });
  }
  function point(e){
    const box=el('turnTrace').getBoundingClientRect(),start=box.width<475?59:86;
    stop();move(low+scale()*(e.clientX-box.left-start)/(box.width-start-10));
  }
  el('turnTrace').onpointerdown=point;
  el('turnTrace').onpointermove=e=>{if(e.buttons===1)point(e)};
  choose(6);
  return {stop,refresh:()=>move(tick),show:result=>{live=result;choose(-1)}};
})();
