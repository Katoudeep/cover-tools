// The chord editor. Chords are kept per beat here and saved as times, so a new analysis keeps them.
// Turns what a person types into the spelling used everywhere: "bbmin7" becomes "B♭m7".
function chordName(text){
  const match=/^\s*([A-Ga-g])([#♯b♭]?)\s*(.*?)\s*$/.exec(text||'');if(!match)return null;
  const same={min:'m','-':'m',maj:'',M:'','5':'5',M7:'maj7','Δ':'maj7','Δ7':'maj7',min7:'m7','-7':'m7',sus:'sus4',min6:'m6',dim:'°',o:'°',aug:'+'};
  const suffix=match[3] in same?same[match[3]]:match[3];
  if(!['','m','5','7','maj7','m7','sus2','sus4','6','m6','°','+'].includes(suffix))return null;
  return match[1].toUpperCase()+({'#':'♯',b:'♭'}[match[2]]??match[2])+suffix;
}
// Bars as lists of beat numbers. A song may start inside a bar.
function chordBars(positions){
  const bars=[];positions.forEach((position,i)=>{if(!bars.length||position===1)bars.push([]);bars.at(-1).push(i)});return bars;
}
// One chord per beat: the one sounding in the middle of it.
function chordsPerBeat(chords,beats,end){
  let at=0;return beats.map((beat,i)=>{const middle=(beat+(beats[i+1]??Math.max(end,beat+.1)))/2;while(at<chords.length-1&&chords[at].end<=middle)at++;const chord=chords[at];return chord&&chord.start<=middle&&chord.end>middle?chord:null});
}
// Neighboring beats with the same chord become one edit.
function chordEdits(edited,beats,end){
  const edits=[];edited.forEach((chord,i)=>{if(!chord)return;const stop=beats[i+1]??Math.max(end,beats[i]+.1),last=edits.at(-1);if(last&&edited[i-1]===chord)last.end=stop;else edits.push({start:beats[i],end:stop,chord})});return edits;
}

const ChordEditor=(()=>{
const el=id=>document.getElementById('chord-'+id),NAMES=['C','C♯','D','E♭','E','F','F♯','G','A♭','A','B♭','B'];
let dialog=null,project='',beats=[],bars=[],barOf=[],detected=[],edited=[],key=null,autoKey='',unsureBelow=0,audio=null,frame=0,from=0,to=0,anchor=[0,0],now=-1,copied=null,past=[],saved='',voices=[];
const say=(text,bad=false)=>{el('message').textContent=text;el('message').classList.toggle('bad',bad)};
const end=()=>audio.duration||detected.findLast(Boolean)?.end||0,stopOf=i=>beats[i+1]??end();
const chordAt=i=>edited[i]||detected[i]?.chord||'—';
const state=()=>JSON.stringify([key,edited]);
function change(text,work){
  past.push(state());if(past.length>100)past.shift();work();
  if(past.at(-1)===state()){past.pop();return}
  say(text);drawBars();
}
function put(name){
  const chord=chordName(name);if(!chord){say('Write a chord such as Em, F♯m7, B♭ or Dsus4. Use the main chord for slash chords.',true);return}
  const old=chordAt(from),everywhere=el('all').checked&&old!==chord;let count=0;
  change('',()=>{for(let i=0;i<beats.length;i++)if((i>=from&&i<=to)||(everywhere&&chordAt(i)===old)){edited[i]=chord===detected[i]?.chord?null:chord;count++}});
  say(everywhere?`Every ${old} is now ${chord}: ${count} beats.`:`${chord} set.`);sound(chord);el('name').value='';
}
function select(i,extend=false){
  const unit=el('unit').value,bar=bars[barOf[i]];let a=i,b=i;
  if(unit==='bar'){a=bar[0];b=bar.at(-1)}
  else if(unit==='half'){const half=Math.ceil(bar.length/2),later=bar.indexOf(i)>=half;a=bar[later?half:0];b=later?bar.at(-1):bar[half-1]}
  if(!extend)anchor=[a,b];
  from=Math.min(anchor[0],a);to=Math.max(anchor[1],b);
  if(!extend||audio.currentTime<beats[from]||audio.currentTime>stopOf(to))audio.currentTime=beats[from]+.01;
  drawSelection();
}
function drawSelection(){
  el('bars').querySelectorAll('.chord-beat').forEach((cell,i)=>{const on=i>=from&&i<=to;cell.classList.toggle('on',on);cell.setAttribute('aria-pressed',on);cell.tabIndex=i===from?0:-1});
  const first=barOf[from]+1,last=barOf[to]+1;el('selected').textContent=(first===last?'Bar '+first:`Bars ${first}–${last}`)+': '+[...new Set(Array.from({length:to-from+1},(_,i)=>chordAt(from+i)))].slice(0,6).join(' ');
  el('all-name').textContent=chordAt(from);
}
function drawBars(){
  // Changing the cells in place keeps the keyboard focus and the scroll position.
  if(el('bars').dataset.count!==String(beats.length)+project){
    el('bars').dataset.count=String(beats.length)+project;
    el('bars').innerHTML=bars.map((bar,n)=>`<div class="chord-bar"><small>${n+1}</small>${bar.map(i=>`<button class="chord-beat" type="button" data-beat="${i}"></button>`).join('')}</div>`).join('');
  }
  el('bars').querySelectorAll('.chord-beat').forEach((cell,i)=>{
    const name=chordAt(i),first=i===0||barOf[i]!==barOf[i-1]||chordAt(i-1)!==name;
    cell.textContent=first?name:'';cell.setAttribute('aria-label',`Bar ${barOf[i]+1}, beat ${bars[barOf[i]].indexOf(i)+1}: ${name}`);
    cell.classList.toggle('edited',Boolean(edited[i]));cell.classList.toggle('unsure',!edited[i]&&(detected[i]?.confidence??1)<unsureBelow);
  });
  el('undo').disabled=!past.length;el('paste').disabled=!copied;el('detected').disabled=!key&&!edited.some(Boolean);
  el('key').value=key||'';drawPalette();drawSelection();
}
function drawPalette(){
  const [tonic,mode]=(key||autoKey||'C major').split(' '),root=Math.max(0,NAMES.indexOf(tonic)),minor=mode==='minor';
  const steps=minor?[[0,'m'],[3,''],[5,'m'],[7,'m'],[7,''],[8,''],[10,'']]:[[0,''],[2,'m'],[4,'m'],[5,''],[7,''],[9,'m'],[10,'']];
  el('palette').innerHTML=steps.map(([step,suffix])=>{const name=NAMES[(root+step)%12]+suffix;return`<button class="btn ghost small" type="button" data-chord="${name}">${name}</button>`}).join('');
}
function sound(chord){
  ensureMetronomeAudio();metronomeContext.resume();hush();const {root,notes}=chordPitchClasses(chord);if(root===null)return;
  const start=metronomeContext.currentTime+.02,pitches=[36+root,...[...notes].map(note=>48+(note-root+12)%12+root)];
  pitches.forEach((pitch,i)=>{const tone=metronomeContext.createOscillator(),gain=metronomeContext.createGain();tone.type='triangle';tone.frequency.value=440*2**((pitch-69+tuning()/100)/12);gain.gain.setValueAtTime(0,start);gain.gain.linearRampToValueAtTime(i?.09:.16,start+.02);gain.gain.exponentialRampToValueAtTime(.001,start+1.3);tone.connect(gain).connect(metronomeContext.destination);tone.start(start);tone.stop(start+1.35);voices.push(tone)});
}
const tuning=()=>Number(media?.analysis?.tuning_cents)||0;
function hush(){voices.forEach(tone=>{try{tone.stop()}catch{}});voices=[]}
function toggle(){if(!audio.paused){audio.pause();return}if(el('loop').checked&&(audio.currentTime<beats[from]||audio.currentTime>=stopOf(to)))audio.currentTime=beats[from]+.01;audio.play()}
function draw(){
  frame=requestAnimationFrame(draw);const time=audio.currentTime;
  if(el('loop').checked&&!audio.paused&&(time>=stopOf(to)||time<beats[from]-.1)){audio.currentTime=beats[from]+.01;return}
  let i=now>=0&&beats[now]<=time?now:0;while(i+1<beats.length&&beats[i+1]<=time)i++;
  if(i!==now){const cells=el('bars').querySelectorAll('.chord-beat');cells[now]?.classList.remove('now');cells[i]?.classList.add('now');if(!audio.paused&&barOf[i]!==barOf[now])cells[i]?.parentNode.scrollIntoView({block:'nearest'});now=i}
  const label=`${fmt(time)} / ${fmt(end())}`;if(el('time').textContent!==label)el('time').textContent=label;
}
const actions={
  play:toggle,hear(){sound(chordAt(from))},
  undo(){if(!past.length)return;[key,edited]=JSON.parse(past.pop());say('Undone.');drawBars()},
  copy(){copied=Array.from({length:to-from+1},(_,i)=>chordAt(from+i));say(`Copied ${el('selected').textContent}. Select where the part comes back, then paste.`);drawBars()},
  paste(){const start=from,count=Math.min(copied.length,beats.length-start);change('Pasted.',()=>{for(let i=0;i<count;i++)if(copied[i]!=='—')edited[start+i]=copied[i]===detected[start+i]?.chord?null:copied[i]});from=start;to=start+count-1;anchor=[from,to];drawSelection()},
  restore(){change('Back to the detected chords here.',()=>{for(let i=from;i<=to;i++)edited[i]=null})},
  detected(){change('Back to all detected chords and the detected key.',()=>{key=null;edited=edited.map(()=>null)})},
  cancel(){if(state()===saved||confirm('Close without saving the chords?'))dialog.close()},
  async save(){
    el('save').disabled=true;const wanted=project,edits=chordEdits(edited,beats,end());
    try{const response=await fetch('/api/chords',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({project,correction:key||edits.length?{key,edits}:null})}),body=await response.json();if(!response.ok)throw new Error(body.error);dialog.close();if(wanted===currentProject)await loadProjectMedia(true)}
    catch(error){say('The chords were not saved. '+error.message,true)}
    el('save').disabled=false;
  }
};
function build(){
  dialog=document.createElement('dialog');dialog.id='chord-editor';dialog.setAttribute('aria-labelledby','chord-title');
  const button=(id,text,title='',kind='ghost')=>`<button class="btn ${kind} small" type="button" id="chord-${id}" title="${title}">${text}</button>`;
  dialog.innerHTML=`<header><h2 id="chord-title">Chord editor</h2><p class="chord-key">Select bars, then choose or type the right chord. <i class="unsure">Amber</i>: the detection was unsure. <i class="edited">Green</i>: set by you.</p></header>
<div class="chord-row"><button class="btn" type="button" id="chord-play">Play</button><span class="time" id="chord-time"></span><label class="check"><input id="chord-loop" type="checkbox"> Loop selection</label><span class="push"></span><label for="chord-key">Key</label><select id="chord-key"></select><label for="chord-unit">Select by</label><select id="chord-unit"><option value="bar">Bar</option><option value="half">Half bar</option><option value="beat">Beat</option></select></div>
<div id="chord-bars" role="group" aria-label="Chords by bar"></div>
<div class="chord-row"><strong id="chord-selected"></strong><label class="check"><input id="chord-all" type="checkbox"> Change every <span id="chord-all-name"></span> in the song</label><span class="push"></span>${button('hear','Hear chord','Plays the written chord, to compare with the song. Key: H')}${button('copy','Copy')}${button('paste','Paste')}${button('restore','Use detected here')}${button('undo','Undo')}</div>
<div class="chord-row"><div id="chord-palette" role="group" aria-label="Chords of the key"></div><form id="chord-form" class="chord-row" style="margin:0"><label for="chord-name">Other chord</label><input id="chord-name" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="F♯m7"><button class="btn ghost small">Set</button></form></div>
<p id="chord-message" role="status"></p>
<footer>${button('detected','Use all detected')}<span></span>${button('cancel','Cancel')}${button('save','Save chords','','')}</footer>`;
  document.body.append(dialog);audio=new Audio();audio.preload='auto';
  Object.entries(actions).forEach(([name,run])=>el(name).onclick=run);
  audio.onplay=()=>el('play').textContent='Pause';audio.onpause=()=>el('play').textContent='Play';
  el('bars').onclick=event=>{const cell=event.target.closest('.chord-beat');if(cell)select(Number(cell.dataset.beat),event.shiftKey)};
  el('palette').onclick=event=>{const name=event.target.dataset.chord;if(name)put(name)};
  el('form').onsubmit=event=>{event.preventDefault();put(el('name').value)};
  el('key').onchange=event=>{const next=event.target.value||null;change(next?`Key set to ${next}.`:'Using the detected key.',()=>{key=next})};
  dialog.onclose=()=>{audio.pause();audio.removeAttribute('src');audio.load();cancelAnimationFrame(frame);hush();project=''};
  dialog.oncancel=event=>{if(state()!==saved&&!confirm('Close without saving the chords?'))event.preventDefault()};
  dialog.onkeydown=event=>{
    const typing=event.target===el('name')||event.target.tagName==='SELECT';
    if((event.metaKey||event.ctrlKey)&&!typing){const run={z:'undo',c:'copy',v:'paste'}[event.key.toLowerCase()];if(run&&!el(run).disabled){event.preventDefault();actions[run]()}return}
    if(event.metaKey||event.ctrlKey||event.altKey||typing)return;
    const step={ArrowLeft:-1,ArrowRight:1,ArrowUp:-4,ArrowDown:4}[event.key];
    if(event.code==='Space'){const other=event.target.closest('button,[type=checkbox]');if(other&&other!==el('play')&&!other.classList.contains('chord-beat'))return;event.preventDefault();if(!event.repeat)toggle()}
    else if(event.key.toLowerCase()==='h'&&!event.repeat)actions.hear();
    else if(step){
      event.preventDefault();const byBar=el('unit').value==='bar'||Math.abs(step)>1,edge=event.shiftKey&&step>0?to:from;let next;
      if(byBar){const bar=bars[barOf[edge]+step];if(!bar)return;next=bar[0]}else next=step>0?to+1:from-1;
      if(next<0||next>=beats.length)return;select(next,event.shiftKey);el('bars').querySelectorAll('.chord-beat')[next].scrollIntoView({block:'nearest'});el('bars').querySelector('[tabindex="0"]')?.focus({preventScroll:true});
    }
    else if(/^[a-g]$/i.test(event.key)&&!event.shiftKey){el('name').value='';el('name').focus()}
  };
}
function open(){
  const analysis=media?.analysis;if(!analysis?.beat_times?.length||!analysis.chords?.length||!media.mix)return;
  if(!dialog)build();
  if(stemAudios.length)pauseAll();
  project=currentProject;beats=analysis.beat_times;const positions=analysis.beat_positions||beats.map((_,i)=>i%4+1);
  bars=chordBars(positions);barOf=[];bars.forEach((bar,n)=>bar.forEach(i=>barOf[i]=n));
  const last=Math.max(analysis.chords.at(-1).end,beats.at(-1)+.1);
  detected=chordsPerBeat(analysis.detected_chords||analysis.chords,beats,last);
  edited=chordsPerBeat(analysis.chords,beats,last).map(chord=>chord?.edited?chord.chord:null);
  key=media.chord_correction?.key||null;autoKey=analysis.detected_key||analysis.key||'';unsureBelow=analysis.chord_model==='key-and-bass-triads-v2'?.6:0;
  past=[];copied=null;saved=state();now=-1;from=0;to=bars[0].at(-1);anchor=[from,to];
  el('key').innerHTML=`<option value="">${esc(autoKey)} (detected)</option>`+['major','minor'].flatMap(mode=>NAMES.map(name=>`<option value="${name} ${mode}">${name} ${mode}</option>`)).join('');
  el('bars').dataset.count='';el('all').checked=el('loop').checked=false;el('unit').value='bar';
  audio.src=media.mix.url;audio.volume=matchLevel();say('');drawBars();dialog.showModal();el('bars').scrollTop=0;el('play').focus();draw();
}
return{open};
})();
