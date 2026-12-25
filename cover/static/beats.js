/* The beat: the click that plays along with a recording, the hi-hat count-ins, and the editor for both.
   Beats are either {times, positions, count} or an even grid {bpm, first, count}. */

// Beats from `from` up to `to` in seconds of the song.
function beatsBetween(beats,from,to){
  const found=[];
  if(beats.times){
    let low=0,high=beats.times.length;while(low<high){const middle=(low+high)>>1;beats.times[middle]<from?low=middle+1:high=middle}
    for(let i=low;i<beats.times.length&&beats.times[i]<to;i++)found.push({time:beats.times[i],accent:(beats.positions[i]||i%beats.count+1)===1});
    return found;
  }
  const step=60/beats.bpm;
  for(let i=Math.ceil((from-beats.first)/step-1e-6);beats.first+i*step<to;i++)if(beats.first+i*step>=0)found.push({time:beats.first+i*step,accent:((i%beats.count)+beats.count)%beats.count===0});
  return found;
}
// Where the click stays out of the way of a count-in. `silent_ranges` in count_in.py does the same for the Live click.
function clickSilent(countIns,time){return(countIns?.items||[]).some((item,i)=>time<item.time-.06&&(i===0&&countIns.quiet_intro||time>=item.start-.06))}
// The number to show during a count-in: how many beats are left, or 0.
function countInLeft(countIns,time){return(countIns?.items||[]).reduce((left,item)=>time>=item.time?left:item.hits.findLast(hit=>hit.time<=time+.02)?.left||left,0)}
function showCountIn(countIns,time){const left=countInLeft(countIns,time);document.querySelectorAll('.count-in-number').forEach(box=>{const text=left?String(left):'';if(box.textContent!==text)box.textContent=text})}
// How many beats of the current bar have passed at a time, and how long one beat is there.
function beatPhase(beats,time){
  const wrap=value=>{const phase=((value%beats.count)+beats.count)%beats.count;return phase<.04||beats.count-phase<.04?0:phase};
  if(!beats.times)return{phase:wrap((time-beats.first)*beats.bpm/60),period:60/beats.bpm};
  const {times,positions}=beats;let i=times.findLastIndex(beat=>beat<=time);
  const near=Math.min(times.length-2,Math.max(0,i)),period=times[near+1]-times[near],anchor=Math.max(0,i);
  return{phase:wrap((positions[anchor]||1)-1+(time-times[anchor])/period),period};
}
// Queues clicks on the audio clock a little ahead, so they do not depend on timers being punctual.
function BeatClick({audio,context,rate,beats,hit,silent=()=>false}){
  let timer=null,offset=null,until=0,queued=[],began=null;
  // Takes back clicks that have not sounded yet and returns the earliest of them.
  const clear=()=>{const waiting=queued.filter(({at})=>at>context.currentTime+.005);waiting.forEach(({click})=>{try{click.stop()}catch{}});queued=[];return waiting.length?waiting[0].time:null};
  function tick(){
    if(audio.paused||audio.seeking||audio.readyState<3){began=null;return}
    const speed=rate(),time=audio.currentTime,measured=context.currentTime-time/speed;
    if(offset===null){
      // The reported position is unreliable until playback is really moving.
      began??=time;if(time>=began&&time-began<.06)return;
      if(time<began){began=time;return}
      offset=measured;
    }else if(Math.abs(measured-offset)>.3){clear();until=time-.01;offset=measured}
    else if(Math.abs(measured-offset)>.04){const first=clear();if(first!==null)until=first-.001;offset=measured}
    // Averaging removes the jitter of the reported position from the click.
    else offset+=(measured-offset)*.08;
    const to=time+(document.hidden?1.6:.2)*speed;if(to<=until)return;
    for(const beat of beatsBetween(beats(),until,to)){if(silent(beat.time))continue;const at=offset+beat.time/speed;if(at>context.currentTime-.08)queued.push({at,time:beat.time,click:hit(beat.accent,at)})}
    until=to;queued=queued.filter(({at})=>at>context.currentTime);
  }
  return{start(from){until=from===undefined?audio.currentTime-.01:from-.01;tick();timer=setInterval(tick,20)},stop(){clearInterval(timer);clear()},reset(){const first=clear();until=first!==null&&Math.abs(first-audio.currentTime)<.4?first-.001:audio.currentTime+(queued.length?0:.02);offset=began=null}};
}

