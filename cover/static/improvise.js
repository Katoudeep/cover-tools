// The Improvise page: playback, controls, and what the instrument shows.
// Uses drawInstrument, tuningOptions, noteIndex, and IMPROV_* from the main page script.
const Improvise=(()=>{
const T=ImproviseTheory,STORE='coverImprovise',PARTS=[['drums','Drums','#d77e28'],['bass','Bass','#5b9bd5'],['chords','Chords','#6fb08a'],['click','Click','#a3a3a3']];
const DEFAULTS={tonic:9,mode:'minor',progression:'Minor pop',custom:'',song:{project:'',part:'',from:1,to:8,text:''},keyChange:'off',keyEvery:2,style:'rock',tempo:112,sevenths:false,sound:'auto',instrument:'guitar',tuning:'standard',customTuning:'',area:'0,12',show:'scale',scale:'follow',intervals:false,countIn:1,volume:{drums:.8,bass:.85,chords:.7,click:.6},muted:{click:true},master:.8};
let state=load(),bars=[],segments=[],shown=0,songParts=[],songToken=0,built=false,run=null,context=null,nodes=null,sounds=null,soundsLoading=null,timer=null,frame=null,taps=[],starting=0;
const el=id=>document.getElementById('jam-'+id);

function load(){
  let saved={};try{saved=JSON.parse(localStorage.getItem(STORE))||{}}catch{}
  const next={...DEFAULTS,...saved,song:{...DEFAULTS.song,...saved.song},volume:{...DEFAULTS.volume,...saved.volume},muted:{...DEFAULTS.muted,...saved.muted}};
  if(!T.KEYS[next.mode])next.mode='minor';if(!T.STYLES[next.style])next.style='rock';
  next.tempo=clampTempo(next.tempo);
  return next;
}
// While the key is changing by itself, remember the key you chose, not the one passing by.
function save(){try{localStorage.setItem(STORE,JSON.stringify({...state,tonic:run?run.home:state.tonic}))}catch{}}
function clampTempo(value){return Math.min(240,Math.max(40,Math.round(Number(value))||112))}
const key=()=>T.keyOf(state.tonic,state.mode);

/* Music */
function progressionSource(){
  if(state.progression==='custom')return state.custom;
  if(state.progression==='song')return state.song.text;
  const list=T.PROGRESSIONS[state.mode];
  return(list.find(([name])=>name===state.progression)||list[0])[1];
}
const formFor=tonic=>T.timeline(bars,T.keyOf(tonic,state.mode),{sevenths:state.sevenths});
// Returns the problem when a progression cannot be read; the last good one stays.
function compose(){
  const parsed=T.parseProgression(progressionSource(),key());
  if(parsed.error)return parsed.error;
  bars=parsed.bars;segments=formFor(state.tonic);
  if(shown>=segments.length)shown=0;
  return null;
}

/* Sound */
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
function ensureContext(){
  if(context)return;
  context=new AudioContext();
  const master=context.createGain(),limiter=context.createDynamicsCompressor(),output=context.createGain();
  limiter.threshold.value=-10;limiter.ratio.value=6;limiter.release.value=.12;
  // The limiter adds make-up gain of its own; take it back so peaks stay below full scale.
  output.gain.value=.56;master.connect(limiter).connect(output).connect(context.destination);
  const room=context.createConvolver();room.buffer=roomBuffer(context);room.connect(master);
  nodes={master};PARTS.forEach(([part])=>{nodes[part]=context.createGain();nodes[part].connect(master)});
  Object.entries({drums:.16,chords:.22}).forEach(([part,amount])=>{const send=context.createGain();send.gain.value=amount;nodes[part].connect(send).connect(room)});
  applyMixer();
}
function applyMixer(){
  if(!nodes)return;
  const at=context.currentTime;
  nodes.master.gain.setTargetAtTime(state.master,at,.015);
  PARTS.forEach(([part])=>nodes[part].gain.setTargetAtTime(state.muted[part]?0:state.volume[part],at,.015));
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
function loadSounds(){
  ensureContext();
  if(!soundsLoading)soundsLoading=Promise.all(['bass','guitar','piano','drums'].map(loadInstrument)).then(([bass,guitar,piano,kit])=>{
    const drums=Object.fromEntries(Object.entries(drumBuffers(context)).map(([note,buffer])=>[note,{buffer,offset:0,gain:1}]));
    if(kit)kit.forEach(({note,buffer,offset,peak})=>drums[note]={buffer,offset,gain:1.35/peak});
    sounds={bass,guitar,piano,drums};el('install').hidden=Boolean(bass&&guitar&&piano&&kit);
  }).catch(error=>{soundsLoading=null;throw error});
  return soundsLoading;
}
async function installSounds(){
  const button=el('install-button'),text=el('install-text');button.disabled=true;text.textContent='Downloading the instrument sounds…';
  try{
    const started=await fetch('/api/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:'sounds',params:{}})}),job=await started.json();
    if(!started.ok)throw new Error(job.error);
    let current=job;while(['queued','running'].includes(current.status)){await new Promise(done=>setTimeout(done,900));current=(await(await fetch('/api/jobs')).json()).find(item=>item.id===job.id)||{status:'failed'}}
    if(current.status!=='succeeded')throw new Error('Open Activity for details.');
    soundsLoading=null;await loadSounds();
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
function chordSound(){return state.sound==='auto'?T.STYLES[state.style].sound:state.sound}
function playEvent(event,at,strum){
  const bus=run.bus,loose=(Math.random()-.5)*.007;
  if(event.part==='drums'){
    const drum=sounds.drums[event.note],source=context.createBufferSource(),gain=context.createGain(),pan=context.createStereoPanner();
    source.buffer=drum.buffer;source.playbackRate.value=1+(Math.random()-.5)*.02;pan.pan.value=PAN[event.note]||0;
    gain.gain.value=DRUM_GAIN[event.note]*drum.gain*event.velocity*(.9+Math.random()*.2);
    // The kick and snare hold the beat; the lighter hits may lean slightly.
    source.connect(gain).connect(pan).connect(bus.drums);source.start(Math.max(context.currentTime,at+([36,38].includes(event.note)&&event.velocity>.5?0:loose)),drum.offset);return;
  }
  const seconds=event.beats*run.spb,level=event.velocity*(.93+Math.random()*.14);
  if(event.part==='bass')voiceNote(sounds.bass,event.note,at,seconds,level*.95,bus.bass,'bass');
  else{const sound=chordSound();voiceNote(sounds[sound],event.note,Math.max(context.currentTime,at+strum+loose),seconds,level*(sound==='piano'?1.1:.62),bus.chords,'chords')}
}

/* Playback. Notes are queued slightly ahead on the audio clock, so the page cannot disturb the beat. */
const timeOf=beat=>run.anchorTime+(beat-run.anchorBeat)*run.spb;
function beatAt(time){return time<run.anchorTime?run.anchorBeat:run.anchorBeat+(time-run.anchorTime)/run.spb}
// Each round of the progression is a block with its own key. The next one is always ready,
// so the bass can lead into it and the page can show what is coming.
function makeBlock(start,round,tonic){
  const change=(round+1)%Number(state.keyEvery)===0?state.keyChange:'off',next=T.nextKey(tonic,change),form=formFor(tonic),after=next===tonic?form[0]:formFor(next)[0];
  return{start,round,tonic,next,segments:form,...T.arrange(form,state.style,{round,after})};
}
function extend(limit){
  while(run.blocks.at(-1).start<=limit){const last=run.blocks.at(-1);run.blocks.push(makeBlock(last.start+last.beats,last.round+1,last.next))}
  while(run.blocks.length>3&&run.blocks[1].start<limit-16)run.blocks.shift();
}
const blockAt=beat=>run.blocks.findLast(block=>block.start<=beat+1e-6)||run.blocks[0];
function queue(){
  if(!run)return;
  const ahead=document.hidden?2.6:.18,from=run.queued,limit=run.anchorBeat+(context.currentTime+ahead-run.anchorTime)/run.spb;
  if(limit<=from)return;
  extend(limit);
  const guitar=chordSound()==='guitar';
  for(const block of run.blocks){
    if(block.start>=limit||block.start+block.beats<=from)continue;
    let lastBeat=-1,order=0;
    for(const event of block.events){
      const beat=block.start+event.beat;if(beat<from-1e-6||beat>=limit-1e-6)continue;
      if(event.part==='chords'){order=event.beat===lastBeat?order+1:0;lastBeat=event.beat}
      playEvent(event,Math.max(context.currentTime,timeOf(beat)),event.part==='chords'&&guitar?order*.011:0);
    }
  }
  for(let beat=Math.ceil(from-1e-6);beat<limit-1e-6;beat++)clickAt(Math.max(context.currentTime,timeOf(beat)),beat%4===0,run.bus.click);
  run.queued=limit;
}
async function play(fromBeat=segments[shown]?.beat||0,countIn=Number(state.countIn)){
  const token=++starting,button=el('play'),home=run?run.home:state.tonic;message('');
  if(!sounds)button.textContent='Loading…';
  try{ensureContext();await Promise.all([context.resume(),loadSounds()])}
  catch(error){if(token===starting){button.textContent='Play';message('The instrument sounds could not be loaded. '+(error.message||''))}return}
  if(token!==starting)return;
  halt();
  // Count-in clicks go straight to the main output, so they are heard with the click muted.
  const bus={};PARTS.forEach(([part])=>{bus[part]=context.createGain();bus[part].connect(nodes[part])});
  bus.count=context.createGain();bus.count.connect(nodes.master);
  const spb=60/state.tempo,first=context.currentTime+.08,lead=countIn*4;
  run={bus,spb,home,anchorBeat:fromBeat,anchorTime:first+lead*spb,queued:fromBeat,lead,blocks:[makeBlock(0,0,state.tonic)]};run.current=run.blocks[0];
  for(let i=0;i<lead;i++)clickAt(first+i*spb,i%4===0,bus.count);
  queue();timer=setInterval(queue,45);frame=requestAnimationFrame(draw);
  button.textContent='Stop';button.setAttribute('aria-pressed','true');
}
function halt(){
  clearInterval(timer);cancelAnimationFrame(frame);
  if(!run)return;
  const bus=run.bus,now=context.currentTime;run=null;
  Object.values(bus).forEach(gain=>gain.gain.setTargetAtTime(0,now,.012));
  setTimeout(()=>Object.values(bus).forEach(gain=>gain.disconnect()),200);
}
function stop(){
  const home=run?.home;starting++;halt();
  if(!built)return;
  if(home!==undefined&&home!==state.tonic){state.tonic=home;el('tonic').value=String(home);segments=formFor(home);drawChart()}
  shown=0;el('play').textContent='Play';el('play').setAttribute('aria-pressed','false');drawIdle();drawChord();
}
function drawIdle(){const count=bars.length;el('position').textContent=count===1?'1 bar':`${count} bars`;el('next-label').textContent=upcoming().label;setBeat(-1)}
function retime(){if(!run)return;const time=timeOf(run.queued);run.anchorTime=time;run.anchorBeat=run.queued;run.spb=60/state.tempo}
// A new key, style, or progression takes over at the next queued note and keeps its place in the form.
function swapForm(tonic){
  if(!run)return;
  const old=blockAt(run.queued),fresh=makeBlock(0,old.round,tonic??old.tonic);
  fresh.start=run.queued-(run.queued-old.start)%fresh.beats;run.blocks=[fresh];show(fresh);
}
function show(block){
  run.current=block;segments=block.segments;shown=-1;
  if(block.tonic!==state.tonic){state.tonic=block.tonic;el('tonic').value=String(block.tonic)}
  drawChart();
}
function setBeat(beat){if(setBeat.last===beat)return;setBeat.last=beat;[...el('beats').children].forEach((dot,i)=>dot.classList.toggle('on',i===beat))}
function draw(){
  if(!run)return;
  frame=requestAnimationFrame(draw);
  const time=context.currentTime-(context.outputLatency||0),write=(id,text)=>{if(el(id).textContent!==text)el(id).textContent=text};
  if(time<run.anchorTime&&run.lead){const left=Math.ceil((run.anchorTime-time)/run.spb-1e-6);if(left<=run.lead){const count=run.lead-left;write('position',`Count-in ${Math.max(0,count)%4+1}`);setBeat(Math.max(0,count)%4)}return}
  run.lead=0;
  const beat=beatAt(time),block=blockAt(beat);if(block!==run.current)show(block);
  const inForm=Math.max(0,beat-block.start),index=Math.max(0,segments.findLastIndex(segment=>segment.beat<=inForm+1e-6)),segment=segments[index];
  write('position',`Bar ${segment.bar+1} of ${block.beats/4} · Round ${block.round+1}`);setBeat(Math.floor(inForm+1e-6)%4);
  if(index!==shown){shown=index;drawChord()}
  const coming=upcoming(),left=Math.ceil(coming.beats-(inForm-segment.beat)-1e-6);
  write('next-label',left<=4&&coming.next!==segment?`Next in ${left}`:coming.label);
}

/* Display */
function drawChart(){
  const rows=[];segments.forEach((segment,i)=>(rows[segment.bar]??=[]).push([segment,i]));
  const chart=el('chart');chart.classList.toggle('long',rows.length>12);chart.classList.toggle('short',rows.length<5&&rows.every(bar=>bar.length===1));
  chart.innerHTML=rows.map((bar,i)=>`<button type="button" class="jam-bar" data-index="${bar[0][1]}" aria-label="Bar ${i+1}: ${bar.map(([s])=>esc(s.name)).join(', ')}">${bar.map(([s,index])=>`<span data-segment="${index}">${esc(s.name)}<i>${esc(s.numeral)}</i></span>`).join('')}</button>`).join('');
}
const legend=(kind,text)=>`<span><i class="legend-dot ${kind}"></i>${text}</span>`;
// The next chord that differs from this one, and how many beats after this one starts it arrives.
function upcoming(){
  const now=segments[Math.max(0,shown)],following=run?run.blocks[run.blocks.indexOf(run.current)+1]:null,ahead=[...segments.slice(Math.max(0,shown)+1),...(following?following.segments:segments)];
  let beats=now.beats,next=ahead.find(chord=>{if(chord.name!==now.name)return true;beats+=chord.beats;return false});
  const turn=following&&following.tonic!==run.current.tonic&&next&&following.segments.includes(next)?`${T.KEYS[state.mode][following.tonic]} ${state.mode}`:'';
  return{next:next||now,beats,turn,label:beats>4&&next?`Next, in ${beats/4} bars`:'Next'};
}
function drawChord(){
  const now=segments[shown],{next,label,turn}=upcoming();
  el('next-label').textContent=label;
  el('now').textContent=now.name;el('now-numeral').textContent=now.numeral;el('next').textContent=next.name;el('next-numeral').textContent=turn?`${next.numeral} in ${turn}`:next.numeral;el('next-numeral').classList.toggle('turn',Boolean(turn));
  for(const id of['now','next'])el(id).classList.toggle('wide',el(id).textContent.length>4);
  el('chart').querySelectorAll('.jam-bar').forEach((bar,i)=>{const on=i===now.bar;bar.classList.toggle('now',on);if(on)bar.setAttribute('aria-current','true');else bar.removeAttribute('aria-current')});
  el('chart').querySelectorAll('[data-segment]').forEach(span=>span.classList.toggle('now',Number(span.dataset.segment)===shown));
  if(run&&el('chart').scrollHeight>el('chart').clientHeight){const bar=el('chart').children[now.bar];el('chart').scrollTop=bar.offsetTop-el('chart').offsetTop-40}
  drawMap(now,next);
}
function drawMap(now,next){
  const tones=new Set(now.tones),guides=new Set(now.guides),targets=new Set(T.guideMoves(now,next).map(([,to])=>to));
  const scale=new Set(state.scale==='follow'?now.scale:IMPROV_SCALES[state.scale].map(step=>(state.tonic+step)%12));
  const keyNote=T.spell(key().letter,state.tonic),name=(pc,chord)=>chord.names[pc]||now.names[pc]||next.names[pc]||T.spell(T.mod(key().letter+[0,1,1,2,2,3,4,4,5,5,6,6][T.mod(pc-state.tonic,12)],7),pc);
  const kinds={
    scale:pc=>pc===now.root?'chord-root':tones.has(pc)?'chord':pc===state.tonic&&scale.has(pc)?'root':scale.has(pc)?'scale':'',
    chord:pc=>pc===now.root?'chord-root':tones.has(pc)?'chord':'',
    guide:pc=>guides.has(pc)?(targets.has(pc)?'chord stays':'chord'):targets.has(pc)?'goal':''
  },kindOf=kinds[state.show]||kinds.scale;
  const selected=neckTuning(),[start,end]=state.area.split(',').map(Number);
  drawInstrument(el('map'),{instrument:state.instrument,tuning:selected.indexes,labels:selected.notes,start,end},pc=>{const kind=kindOf(pc);const chord=kind==='goal'?next:now;return kind?`<span class="tone ${kind}">${state.intervals?T.interval(pc,chord.root):name(pc,chord)}</span>`:''});
  el('legend').innerHTML=state.show==='guide'?legend('chord',`Guide tones of ${esc(now.name)}`)+legend('goal',`Where they go in ${esc(next.name)}`)+legend('stays','Stays the same')
    :state.show==='chord'?legend('chord',`Notes of ${esc(now.name)}, ringed at its root`)
    :legend('root',`Key note, ${keyNote}`)+legend('','Scale')+legend('chord',`Notes of ${esc(now.name)}, ringed at its root`);
}
function neckTuning(){
  const presets=IMPROV_TUNINGS[state.instrument]||IMPROV_TUNINGS.guitar;
  if(state.tuning==='custom'){const notes=state.customTuning.split(/[\s,;/]+/).filter(Boolean),indexes=notes.map(noteIndex);if(indexes.length&&indexes.every(i=>i>=0))return{notes,indexes}}
  const notes=presets[state.tuning]||presets.standard;return{notes,indexes:notes.map(noteIndex)};
}
function message(text){el('message').textContent=text}
function refresh(tonic){
  const error=compose();
  drawSong();
  if(state.progression==='custom'){
    const hint=el('custom-hint');hint.classList.toggle('bad',Boolean(error&&state.custom.trim()));
    hint.textContent=error?(state.custom.trim()?error:'Type chord numbers or names. Each one lasts a bar; use | to put several chords in one bar.'):segments.map(s=>s.name).join(' – ');
  }
  // Nothing readable yet, for example before a song is chosen: keep something to play.
  if(!segments.length||(error&&segments[0]&&state.progression==='song')){bars=T.parseProgression(T.PROGRESSIONS[state.mode][0][1],key()).bars;segments=formFor(state.tonic);shown=0}
  if(run)swapForm(tonic);else{shown=Math.max(0,Math.min(shown,segments.length-1));drawChart();drawIdle();drawChord()}
  save();
}
function fillKeys(){el('tonic').innerHTML=T.KEYS[state.mode].map((name,i)=>`<option value="${i}">${name}</option>`).join('');el('tonic').value=String(state.tonic)}
function fillProgressions(){
  const list=T.PROGRESSIONS[state.mode];if(!['custom','song'].includes(state.progression)&&!list.some(([name])=>name===state.progression))state.progression=list[0][0];
  el('progression').innerHTML=list.map(([name])=>`<option>${esc(name)}</option>`).join('')+'<option value="custom">Your own…</option><option value="song">From my songs…</option>';
  el('progression').value=state.progression;el('custom-row').hidden=state.progression!=='custom';el('song-row').hidden=state.progression!=='song';
}
/* Chords from my songs */
function fillSongs(){el('song').innerHTML='<option value="">Choose a song</option>'+projects.map(name=>`<option value="${esc(name)}">${esc(name)}</option>`).join('');el('song').value=projects.includes(state.song.project)?state.song.project:''}
let songBars=[],songNote='';
async function loadSong(project,keepPart=false){
  const token=++songToken;songBars=[];songParts=[];songNote=project?'Reading the chords…':'Choose a song you have analyzed.';
  if(!keepPart)state.song={...DEFAULTS.song,project};drawSong();
  if(!project){refresh();return}
  try{
    const response=await fetch('/api/media-list?project='+encodeURIComponent(project)),found=await response.json();if(token!==songToken)return;
    if(!response.ok)throw new Error(found.error);
    songBars=T.songBars(found.analysis);
    if(!songBars.length){songNote='This song has no chords yet. Choose it at the top, open Overview, and analyze it.';drawSong();return}
    songParts=T.songLoops(songBars);songNote=found.analysis.meter&&found.analysis.meter!=='4/4'?`This song is in ${found.analysis.meter}; the band plays it in 4/4.`:found.analysis.detected_chords?'Includes your chord corrections.':'Estimated chords. Correct them for the whole song with “Fix chords” in Review.';
    if(keepPart){drawSong();return}
    const songKey=T.songKey(found.analysis.key);state.mode=songKey.mode;state.tonic=songKey.tonic;if(run)run.home=state.tonic;
    el('mode').value=state.mode;fillKeys();if(found.analysis.bpm)setTempo(found.analysis.bpm);
    pickPart(songParts.length?'0':'range');
  }catch(error){if(token===songToken){songNote='The song could not be read. '+(error.message||'');drawSong()}}
}
function pickPart(part){
  state.song.part=part;const loop=songParts[Number(part)];
  if(part!=='range'&&loop){state.song.from=loop.from+1;state.song.to=loop.from+loop.bars}
  const last=songBars.length;state.song.from=Math.min(last,Math.max(1,Math.round(state.song.from)||1));state.song.to=Math.min(last,state.song.from+31,Math.max(state.song.from,Math.round(state.song.to)||1));
  // Read the names in the song's own key; from then on they are numbers and can move.
  const parsed=T.parseProgression(T.barsText(songBars.slice(state.song.from-1,state.song.to)),key());
  state.song.text=parsed.error?'':T.progressionText(parsed.bars);shown=0;refresh(state.tonic);
}
function drawSong(){
  const ready=songBars.length>0,part=el('song-part');
  part.innerHTML=songParts.map((loop,i)=>`<option value="${i}">${esc(songBars.slice(loop.from,loop.from+loop.bars).map(bar=>bar.chords.join(' ')).join(' – '))} · ${loop.count} times</option>`).join('')+'<option value="range">Choose bars…</option>';
  part.value=state.song.part||'range';part.disabled=!ready;
  el('song-range').hidden=!ready||state.song.part!=='range';el('song-from').value=state.song.from;el('song-to').value=state.song.to;el('song-from').max=el('song-to').max=songBars.length;
  el('song-edit').disabled=!state.song.text;el('song-hint').textContent=songNote;
}
function fillTunings(){
  const piano=state.instrument==='piano';el('tuning-wrap').hidden=piano;el('area-wrap').hidden=piano;if(piano)return;
  const options=tuningOptions(state.instrument);if(!options.some(([value])=>value===state.tuning))state.tuning='standard';
  el('tuning').innerHTML=options.map(([value,label])=>`<option value="${value}">${label}</option>`).join('');el('tuning').value=state.tuning;
  el('custom-tuning').hidden=state.tuning!=='custom';el('custom-tuning').value=state.customTuning;
}
const field=(id,label,control,wrap='')=>`<div class="study-field"${wrap?` id="jam-${wrap}"`:''}><label for="jam-${id}">${label}</label>${control}</div>`;
const select=(id,options)=>`<select id="jam-${id}">${options.map(([value,label])=>`<option value="${value}">${label}</option>`).join('')}</select>`;
function build(){
  document.getElementById('improvise-content').innerHTML=`
<div class="jam-controls">${field('tonic','Key',select('tonic',[]))}${field('mode','Mode',select('mode',[['major','Major'],['minor','Minor']]))}${field('progression','Progression',select('progression',[]))}${field('style','Style',select('style',Object.entries(T.STYLES).map(([id,s])=>[id,s.name])))}${field('key-change','Change key',`<span class="jam-pair">${select('key-change',[['off','Never'],['fourths','Up a fourth'],['half','Up a half step'],['random','Any key']])}${select('key-every',[[1,'every round'],[2,'every 2 rounds'],[4,'every 4 rounds']])}</span>`)}<label class="check"><input id="jam-sevenths" type="checkbox"> Add 7ths</label></div>
<div class="jam-custom" id="jam-custom-row"><input id="jam-custom" aria-label="Your progression" aria-describedby="jam-custom-hint" placeholder="I vi ii7 V7   or   Am F C G" maxlength="300" spellcheck="false" autocomplete="off"><p class="hint" id="jam-custom-hint"></p></div>
<div class="jam-custom jam-song" id="jam-song-row"><select id="jam-song" aria-label="Song"></select><select id="jam-song-part" aria-label="Part of the song"></select><span class="jam-range" id="jam-song-range"><label for="jam-song-from">Bars</label><input id="jam-song-from" type="number" min="1"><label for="jam-song-to">to</label><input id="jam-song-to" type="number" min="1"></span><button class="btn ghost small" id="jam-song-edit" type="button">Edit chords</button><p class="hint" id="jam-song-hint"></p></div>
<section class="stage jam-stage" aria-label="Backing track chords"><div class="stage-chord now"><span class="improv-pulse"><small>Now</small><span class="beats" id="jam-beats" aria-hidden="true"><i></i><i></i><i></i><i></i></span></span><strong id="jam-now"></strong><small id="jam-now-numeral"></small></div><div class="jam-chart" id="jam-chart"></div><div class="stage-chord then"><small id="jam-next-label">Next</small><strong id="jam-next"></strong><small id="jam-next-numeral"></small></div></section>
<section class="improv jam-neck" aria-label="Notes to play"><div class="improv-controls">${field('instrument','Instrument',select('instrument',[['guitar','Guitar'],['bass','Bass'],['piano','Piano']]))}${field('show','Show',select('show',[['scale','Scale and chord'],['chord','Chord tones'],['guide','Guide tones']]))}${field('scale','Scale',select('scale',[['follow','Follow the chords'],['major_pentatonic','Major pentatonic'],['minor_pentatonic','Minor pentatonic'],['blues','Minor blues'],['major','Major'],['minor','Natural minor'],['dorian','Dorian'],['mixolydian','Mixolydian']]))}${field('tuning','Tuning',select('tuning',[])+'<input class="tuning-custom" id="jam-custom-tuning" aria-label="Custom tuning, low to high" placeholder="Low → high: D A D G A D">','tuning-wrap')}${field('area','Neck area',select('area',[['0,12','Full neck 0–12'],['0,5','Open 0–5'],['3,7','Frets 3–7'],['5,9','Frets 5–9'],['7,11','Frets 7–11'],['9,13','Frets 9–13']]),'area-wrap')}</div><div class="improv-map" id="jam-map"></div><div class="jam-legend-row"><div class="improv-legend" id="jam-legend"></div><label class="improv-highlight-toggle"><input id="jam-intervals" type="checkbox"> Show intervals (R, 3, 5, ♭7)</label></div></section>
<p class="jam-message" id="jam-message" role="alert"></p>
<div class="jam-install" id="jam-install" hidden><p id="jam-install-text">You are hearing simple generated sounds. Download the recorded instruments once (about 8 MB) for a better band.</p><button class="btn secondary small" id="jam-install-button" type="button">Download sounds</button></div>
<div class="desk"></div>
<section class="mixer jam-mixer" aria-label="Band mixer">${PARTS.map(([part,label,accent])=>`<div class="channel" style="--accent:${accent}"><span class="channel-name">${label}</span>${part==='chords'?`<select id="jam-sound" aria-label="Chords played on"><option value="auto">Match style</option><option value="piano">Piano</option><option value="guitar">Guitar</option></select>`:''}<button class="btn ghost toggle mute" type="button" data-jam-mute="${part}" aria-label="Mute ${label}">M</button><input type="range" min="0" max="1" step=".01" data-jam-volume="${part}" aria-label="${label} volume"></div>`).join('')}</section>
<div class="deck"><div class="transport jam-transport"><button class="btn" id="jam-play" type="button" aria-pressed="false">Play</button><span class="time" id="jam-position" role="status" aria-live="off"></span><div class="jam-tempo"><label for="jam-tempo">Tempo</label><input id="jam-tempo" type="number" min="40" max="240"><input id="jam-tempo-range" type="range" min="40" max="240" aria-label="Tempo slider"></div><button class="btn ghost small" id="jam-tap" type="button">Tap tempo</button><div class="jam-count"><label for="jam-count">Count-in</label>${select('count',[[0,'Off'],[1,'1 bar'],[2,'2 bars']])}</div><div class="master"><label for="jam-master">Master</label><input id="jam-master" type="range" min="0" max="1" step=".01"></div></div></div>`;
  el('tonic').onchange=e=>{state.tonic=Number(e.target.value);if(run)run.home=state.tonic;refresh(state.tonic)};
  el('mode').onchange=e=>{state.mode=e.target.value;fillKeys();fillProgressions();refresh()};
  el('progression').onchange=e=>{
    // Start your own progression from the one on screen.
    if(e.target.value==='custom'&&!state.custom.trim())state.custom=progressionSource();
    state.progression=e.target.value;el('custom').value=state.custom;fillProgressions();shown=0;
    if(state.progression==='song'){fillSongs();const project=state.song.project||currentProject;el('song').value=project;loadSong(el('song').value,Boolean(state.song.text))}
    refresh();
  };
  el('song').onchange=e=>loadSong(e.target.value);el('song-part').onchange=e=>pickPart(e.target.value);
  ['from','to'].forEach(end=>el('song-'+end).onchange=e=>{state.song[end]=Number(e.target.value);pickPart('range')});
  el('song-edit').onclick=()=>{state.custom=state.song.text;state.progression='custom';el('custom').value=state.custom;fillProgressions();refresh();el('custom').focus()};
  el('key-change').onchange=e=>{state.keyChange=e.target.value;el('key-every').hidden=state.keyChange==='off';refresh()};
  el('key-every').onchange=e=>{state.keyEvery=Number(e.target.value);refresh()};
  el('intervals').onchange=e=>{state.intervals=e.target.checked;drawChord();save()};
  el('install-button').onclick=installSounds;
  el('custom').oninput=e=>{state.custom=e.target.value;refresh()};
  // Store chord names as numbers, so the progression moves with the key.
  el('custom').onchange=e=>{const parsed=T.parseProgression(state.custom,key());if(!parsed.error){state.custom=e.target.value=T.progressionText(parsed.bars);save()}};
  el('style').onchange=e=>{state.style=e.target.value;setTempo(T.STYLES[state.style].tempo);refresh()};
  el('sound').onchange=e=>{state.sound=e.target.value;save()};
  el('sevenths').onchange=e=>{state.sevenths=e.target.checked;refresh()};
  const map=(id,name)=>{el(id).onchange=e=>{state[name]=e.target.value;fillTunings();drawChord();save()}};
  map('instrument','instrument');map('show','show');map('scale','scale');map('tuning','tuning');map('area','area');
  el('custom-tuning').oninput=e=>{state.customTuning=e.target.value;drawChord();save()};
  el('chart').onclick=e=>{const bar=e.target.closest('.jam-bar');if(!bar)return;const index=Number(bar.dataset.index);if(run){const beat=segments[index].beat;play(beat,0);return}shown=index;drawIdle();drawChord()};
  el('play').onclick=()=>{run||el('play').textContent!=='Play'?stop():play()};
  el('tempo').onchange=e=>setTempo(e.target.value);el('tempo-range').oninput=e=>setTempo(e.target.value);
  el('tap').onclick=()=>{const now=performance.now();taps=taps.filter(t=>now-t<2500);taps.push(now);if(taps.length>2)setTempo(60000*(taps.length-1)/(now-taps[0]))};
  el('count').onchange=e=>{state.countIn=Number(e.target.value);save()};
  el('master').oninput=e=>{state.master=Number(e.target.value);applyMixer();save()};
  document.querySelectorAll('[data-jam-volume]').forEach(input=>{input.value=state.volume[input.dataset.jamVolume];input.oninput=()=>{state.volume[input.dataset.jamVolume]=Number(input.value);applyMixer();save()}});
  document.querySelectorAll('[data-jam-mute]').forEach(button=>{const part=button.dataset.jamMute,show=()=>{button.classList.toggle('on',Boolean(state.muted[part]));button.setAttribute('aria-pressed',String(Boolean(state.muted[part])))};show();button.onclick=()=>{state.muted[part]=!state.muted[part];show();applyMixer();save()}});
  built=true;
  fillKeys();fillProgressions();fillTunings();
  Object.entries({mode:state.mode,style:state.style,sound:state.sound,instrument:state.instrument,show:state.show,scale:state.scale,area:state.area,custom:state.custom,'key-change':state.keyChange,'key-every':state.keyEvery,count:state.countIn,master:state.master}).forEach(([id,value])=>el(id).value=String(value));
  el('sevenths').checked=state.sevenths;el('intervals').checked=state.intervals;el('key-every').hidden=state.keyChange==='off';fillSongs();setTempo(state.tempo);refresh();
  if(state.progression==='song')loadSong(state.song.project,Boolean(state.song.text));
}
function setTempo(value){state.tempo=clampTempo(value);el('tempo').value=state.tempo;el('tempo-range').value=state.tempo;retime();save()}
function open(){if(!built)build();else fillSongs();loadSounds().catch(()=>{})}
function close(){if(run||(built&&el('play').textContent!=='Play'))stop()}
document.addEventListener('visibilitychange',queue);
// The space bar starts and stops the band, so you need not put the instrument down to find the button.
document.addEventListener('keydown',event=>{
  if(event.code!=='Space'||event.repeat||!built||!document.getElementById('improvise').classList.contains('active')||event.target.closest('input:not([type=range]),select,textarea,button,summary,a'))return;
  event.preventDefault();el('play').click();
});
return{open,close};
})();
