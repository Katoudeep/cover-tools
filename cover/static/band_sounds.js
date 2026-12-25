// The recorded and generated instruments shared by Improvise and Write. One audio context serves both pages.
const BandSounds=(()=>{
let context=null,output=null,room=null,sounds=null,loading=null;
function noiseHigh(length,smooth){let last=0,out=new Float32Array(length);for(let i=0;i<length;i++){const n=Math.random()*2-1;last+=(n-last)*smooth;out[i]=n-last}return out}
function drumBuffers(ctx){
  const rate=ctx.sampleRate,make=(seconds,fill)=>{const length=Math.ceil(rate*seconds),buffer=ctx.createBuffer(1,length,rate),data=buffer.getChannelData(0);fill(data,length);
    let peak=0;for(const v of data)peak=Math.max(peak,Math.abs(v));for(let i=0;i<length;i++)data[i]*=Math.min(1,(length-i)/(rate*.004))/peak;return buffer};
  const sweep=(from,to,speed,decay)=>{let phase=0;return i=>{const t=i/rate;phase+=2*Math.PI*(to+(from-to)*Math.exp(-t*speed))/rate;return Math.sin(phase)*Math.exp(-t*decay)}};
  const metal=(seconds,decay,ping)=>make(seconds,(d,n)=>{const noise=noiseHigh(n,.55),partials=[3140,4210,5430,6790,8210,9530];for(let i=0;i<n;i++){const t=i/rate;let ring=0;for(const f of partials)ring+=Math.sign(Math.sin(2*Math.PI*f*t));const env=Math.exp(-t*decay);d[i]=noise[i]*.75*env+(ring/6)*.3*env+ping*Math.sin(2*Math.PI*3480*t)*Math.exp(-t*9)}
    let last=0;for(let i=0;i<n;i++){const x=d[i];last+=(x-last)*.5;d[i]=x-last}});
  const tom=low=>make(.45,(d,n)=>{const body=sweep(low*1.6,low,18,8),noise=noiseHigh(n,.2);for(let i=0;i<n;i++)d[i]=body(i)+noise[i]*.12*Math.exp(-i/rate*60)});
  return{
    36:make(.42,(d,n)=>{const body=sweep(165,47,32,8.5),noise=noiseHigh(n,.3);for(let i=0;i<n;i++)d[i]=body(i)+noise[i]*.25*Math.exp(-i/rate*260)}),
    38:make(.3,(d,n)=>{const low=sweep(230,182,40,20),high=sweep(390,325,40,28),noise=noiseHigh(n,.16);for(let i=0;i<n;i++)d[i]=low(i)*.55+high(i)*.3+noise[i]*.75*Math.exp(-i/rate*19)}),
    37:make(.09,(d,n)=>{const a=sweep(1750,1650,10,70),b=sweep(840,800,10,60),noise=noiseHigh(n,.4);for(let i=0;i<n;i++)d[i]=a(i)*.6+b(i)*.5+noise[i]*.3*Math.exp(-i/rate*200)}),
    42:metal(.08,75,0),44:metal(.06,95,0),46:metal(.42,9,0),51:metal(.9,5.5,.55),49:metal(1.8,2.6,0),45:tom(98),48:tom(140),53:metal(.7,6,.8)
  };
}
const DRUM_GAIN={36:.95,38:.66,37:.5,42:.3,44:.24,46:.3,51:.3,53:.26,49:.42,45:.7,48:.66};
const PAN={42:.22,44:.22,46:.22,51:-.28,53:-.28,49:-.35,45:-.2,48:.15};
// A short, bright decay that puts the band in one room.
function roomBuffer(ctx){
  const length=Math.round(ctx.sampleRate*.9),buffer=ctx.createBuffer(2,length,ctx.sampleRate);
  for(let side=0;side<2;side++){const data=buffer.getChannelData(side);let low=0;for(let i=0;i<length;i++){const t=i/ctx.sampleRate;low+=((Math.random()*2-1)-low)*Math.max(.12,.6-t);data[i]=t<.008?0:low*Math.exp(-t*7.5)}}
  return buffer;
}
function ensure(){
  if(context)return context;
  context=new AudioContext();
  output=context.createDynamicsCompressor();const level=context.createGain();
  output.threshold.value=-10;output.ratio.value=6;output.release.value=.12;
  // The limiter adds make-up gain of its own; take it back so peaks stay below full scale.
  level.gain.value=.56;output.connect(level).connect(context.destination);
  room=roomBuffer(context);
  return context;
}
// A master and one volume per part. Each page has its own.
function desk(parts){
  ensure();
  const nodes={master:context.createGain()},echo=context.createConvolver();
  echo.buffer=room;echo.connect(nodes.master);nodes.master.connect(output);
  parts.forEach(part=>{nodes[part]=context.createGain();nodes[part].connect(nodes.master)});
  Object.entries({drums:.16,chords:.22}).forEach(([part,amount])=>{if(!nodes[part])return;const send=context.createGain();send.gain.value=amount;nodes[part].connect(send).connect(echo)});
  return nodes;
}
async function loadInstrument(name){
  const response=await fetch(`/static/sounds/${name}.json`);if(!response.ok)return null;
  const pack=await response.json();
  const entries=await Promise.all(Object.entries(pack.notes).map(async([note,text])=>{
    const bytes=Uint8Array.from(atob(text),c=>c.charCodeAt(0)),buffer=await context.decodeAudioData(bytes.buffer),data=buffer.getChannelData(0);
    // MP3 adds silence before the note; skip it so the band is tight. Then even out the note levels.
    let peak=0;for(const v of data)peak=Math.max(peak,Math.abs(v));
    let start=0;while(start<data.length&&Math.abs(data[start])<peak*.03)start++;
    const window=data.subarray(start,start+Math.round(buffer.sampleRate*.35));let sum=0;for(const v of window)sum+=v*v;
    return{note:Number(note),buffer,peak,offset:Math.max(0,start/buffer.sampleRate-.002),gain:.2/Math.max(.001,Math.sqrt(sum/window.length))};
  }));
  return entries;
}
// Without the downloaded sounds the page still plays, on simple generated ones.
function load(){
  ensure();
  if(!loading)loading=Promise.all(['bass','guitar','piano','drums'].map(loadInstrument)).then(([bass,guitar,piano,kit])=>{
    const drums=Object.fromEntries(Object.entries(drumBuffers(context)).map(([note,buffer])=>[note,{buffer,offset:0,gain:1}]));
    if(kit)kit.forEach(({note,buffer,offset,peak})=>drums[note]={buffer,offset,gain:1.35/peak});
    return sounds={bass,guitar,piano,drums,recorded:Boolean(bass&&guitar&&piano&&kit)};
  }).catch(error=>{loading=null;throw error});
  return loading;
}
async function install(button,text){
  button.disabled=true;text.textContent='Downloading the instrument sounds…';
  try{
    const started=await fetch('/api/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:'sounds',params:{}})}),job=await started.json();
    if(!started.ok)throw new Error(job.error);
    let current=job;while(['queued','running'].includes(current.status)){await new Promise(done=>setTimeout(done,900));current=(await(await fetch('/api/jobs')).json()).find(item=>item.id===job.id)||{status:'failed'}}
    if(current.status!=='succeeded')throw new Error('Open Activity for details.');
    loading=null;await load();
  }catch(error){text.textContent='The download did not finish. '+(error.message||'')}
  button.disabled=false;
}
function voiceNote(set,note,at,seconds,level,destination,part){
  const gain=context.createGain();
  if(!set){
    const osc=context.createOscillator(),filter=context.createBiquadFilter();osc.type=part==='bass'?'triangle':'sawtooth';osc.frequency.value=440*2**((note-69)/12);
    filter.type='lowpass';filter.frequency.setValueAtTime(part==='bass'?700:1800,at);filter.frequency.setTargetAtTime(part==='bass'?300:700,at,.15);
    const loud=level*(part==='bass'?.5:.13);gain.gain.setValueAtTime(0,at);gain.gain.linearRampToValueAtTime(loud,at+.006);gain.gain.setTargetAtTime(loud*.5,at+.01,.3);gain.gain.setTargetAtTime(0,at+Math.max(.02,seconds),.045);
    osc.connect(filter).connect(gain).connect(destination);osc.start(at);osc.stop(at+seconds+.35);return;
  }
  const sample=set.reduce((best,item)=>Math.abs(item.note-note)<Math.abs(best.note-note)?item:best),source=context.createBufferSource(),tone=context.createBiquadFilter();
  source.buffer=sample.buffer;source.playbackRate.value=2**((note-sample.note)/12);
  // Softer notes are darker, as on a real instrument.
  tone.type='lowpass';tone.frequency.value=part==='bass'?900+2200*level:1800+7000*level;
  gain.gain.setValueAtTime(level*sample.gain,at);gain.gain.setTargetAtTime(0,at+seconds,.045);
  source.connect(tone).connect(gain).connect(destination);source.start(at,sample.offset);source.stop(at+seconds+.35);
}
function clickAt(at,accent,destination){
  const osc=context.createOscillator(),gain=context.createGain();osc.type='triangle';osc.frequency.value=accent?1760:1180;
  gain.gain.setValueAtTime(accent?.6:.4,at);gain.gain.exponentialRampToValueAtTime(.001,at+.06);osc.connect(gain).connect(destination);osc.start(at);osc.stop(at+.07);
}
function drumHit(event,at,loose,destination){
  const drum=sounds.drums[event.note],source=context.createBufferSource(),gain=context.createGain(),pan=context.createStereoPanner();
  source.buffer=drum.buffer;source.playbackRate.value=1+(Math.random()-.5)*.02;pan.pan.value=PAN[event.note]||0;
  gain.gain.value=DRUM_GAIN[event.note]*drum.gain*event.velocity*(.9+Math.random()*.2);
  // The kick and snare hold the beat; the lighter hits may lean slightly.
  source.connect(gain).connect(pan).connect(destination);source.start(Math.max(context.currentTime,at+([36,38].includes(event.note)&&event.velocity>.5?0:loose)),drum.offset);
}
// Plays one event of ImproviseTheory.arrange. `sound` is piano or guitar.
function playEvent(event,at,strum,spb,sound,bus){
  const loose=(Math.random()-.5)*.007;
  if(event.part==='drums'){drumHit(event,at,loose,bus.drums);return}
  const seconds=event.beats*spb,level=event.velocity*(.93+Math.random()*.14);
  if(event.part==='bass')voiceNote(sounds.bass,event.note,at,seconds,level*.95,bus.bass,'bass');
  else voiceNote(sounds[sound],event.note,Math.max(context.currentTime,at+strum+loose),seconds,level*(sound==='piano'?1.1:.62),bus.chords,'chords');
}
return{ensure,desk,load,install,voiceNote,clickAt,playEvent,get context(){return context},get sounds(){return sounds}};
})();