// Hi-hat hits of the count-ins, on the same clock as the click.
function CountInClick({countIns,...options}){return BeatClick({...options,beats:()=>({times:(countIns()?.items||[]).flatMap(item=>item.hits.map(hit=>hit.time)).sort((a,b)=>a-b),positions:[],count:1}),hit:(_,at)=>hiHat(at)})}
let hatNoise=null;
function hiHat(when=0){
  ensureMetronomeAudio();const context=metronomeContext,at=Math.max(when,context.currentTime);
  if(!hatNoise){hatNoise=context.createBuffer(1,Math.ceil(context.sampleRate*.09),context.sampleRate);const data=hatNoise.getChannelData(0);for(let i=0;i<data.length;i++)data[i]=Math.random()*2-1}
  const source=context.createBufferSource(),filter=context.createBiquadFilter(),gain=context.createGain();source.buffer=hatNoise;filter.type='highpass';filter.frequency.value=6500;
  gain.gain.setValueAtTime(.75,at);gain.gain.exponentialRampToValueAtTime(.001,at+.085);source.connect(filter).connect(gain).connect(metronomeGain);source.start(at);return source;
}

const BeatEditor=(()=>{
const RATE=200,el=id=>document.getElementById('beat-'+id);
let dialog=null,project='',detected=null,correction=null,grid=null,countIns=null,audio=null,click=null,hats=null,peaks=null,frame=0,token=0,taps=[],tapTimer=0,view=0,dirty=false;
const seconds=()=>Number(el('zoom').value),length=()=>audio.duration||peaks?.length/RATE||0;
const say=(text,bad=false)=>{el('message').textContent=text;el('message').classList.toggle('bad',bad)};
const post=(save=false)=>fetch('/api/beat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({project,correction,count_ins:countIns,save})}).then(async response=>{const body=await response.json();if(!response.ok)throw new Error(body.error);return body});
// Something to change: the correction so far, or the detected beat written as one.
function base(){
  if(correction)return{...correction};
  const shared={meter:grid.meter||'4/4',first_beat:grid.downbeat_offset||0};
  return grid.beat_steady===false&&grid.beat_times.length>1?{mode:'follow',speed:1,shift:0,...shared}:{mode:'steady',bpm:grid.bpm||120,duration:length(),...shared};
}
async function change(next,text=''){
  if(next){
    if(next.mode==='steady'){next.duration=length();const bar=60/next.bpm*parseInt(next.meter);while(next.first_beat<0)next.first_beat+=bar}
    next.first_beat=Math.max(0,next.first_beat);
  }
  const previous=correction;correction=next;await update(()=>{correction=previous},text);
}
async function update(undo,text){
  const request=++token;
  // The times come back moved onto the current beat, so they keep following it.
  try{const result=await post();if(request!==token)return;grid=result;countIns=ownCountIns(grid);dirty=true;say(text)}
  catch(error){if(request!==token)return;undo();say(error.message,true)}
  show();click?.reset();hats?.reset();
}
const ownCountIns=from=>({quiet_intro:from.count_ins?.quiet_intro??true,items:(from.count_ins?.items||[]).map(({time,pattern})=>({time,pattern}))});
function changeCountIns(next,text=''){const previous=countIns;countIns={...countIns,...next};return update(()=>{countIns=previous},text)}
const changeOne=(index,item,text)=>changeCountIns({items:countIns.items.map((old,i)=>i===index?{...old,...item}:old)},text);
const nearest=time=>grid.beat_times.reduce((best,beat)=>Math.abs(beat-time)<Math.abs(best-time)?beat:best,grid.beat_times[0]??0);
const actions={
  one(){const next=base();next.first_beat=nearest(audio.currentTime);change(next,'That beat is now beat 1.')},
  place(){const next=base(),time=audio.currentTime;if(next.mode==='follow')next.shift+=time-nearest(time);next.first_beat=time;change(next,'Beat 1 moved to the playhead.')},
  earlier(){move(-.01)},later(){move(.01)},
  half(){tempo(.5)},double(){tempo(2)},
  match(){
    const next=base(),time=audio.currentTime;if(next.mode!=='steady'){say('Choose “One steady tempo” first.',true);return}
    const beats=Math.round((time-next.first_beat)*next.bpm/60);if(Math.abs(beats)<16){say('Go at least 16 beats away from beat 1, stop exactly on a beat, then press this.',true);return}
    next.bpm=60*beats/(time-next.first_beat);change(next,`Tempo adjusted to ${next.bpm.toFixed(2)} BPM so that a beat falls here.`);
  },
  tap(){
    if(audio.paused){say('Press Play, then tap on every beat. Start on beat 1.',true);return}
    taps.push(audio.currentTime);click?.stop();click=null;clearTimeout(tapTimer);tapTimer=setTimeout(finishTaps,2200);
    el('tap').textContent=`${taps.length} taps`;say(taps.length<8?'Keep tapping. At least 8 taps, starting on beat 1.':'Stop when you are ready. More taps give a better tempo.');
  },
  hats(){
    const time=nearest(audio.currentTime);
    if(!(time>0)){say('Go to the beat where you come in, then press this.',true);return}
    if(countIns.items.some(item=>Math.abs(item.time-time)<.02)){say('This beat already has a count-in.',true);return}
    changeCountIns({items:[...countIns.items,{time,pattern:'1'.repeat(parseInt(grid.meter)||4)}]},`The hi-hat now counts into ${stamp(time)}. Choose its beats below.`);
  },
  detected(){change(null,'Back to the detected beat.')}
};
function move(amount){const next=base();if(next.mode==='follow')next.shift+=amount;next.first_beat+=amount;change(next,`Moved ${Math.abs(amount*1000)} ms ${amount<0?'earlier':'later'}.`)}
function tempo(factor){const next=base();if(next.mode==='follow'){const speed=next.speed*factor;if(speed<.5||speed>2)return;next.speed=speed}else{const bpm=next.bpm*factor;if(bpm<30||bpm>300)return;next.bpm=bpm}change(next)}
function finishTaps(){
  const times=taps;taps=[];el('tap').textContent='Tap along';if(!audio.paused)startClick();
  if(times.length<8){say('That was too short. Tap at least 8 beats, starting on beat 1.',true);return}
  // Straight line through all taps, counting over any that were missed.
  const gaps=times.slice(1).map((time,i)=>time-times[i]).sort((a,b)=>a-b),gap=gaps[gaps.length>>1];let step=0;
  const points=times.map((time,i)=>[i?step+=Math.max(1,Math.round((time-times[i-1])/gap)):0,time]);
  const x=points.reduce((sum,[n])=>sum+n,0)/points.length,y=points.reduce((sum,[,time])=>sum+time,0)/points.length;
  const period=points.reduce((sum,[n,time])=>sum+(n-x)*(time-y),0)/points.reduce((sum,[n])=>sum+(n-x)**2,0);
  let bpm=60/period;if(Math.abs(bpm-Math.round(bpm))<.5)bpm=Math.round(bpm);
  if(bpm<30||bpm>300){say('Those taps were not even enough. Try again.',true);return}
  // Keep the middle of the taps in place, where the measurement is most certain.
  change({mode:'steady',bpm,meter:grid.meter||'4/4',first_beat:y-x*60/bpm,duration:length()},`${times.length} taps: ${bpm} BPM. Listen to the click, then move it earlier or later if needed.`);
}
function hit(accent,at){return metronomeHit(accent,at)}
function startClick(){click?.stop();ensureMetronomeAudio();metronomeContext.resume();click=BeatClick({audio,context:metronomeContext,rate:()=>1,beats:()=>({times:el('click').checked?grid.beat_times:[],positions:grid.beat_positions,count:parseInt(grid.meter)||4}),hit,silent:time=>clickSilent(grid.count_ins,time)});click.start()}
function startHats(){hats?.stop();ensureMetronomeAudio();hats=CountInClick({audio,context:metronomeContext,rate:()=>1,countIns:()=>grid.count_ins});hats.start()}
const stamp=time=>`${fmt(time)}.${String(Math.floor(time%1*100)).padStart(2,'0')}`;
function showCountIns(){
  const items=grid.count_ins?.items||[],list=el('count-ins'),count=parseInt(grid.meter)||4;
  el('quiet-label').hidden=!items.length;el('quiet').checked=countIns.quiet_intro;
  const focused=list.contains(document.activeElement)?document.activeElement.dataset.key:null;
  list.innerHTML=items.map((item,i)=>{
    const beats=item.pattern.length,bars=beats/count,lost=[...item.pattern].filter(mark=>mark==='1').length-item.hits.length;
    return`<li><button class="btn ghost small" type="button" data-go="${i}" data-key="go${i}" title="Play from just before this count-in">${stamp(item.time)}</button><span class="hat-beats" role="group" aria-label="Beats of the count-in to ${stamp(item.time)}">${[...item.pattern].map((mark,n)=>`<button type="button" class="${mark==='1'?'on':''}" data-beat="${i}/${n}" data-key="beat${i}/${n}" aria-pressed="${mark==='1'}" aria-label="${beats-n} before the beat">${n%count+1}</button>`).join('')}</span><select data-bars="${i}" data-key="bars${i}" aria-label="Length">${[1,2].map(value=>`<option value="${value}" ${bars===value?'selected':''}>${value} bar${value>1?'s':''}</option>`).join('')}${bars===1||bars===2?'':`<option selected disabled>${beats} beats</option>`}</select><button class="btn ghost small" type="button" data-remove="${i}" data-key="remove${i}" aria-label="Remove the count-in to ${stamp(item.time)}">Remove</button>${lost?`<small>${lost} hit${lost>1?'s fall':' falls'} before the song starts</small>`:''}</li>`}).join('');
  if(focused)list.querySelector(`[data-key="${focused}"]`)?.focus();
}
function countInPressed(event){
  const {go,beat,remove}=event.target.dataset;
  if(go!==undefined){const item=grid.count_ins.items[go];audio.currentTime=Math.max(0,item.start-2);audio.play()}
  else if(beat!==undefined){
    const [i,n]=beat.split('/').map(Number),marks=[...countIns.items[i].pattern];marks[n]=marks[n]==='1'?'0':'1';
    if(!marks.includes('1')){say('Keep at least one hit, or remove the count-in.',true);return}
    changeOne(i,{pattern:marks.join('')});
  }else if(remove!==undefined)changeCountIns({items:countIns.items.filter((_,i)=>i!==Number(remove))},'Count-in removed.');
}
function togglePlay(){audio.paused?audio.play():audio.pause()}
function show(){
  const steady=correction?correction.mode==='steady':grid.beat_steady!==false;
  el('mode').value=steady?'steady':'follow';el('bpm').value=String(Math.round((correction?.bpm||grid.bpm)*100)/100);el('meter').value=grid.meter||'4/4';
  el('match').disabled=!steady;el('detected').disabled=!correction;
  el('status').textContent=correction?'Your correction':detected.beat_check?detected.beat_check+' Listen and correct it if needed.':'Detected automatically';
  showCountIns();
}
function drawWave(){
  const canvas=el('wave'),ratio=devicePixelRatio||1,width=canvas.clientWidth,height=canvas.clientHeight;
  if(canvas.width!==Math.round(width*ratio)||canvas.height!==Math.round(height*ratio)){canvas.width=Math.round(width*ratio);canvas.height=Math.round(height*ratio)}
  const pen=canvas.getContext('2d'),span=seconds(),scale=width/span,now=audio.currentTime;pen.setTransform(ratio,0,0,ratio,0,0);pen.clearRect(0,0,width,height);
  if(!audio.paused||now<view||now>view+span)view=now-span*.3;view=Math.max(0,Math.min(view,Math.max(0,length()-span)));
  if(peaks){pen.fillStyle='#6f7680';const middle=(height+18)/2,tall=(height-26)/2;for(let x=0;x<width;x++){const a=Math.floor((view+x/scale)*RATE),b=Math.max(a+1,Math.floor((view+(x+1)/scale)*RATE));let top=0;for(let i=a;i<b&&i<peaks.length;i++)top=Math.max(top,peaks[i]);const h=Math.max(.5,top*tall);pen.fillRect(x,middle-h,1,h*2)}}
  pen.font='12px sans-serif';const every=scale*60/(grid.bpm||120);let bar=0;
  for(let i=0;i<grid.beat_times.length;i++){const one=grid.beat_positions[i]===1;if(one)bar++;const x=(grid.beat_times[i]-view)*scale;if(x<-2||x>width+2||(!one&&every<7))continue;pen.fillStyle=one?'#e5b64f':'rgba(255,255,255,.45)';pen.fillRect(x-(one?1:.5),one?0:20,one?2:1,height);if(one&&(every*parseInt(grid.meter)>26||bar%8===1))pen.fillText(String(bar),x+5,12)}
  for(const item of grid.count_ins?.items||[]){
    pen.fillStyle='rgba(111,196,214,.16)';pen.fillRect((item.start-view)*scale,20,(item.time-item.start)*scale,height);
    pen.fillStyle='#6fc4d6';for(const hit of item.hits){const x=(hit.time-view)*scale;pen.beginPath();pen.arc(x,height-12,5,0,7);pen.fill()}
    pen.fillRect((item.time-view)*scale-1,20,3,height);
  }
  pen.fillStyle='#f04a3c';pen.fillRect((now-view)*scale-1,0,2,height);
}
function draw(){
  frame=requestAnimationFrame(draw);if(!grid)return;drawWave();
  const time=audio.currentTime,label=`${fmt(time)}.${String(Math.floor(time%1*100)).padStart(2,'0')} / ${fmt(length())}`;if(el('time').textContent!==label)el('time').textContent=label;
  if(document.activeElement!==el('seek')&&length())el('seek').value=String(time/length()*1000);
  const i=grid.beat_times.findLastIndex(beat=>beat<=time+.01),position=i<0?0:grid.beat_positions[i];
  const count=parseInt(grid.meter)||4,dots=el('dots');if(dots.children.length!==count)dots.innerHTML='<i></i>'.repeat(count);[...dots.children].forEach((dot,n)=>dot.classList.toggle('on',n+1===position));
  showCountIn(grid.count_ins,time);
}
async function loadWave(url,request){
  try{
    ensureMetronomeAudio();const decoded=await metronomeContext.decodeAudioData(await(await fetch(url)).arrayBuffer());if(request!==project||!dialog.open)return;
    const step=decoded.sampleRate/RATE,left=decoded.getChannelData(0),right=decoded.numberOfChannels>1?decoded.getChannelData(1):left,result=new Float32Array(Math.ceil(decoded.length/step));let loudest=.001;
    for(let i=0;i<result.length;i++){let top=0;for(let k=Math.floor(i*step),end=Math.min(decoded.length,Math.floor((i+1)*step));k<end;k++)top=Math.max(top,Math.abs(left[k]),Math.abs(right[k]));result[i]=top;loudest=Math.max(loudest,top)}
    peaks=result.map(value=>value/loudest);
  }catch{say('The waveform could not be drawn. The click still works.',true)}
}
function build(){
  dialog=document.createElement('dialog');dialog.id='beat-editor';dialog.setAttribute('aria-labelledby','beat-title');
  const button=(id,text,title='',kind='ghost')=>`<button class="btn ${kind} small" type="button" id="beat-${id}" title="${title}">${text}</button>`;
  dialog.innerHTML=`<header><div><h2 id="beat-title">Beat editor</h2><p id="beat-status"></p></div><strong class="count-in-number" aria-hidden="true"></strong><span class="beats" id="beat-dots" aria-hidden="true"></span></header>
<canvas id="beat-wave" aria-label="Waveform with beats. Click to move the playhead."></canvas>
<input id="beat-seek" type="range" min="0" max="1000" step="any" value="0" aria-label="Position in the song">
<div class="beat-row"><button class="btn" type="button" id="beat-play">Play</button><span class="time" id="beat-time"></span><label class="check"><input id="beat-click" type="checkbox" checked> Click</label><label class="beat-zoom">Zoom <select id="beat-zoom"><option value="3">3 seconds</option><option value="8" selected>8 seconds</option><option value="20">20 seconds</option><option value="60">1 minute</option></select></label></div>
<div class="beat-tools">
<fieldset><legend>Beat 1</legend>${button('one','This is beat 1','Renumbers the beat nearest to the playhead. Key: 1')}${button('place','Move beat 1 here','Moves the whole grid so that beat 1 is exactly at the playhead')}${button('earlier','− 10 ms','Clicks come earlier')}${button('later','+ 10 ms','Clicks come later')}</fieldset>
<fieldset><legend>Tempo</legend><label for="beat-bpm">BPM</label><input id="beat-bpm" type="number" min="30" max="300" step=".01">${button('half','÷ 2','Half tempo')}${button('double','× 2','Double tempo')}${button('tap','Tap along','Play, then tap every beat starting on beat 1. Key: T')}${button('match','Match a beat here','Later in the song, stop exactly on a beat and press this to remove drift')}</fieldset>
<fieldset><legend>Bars</legend><select id="beat-meter" aria-label="Meter">${['2/4','3/4','4/4','5/4','6/8','7/8'].map(value=>`<option>${value}</option>`).join('')}</select><select id="beat-mode" aria-label="Tempo type"><option value="steady">One steady tempo</option><option value="follow">Follow the recording</option></select></fieldset>
<fieldset><legend>Hi-hat count-in</legend>${button('hats','Count into this beat','Adds hi-hat hits that lead into the beat nearest to the playhead. Key: C')}<label class="check" id="beat-quiet-label" hidden><input id="beat-quiet" type="checkbox"> No click before the first one</label></fieldset></div>
<ul id="beat-count-ins" aria-label="Hi-hat count-ins"></ul>
<p id="beat-message" role="status"></p>
<footer>${button('detected','Use detected beat')}<span></span>${button('cancel','Cancel')}<button class="btn small" type="button" id="beat-save">Save beat</button></footer>`;
  document.body.append(dialog);audio=new Audio();audio.preload='auto';
  Object.entries(actions).forEach(([name,run])=>el(name).onclick=()=>grid&&run());
  el('play').onclick=togglePlay;audio.onplay=()=>{el('play').textContent='Pause';startClick();startHats()};audio.onpause=()=>{el('play').textContent='Play';click?.stop();click=null;hats?.stop();hats=null;if(taps.length){clearTimeout(tapTimer);finishTaps()}};
  el('seek').oninput=event=>{audio.currentTime=Number(event.target.value)/1000*length()};
  el('wave').onclick=event=>{audio.currentTime=Math.max(0,view+event.offsetX/el('wave').clientWidth*seconds())};
  el('bpm').onchange=event=>{const bpm=Number(event.target.value),next=base();if(!(bpm>=30&&bpm<=300)){say('BPM must be between 30 and 300.',true);show();return}change({mode:'steady',bpm,meter:next.meter,first_beat:next.first_beat,duration:length()})};
  el('meter').onchange=event=>change({...base(),meter:event.target.value});
  el('mode').onchange=event=>{const next=base(),shared={meter:next.meter,first_beat:next.first_beat};change(event.target.value==='follow'?{mode:'follow',speed:1,shift:0,...shared}:{mode:'steady',bpm:grid.bpm,duration:length(),...shared})};
  el('count-ins').onclick=event=>grid&&countInPressed(event);
  el('count-ins').onchange=event=>{const i=event.target.dataset.bars;if(i!==undefined)changeOne(Number(i),{pattern:'1'.repeat((parseInt(grid.meter)||4)*Number(event.target.value))})};
  el('quiet').onchange=event=>changeCountIns({quiet_intro:event.target.checked});
  el('cancel').onclick=()=>dialog.close();el('save').onclick=save;
  dialog.onclose=()=>{audio.pause();audio.removeAttribute('src');audio.load();cancelAnimationFrame(frame);peaks=null;taps=[];token++};
  dialog.oncancel=event=>{if(dirty&&!confirm('Close without saving the beat?'))event.preventDefault()};
  dialog.onkeydown=event=>{
    if(event.metaKey||event.ctrlKey||event.altKey||event.target.closest('input:not([type=range],[type=checkbox]),select'))return;
    const step={ArrowLeft:-1,ArrowRight:1}[event.key];
    if(event.code==='Space'){if(event.target.closest('button,[type=checkbox]')&&event.target!==el('play'))return;event.preventDefault();if(!event.repeat)togglePlay()}
    else if(event.code==='KeyT'&&!event.repeat)actions.tap();
    else if(event.key==='1'&&!event.repeat)actions.one();
    else if(event.code==='KeyC'&&!event.repeat)actions.hats();
    else if(step&&grid&&event.target!==el('seek')){event.preventDefault();const time=audio.currentTime,beat=step>0?grid.beat_times.find(value=>value>time+.02):grid.beat_times.findLast(value=>value<time-.02);if(beat!==undefined)audio.currentTime=beat}
  };
}
async function save(){
  el('save').disabled=true;
  try{await post(true);dirty=false;dialog.close();if(project===currentProject)await loadProjectMedia(true)}catch(error){say(error.message,true)}
  el('save').disabled=false;
}
async function open(){
  const button=document.getElementById('beat-open'),state=document.getElementById('beat-state');
  if(!media?.mix){state.textContent='Download the song first.';return}
  const wanted=currentProject;
  if(!media.analysis){
    button.disabled=true;state.className='note';state.textContent='Listening for the beat. This may take a moment.';
    try{const response=await fetch('/api/analyze',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({project:wanted})}),body=await response.json();if(!response.ok)throw new Error(body.error);if(wanted!==currentProject)return;await loadProjectMedia(false)}
    catch(error){if(wanted===currentProject)state.textContent='The beat could not be detected. '+error.message;return}
    finally{button.disabled=!currentProject}
  }
  if(!dialog)build();
  project=wanted;correction=media.beat_correction;grid=detected=media.analysis;countIns=ownCountIns(grid);dirty=false;peaks=null;view=0;
  if(!Array.isArray(grid.beat_positions))grid={...grid,beat_positions:grid.beat_times.map((_,i)=>i%4+1)};
  audio.src=media.mix.url;audio.volume=matchLevel();say('Press Play and listen: the high click should fall on beat 1.');show();dialog.showModal();el('play').focus();draw();loadWave(media.mix.url,project);
}
document.getElementById('beat-open').onclick=open;
return{open};
})();
