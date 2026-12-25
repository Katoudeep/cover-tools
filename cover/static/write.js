// The Write page: build a progression, see it on guitar, bass, and piano, save it, and make a MIDI file for Logic.
// Chord rules are in chord_library.js, the band in improvise_theory.js, and its sound in band_sounds.js.
const Write=(()=>{
const T=ImproviseTheory,L=ChordLibrary,STORE='coverWrite',PARTS=[['drums','Drums'],['bass','Bass'],['chords','Chords'],['click','Click']];
const LENGTHS=[[1,'1 beat'],[2,'2 beats'],[3,'3 beats'],[4,'1 bar'],[8,'2 bars']];
let prefs={last:'',move:true,scope:'section',intervals:false,neck:'shape',muted:{click:true},master:.8};
try{prefs={...prefs,...JSON.parse(localStorage.getItem(STORE))}}catch{}
let idea=null,name='',revision=null,ideas=[],section=0,picked=0,history=[],future=[],built=false;
let saveTimer=null,saving=Promise.resolve(),dirty=false,openToken=0,nodes=null,run=null,timer=null,frame=null,starting=0,heard=null,showing=null,shapeCache=new Map();
const el=id=>document.getElementById('write-'+id),remember=()=>{try{localStorage.setItem(STORE,JSON.stringify(prefs))}catch{}};
const key=()=>T.keyOf(T.KEYS[idea.key.mode].indexOf(idea.key.tonic),idea.key.mode);
const chords=()=>idea.sections[section].chords,current=()=>chords()[picked];

/* The idea in memory and on disk. Chords are read once; on disk they are plain names. */
const fresh=()=>({key:{tonic:'C',mode:'major'},tempo:96,style:'held',sound:'auto',tuning:{guitar:'standard',bass:'standard'},custom_tuning:{guitar:'',bass:''},sections:[{name:'Verse',chords:[]}],notes:''});
const pack=()=>({...idea,sections:idea.sections.map(part=>({name:part.name,chords:part.chords.map(({chord,beats,shape,turn})=>({chord:L.name(chord),beats,...(shape?{shape}:{}),...(turn!=null?{turn}:{})}))}))});
function unpack(data){return{...fresh(),...data,sections:data.sections.map(part=>({name:part.name,chords:part.chords.map(item=>({...item,chord:L.parse(item.chord)})).filter(item=>item.chord)}))}}
async function ask(body){
  const response=await fetch('/api/ideas',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}),answer=await response.json();
  if(!response.ok){const error=new Error(answer.error);error.conflict=response.status===409;throw error}return answer;
}
function status(text,bad=false){const box=el('status');box.textContent=text;box.classList.toggle('bad',bad)}
function saveSoon(){dirty=true;status('Saving…');clearTimeout(saveTimer);saveTimer=setTimeout(saveNow,700)}
// Saves one after another, so an older version never lands on a newer one.
function saveNow(){
  clearTimeout(saveTimer);
  return saving=saving.then(async()=>{
    if(!dirty)return;
    dirty=false;
    try{
      const isNew=revision===null,answer=await ask(isNew?{action:'create',name:name||'New idea',idea:pack()}:{action:'save',name,idea:pack(),revision});
      revision=answer.revision;
      if(isNew){name=answer.name;prefs.last=name;remember();await listIdeas()}
      if(!dirty)status('Saved');
    }catch(error){
      dirty=true;
      // Changed or removed in another window: keep both versions instead of choosing one.
      if(error.conflict&&revision!==null){revision=null;const old=name;saveTimer=setTimeout(()=>saveNow().then(()=>{if(!dirty)message(`“${old}” was changed in another window, so your version was saved as “${name}”.`)}),0)}
      else status('Not saved. '+error.message,true);
    }
  });
}
async function listIdeas(){
  const response=await fetch('/api/ideas'),answer=await response.json();if(!response.ok)throw new Error(answer.error);
  ideas=answer.ideas.map(item=>item.name);drawIdeas();
}
function drawIdeas(){
  el('idea').innerHTML=(revision===null?'<option value="">New idea</option>':'')+ideas.map(item=>`<option value="${esc(item)}">${esc(item)}</option>`).join('');
  el('idea').value=revision===null?'':name;el('name').value=name;
}
function show(data,newName,newRevision){
  stop();idea=unpack(data);name=newName;revision=newRevision;section=0;picked=0;history=[];future=[];dirty=false;openToken++;clearTimeout(saveTimer);
  if(newRevision!==null){prefs.last=name;remember()}
  message('');drawIdeas();drawAll();status(revision===null?'':'Saved');
}
async function openIdea(wanted){
  const token=++openToken;await saveNow();
  // Unsaved work must not disappear because another idea was chosen.
  if(dirty&&!confirm('This idea could not be saved. Leave it and lose the last changes?')){drawIdeas();return}
  try{
    const response=await fetch('/api/idea?name='+encodeURIComponent(wanted)),answer=await response.json();if(token!==openToken)return;
    if(!response.ok)throw new Error(answer.error);show(answer.idea,answer.name,answer.revision);
  }catch(error){if(token===openToken){message('The idea could not be opened. '+error.message);drawIdeas()}}
}
async function manage(action){
  message('');
  if(action==='new'){openToken++;await saveNow();if(dirty&&!confirm('This idea could not be saved. Leave it and lose the last changes?'))return;show(fresh(),'',null);el('name').focus();return}
  if(revision===null){message('Add a chord first. The idea is then saved by itself.');return}
  try{
    await saveNow();
    if(action==='duplicate'){const answer=await ask({action,name});await listIdeas();show(answer.idea,answer.name,answer.revision)}
    if(action==='remove'){if(!confirm(`Move “${name}” to the Trash? This includes any Logic files you saved in its folder.`))return;await ask({action,name});dirty=false;revision=null;name='';await listIdeas();ideas.length?await openIdea(ideas[0]):show(fresh(),'',null)}
  }catch(error){message(error.message)}
}
async function rename(wanted){
  wanted=wanted.trim();if(!wanted||wanted===name){el('name').value=name;return}
  if(revision===null){name=wanted;saveSoon();return}
  try{await saveNow();const answer=await ask({action:'rename',name,new_name:wanted});name=answer.name;revision=answer.revision;prefs.last=name;remember();message('');await listIdeas()}
  catch(error){message(error.message);el('name').value=name}
}

/* Changing it */
const snapshot=()=>JSON.stringify({data:pack(),section,picked});
function change(edit,{keep=true}={}){
  if(keep){history.push(snapshot());if(history.length>100)history.shift();future=[]}
  edit();section=Math.min(section,idea.sections.length-1);picked=Math.max(0,Math.min(picked,chords().length-1));
  drawAll();saveSoon();retake();
}
function step(from,to){if(!from.length)return;to.push(snapshot());const old=JSON.parse(from.pop());idea=unpack(old.data);section=old.section;picked=old.picked;drawAll();saveSoon();retake()}
function setChord(chord,{hear=true}={}){
  change(()=>{const item=current();if(item)Object.assign(item,{chord,shape:undefined,turn:undefined});else{chords().push({chord,beats:4});picked=chords().length-1}});
  if(hear)preview(picked);
}
function addChord(chord){
  const list=chords(),at=list.length?picked+1:0,suggested=chord||list.length&&L.suggest({previous:list[picked].chord,next:list[at]?.chord||null,key:key()})[0]?.items[0]?.chord||L.parse(idea.key.tonic+(idea.key.mode==='minor'?'m':''));
  if(list.length>=64){message('A section holds up to 64 chords. Add another section.');return}
  change(()=>{list.splice(at,0,{chord:suggested,beats:list[picked]?.beats||4});picked=at});preview(picked);
}
function around(index=picked){
  const list=chords(),after=idea.sections[section+1]?.chords[0];
  return{previous:index>0?list[index-1].chord:list.length>1?list.at(-1).chord:null,current:list[index]?.chord||null,next:index+1<list.length?list[index+1].chord:prefs.scope==='all'&&after?after.chord:list.length>1?list[0].chord:null};
}

/* How each chord is played */
function tuning(instrument){
  const kind=idea.tuning[instrument];
  if(kind==='custom'){const labels=idea.custom_tuning[instrument].split(/[\s,;/]+/).filter(Boolean),pcs=labels.map(noteIndex);if(labels.length>=3&&labels.length<=8&&pcs.every(pc=>pc>=0))return{labels,pcs,valid:true}}
  const labels=IMPROV_TUNINGS[instrument][kind]||IMPROV_TUNINGS[instrument].standard;return{labels,pcs:labels.map(noteIndex),valid:kind!=='custom'};
}
function shapesOf(chord){
  const strings=L.pitches(tuning('guitar').pcs),id=L.name(chord)+'|'+strings;
  if(!shapeCache.has(id)){if(shapeCache.size>400)shapeCache.clear();shapeCache.set(id,L.guitarShapes(chord,strings))}
  return shapeCache.get(id);
}
function shapeOf(item){const list=shapesOf(item.chord),index=Math.max(0,list.findIndex(shape=>shape.frets.join(' ').replace(/null/g,'x')===item.shape||shape.frets.map(fret=>fret??'x').join(' ')===item.shape));return{list,index,shape:list[index]||null}}
// Piano hands for a whole section, each one close to the one before.
function handsOf(list){let previous=null;return list.map(item=>{const hands=L.pianoHands(item.chord,item.turn??null,previous);previous=hands.right;return hands})}
const chordSound=()=>idea.sound==='auto'?(T.STYLES[idea.style]||T.STYLES.held).sound:idea.sound;
function notesFor(list){
  const hands=handsOf(list);if(chordSound()!=='guitar')return hands.map(hand=>hand.right);
  const strings=L.pitches(tuning('guitar').pcs);
  return list.map((item,i)=>{const {shape}=shapeOf(item);return shape?shape.frets.map((fret,string)=>fret===null?null:strings[string]+fret).filter(note=>note!==null):hands[i].right});
}

/* The band */
function applyMixer(){if(!nodes)return;const at=nodes.master.context.currentTime;nodes.master.gain.setTargetAtTime(prefs.master,at,.015);PARTS.forEach(([part])=>nodes[part].gain.setTargetAtTime(prefs.muted[part]?0:{drums:.8,bass:.85,chords:.75,click:.6}[part],at,.015))}
async function sound(){BandSounds.ensure();if(!nodes){nodes=BandSounds.desk(PARTS.map(([part])=>part));applyMixer()}await Promise.all([BandSounds.context.resume(),BandSounds.load()]);el('install').hidden=BandSounds.sounds.recorded}
// One round of the section or of the whole idea.
function compose(all,round=0){
  const parts=(all?idea.sections.map((_,i)=>i):[section]).filter(i=>idea.sections[i].chords.length).map(i=>{const list=idea.sections[i].chords,notes=notesFor(list);return{index:i,...L.timeline(list,key(),n=>notes[n])}});
  const segments=[],events=[];let start=0;
  parts.forEach((part,n)=>{
    const after=(parts[n+1]||parts[0]).segments[0],music=T.arrange(part.segments,idea.style,{round:all?round+n:round,after});
    part.segments.forEach(segment=>segments.push({...segment,beat:segment.beat+start,section:part.index,first:segment===part.segments[0]}));
    music.events.forEach(event=>events.push({...event,beat:event.beat+start}));start+=part.beats;
  });
  return{segments,events,beats:start};
}
const timeOf=beat=>run.anchorTime+(beat-run.anchorBeat)*run.spb,all=()=>prefs.scope==='all';
function blockAt(beat){return run.blocks.findLast(block=>block.start<=beat+1e-6)||run.blocks[0]}
function queue(){
  if(!run)return;const ctx=BandSounds.context,ahead=document.hidden?2.6:.18,from=run.queued,limit=run.anchorBeat+(ctx.currentTime+ahead-run.anchorTime)/run.spb;if(limit<=from)return;
  while(run.blocks.at(-1).start+run.blocks.at(-1).beats<=limit){const last=run.blocks.at(-1);run.blocks.push({start:last.start+last.beats,round:last.round+1,...compose(all(),last.round+1)})}
  while(run.blocks.length>2&&run.blocks[1].start<limit-16)run.blocks.shift();
  const guitar=chordSound()==='guitar';
  for(const block of run.blocks){let last=-1,order=0;for(const event of block.events){const beat=block.start+event.beat;if(beat<from-1e-6||beat>=limit-1e-6)continue;if(event.part==='chords'){order=event.beat===last?order+1:0;last=event.beat}BandSounds.playEvent(event,Math.max(ctx.currentTime,timeOf(beat)),event.part==='chords'&&guitar?order*.013:0,run.spb,chordSound(),run.bus)}}
  for(let beat=Math.ceil(from-1e-6);beat<limit-1e-6;beat++)BandSounds.clickAt(Math.max(ctx.currentTime,timeOf(beat)),beat%4===0,run.bus.click);
  run.queued=limit;
}
async function play(index=picked){
  if(!(all()?idea.sections.some(part=>part.chords.length):chords().length)){message('Add a chord first.');return}
  const token=++starting;message('');el('play').textContent='Loading…';
  try{await sound()}catch(error){if(token===starting){el('play').textContent='Play';message('The instrument sounds could not be loaded. '+(error.message||''))}return}
  if(token!==starting)return;halt();
  const ctx=BandSounds.context,bus={};PARTS.forEach(([part])=>{bus[part]=ctx.createGain();bus[part].connect(nodes[part])});
  const first=compose(all()),from=first.segments.find(segment=>segment.section===section&&segment.index===index)?.beat||0;
  run={bus,spb:60/idea.tempo,anchorBeat:from,anchorTime:ctx.currentTime+.08,queued:from,blocks:[{start:0,round:0,...first}],segment:null};
  queue();timer=setInterval(queue,45);frame=requestAnimationFrame(follow);el('play').textContent='Stop';el('play').setAttribute('aria-pressed','true');
}
function halt(){clearInterval(timer);cancelAnimationFrame(frame);if(!run)return;const {bus}=run,now=BandSounds.context.currentTime;run=null;Object.values(bus).forEach(gain=>gain.gain.setTargetAtTime(0,now,.012));setTimeout(()=>Object.values(bus).forEach(gain=>gain.disconnect()),200)}
function stop(){starting++;halt();if(!built||!idea)return;el('play').textContent='Play';el('play').setAttribute('aria-pressed','false');drawProgression();drawPosition();drawPlaying()}
// An edit is heard from the next queued note, at the same place in the round.
function retake(){
  if(!run)return;const old=blockAt(run.queued),next=compose(all(),old.round);if(!next.beats){stop();return}
  run.blocks=[{...next,round:old.round,start:run.queued-(run.queued-old.start)%next.beats}];run.segment=null;
}
function retime(){if(!run)return;const time=timeOf(run.queued);run.anchorTime=time;run.anchorBeat=run.queued;run.spb=60/idea.tempo}
function follow(){
  if(!run)return;frame=requestAnimationFrame(follow);
  const ctx=BandSounds.context,beat=run.anchorBeat+Math.max(0,ctx.currentTime-(ctx.outputLatency||0)-run.anchorTime)/run.spb,block=blockAt(beat),inside=Math.max(0,beat-block.start),segment=block.segments.findLast(item=>item.beat<=inside+1e-6)||block.segments[0];
  const place=`Bar ${segment.bar+1}, beat ${Math.floor(inside+1e-6)%4+1}`;if(el('position').textContent!==place)el('position').textContent=place;
  if(segment===run.segment)return;run.segment=segment;
  if(segment.section!==section){section=segment.section;picked=segment.index;drawAll()}else{drawProgression();drawPlaying()}
}
// Lets you hear one chord as it is shown. The band has priority while it plays.
async function preview(index=picked,chord=null){
  if(run)return;const token=heard={};
  try{await sound()}catch{return}
  if(run||heard!==token)return;
  const list=chord?[{chord,beats:4}]:chords(),at=chord?0:index;if(!list[at])return;
  const ctx=BandSounds.context,notes=notesFor(list)[at],part=chordSound(),when=ctx.currentTime+.03,out=preview.out=(preview.out?.gain.setTargetAtTime(0,ctx.currentTime,.03),ctx.createGain());
  out.connect(nodes.master);BandSounds.voiceNote(BandSounds.sounds.bass,28+T.mod(L.bassOf(list[at].chord).pc-4,12),when,1.7,.6,out,'bass');
  notes.forEach((note,i)=>BandSounds.voiceNote(BandSounds.sounds[part],note,when+i*(part==='guitar'?.022:.004),1.7,part==='guitar'?.5:.8,out,'chords'));
}

/* Logic Pro */
function music(){
  const {events,segments}=compose(true),sounds={piano:['Piano',0],guitar:['Guitar',25]}[chordSound()],to=(part,name,channel,program)=>({name,channel,program,notes:events.filter(event=>event.part===part).map(event=>[+event.beat.toFixed(5),+event.beats.toFixed(5),event.note,Math.max(1,Math.min(127,Math.round(event.velocity*112)))])});
  const tracks=[to('chords',sounds[0],0,sounds[1]),to('bass','Bass',1,33),to('drums','Drums',9,0)].filter(track=>track.notes.length),markers=[];
  let last='';for(const segment of segments){const id=segment.section+'.'+segment.index;if(id===last)continue;last=id;markers.push([segment.beat,(segment.first&&idea.sections[segment.section].name?idea.sections[segment.section].name+': ':'')+segment.name])}
  return{tracks,markers};
}
async function toLogic(){
  if(!idea.sections.some(part=>part.chords.length)){message('Add a chord first.');return}
  message('');dirty=true;await saveNow();if(dirty||revision===null)return;
  const dialog=el('logic'),note=el('logic-note');
  try{
    const {path}=await ask({action:'logic-file',name,music:music()});
    note.textContent=path;el('logic-error').textContent='';dialog.showModal();
  }catch(error){message('The Logic file could not be created. '+error.message)}
}
async function openFile(where){try{await ask({action:'open',name,where});el('logic-error').textContent=''}catch(error){el('logic-error').textContent=error.message}}

/* What you see */
function message(text){el('message').textContent=text}
function drawAll(){
  el('tonic').innerHTML=T.KEYS[idea.key.mode].map(tonic=>`<option>${tonic}</option>`).join('');el('tonic').value=idea.key.tonic;el('mode').value=idea.key.mode;
  for(const instrument of['guitar','bass']){el(instrument+'-tuning').value=idea.tuning[instrument];const custom=el(instrument+'-custom');custom.hidden=idea.tuning[instrument]!=='custom';if(document.activeElement!==custom)custom.value=idea.custom_tuning[instrument];custom.classList.toggle('bad',!tuning(instrument).valid);custom.setAttribute('aria-invalid',String(!tuning(instrument).valid))}
  el('style').value=idea.style;el('sound').value=idea.sound;el('tempo').value=el('tempo-range').value=idea.tempo;if(document.activeElement!==el('notes'))el('notes').value=idea.notes;
  el('undo').disabled=!history.length;el('redo').disabled=!future.length;
  el('ready').innerHTML='<option value="">Add a progression…</option>'+T.PROGRESSIONS[idea.key.mode].map(([title],i)=>`<option value="${i}">${esc(title)}</option>`).join('');
  drawSections();drawProgression();drawPosition();drawEditor();drawSuggestions();drawPlaying();
}
function drawSections(){
  el('sections').innerHTML=idea.sections.map((part,i)=>`<button type="button" class="${i===section?'active':''}" aria-pressed="${i===section}" data-section="${i}">${esc(part.name||'Section '+(i+1))}</button>`).join('');
  if(document.activeElement!==el('section-name'))el('section-name').value=idea.sections[section].name;
  el('section-remove').disabled=idea.sections.length<2;
}
function drawProgression(){
  const list=chords(),playing=run?.segment&&run.segment.section===section?run.segment.index:-1,at=key();
  el('progression').innerHTML=list.map((item,i)=>`<button type="button" class="write-slot${i===picked?' picked':''}${i===playing?' playing':''}" style="--beats:${item.beats}" data-chord="${i}" aria-pressed="${i===picked}"><strong>${esc(L.name(item.chord))}</strong><small>${esc(L.numeral(item.chord,at))}${item.beats===4?'':' · '+LENGTHS.find(([beats])=>beats===item.beats)[1]}</small></button>`).join('')+`<button type="button" class="write-add" id="write-add">${list.length?'+ Chord':'+ First chord'}</button>`;
  el('add').onclick=()=>addChord();
}
function drawPosition(){if(run)return;const beats=chords().reduce((sum,item)=>sum+item.beats,0),bars=Math.ceil(beats/4);el('position').textContent=`${bars} bar${bars===1?'':'s'}`;el('padding').textContent=beats%4?`The last chord is held to fill its bar.`:''}
const byGroup=pick=>L.GROUPS.map(group=>`<optgroup label="${group}">${L.TYPES.filter(type=>type.group===group).map(type=>`<option value="${esc(type.suffix)}"${type.suffix===pick?' selected':''}>${type.label}${type.suffix?' ('+esc(type.suffix)+')':''}</option>`).join('')}</optgroup>`).join('');
// A note list that keeps the chord's own spelling, such as C♯ where the key would say D♭.
const noteOptions=(notes,pick,label=note=>L.noteName(note))=>notes.map(note=>`<option value="${note.pc}"${note.pc===pick?.pc?' selected':''}>${label(note.pc===pick?.pc?pick:note)}</option>`).join('');
function bassOptions(chord,at){
  const own=L.tones(chord),roles=['1st','2nd','3rd','4th','5th'],inside=own.filter(tone=>tone.pc!==chord.root.pc),rest=L.notesOf(at).filter(note=>!own.some(tone=>tone.pc===note.pc));
  return`<option value="">Root (${L.noteName(chord.root)})</option><optgroup label="Notes of the chord">${inside.map(tone=>`<option value="${tone.pc}"${tone.pc===chord.bass?.pc?' selected':''}>${L.noteName(tone)} (${tone.interval})</option>`).join('')}</optgroup><optgroup label="Other notes">${noteOptions(rest,chord.bass)}</optgroup>`;
}
const spelled=(pc,chord,at)=>L.tones(chord).find(tone=>tone.pc===pc)||L.notesOf(at)[T.mod(pc-at.tonic,12)];
function drawEditor(){
  const item=current(),at=key();el('editor').hidden=!item;el('empty').hidden=Boolean(item);if(!item)return;
  const {chord}=item;if(document.activeElement!==el('chord-name')||L.name(L.parse(el('chord-name').value)||chord)!==L.name(chord))el('chord-name').value=L.name(chord);el('chord-error').textContent='';
  el('root').innerHTML=noteOptions(L.notesOf(at),chord.root);el('type').innerHTML=byGroup(chord.suffix);el('bass').innerHTML=bassOptions(chord,at);el('beats').value=item.beats;
  el('explain').textContent=L.explain(chord,around().next,at);el('left').disabled=!picked;el('right').disabled=picked>=chords().length-1;
}
function drawSuggestions(){
  const place=around(),list=chords(),sevenths=list.some(item=>/7|9|11|13/.test(item.chord.suffix)),groups=L.suggest({...place,key:key(),sevenths});
  el('suggest-title').textContent=list.length?`Instead of ${L.name(place.current)}`:'Start with';
  el('suggestions').innerHTML=groups.map((group,g)=>`<h3>${esc(group.title)}</h3><div class="write-ideas">${group.items.map((item,i)=>`<button type="button" data-group="${g}" data-item="${i}"><strong>${esc(item.name)}</strong><span>${esc(item.why)}</span></button>`).join('')}</div>`).join('');
  el('suggestions').onclick=event=>{const button=event.target.closest('[data-item]');if(button)setChord(groups[button.dataset.group].items[button.dataset.item].chord)};
}
// The instruments show the chosen chord, or the one the band plays.
function drawPlaying(){
  const live=run?.segment&&run.segment.section===section?run.segment.index:picked,item=chords()[live];showing=item?live:null;
  el('now').textContent=item?L.name(item.chord):'';el('now-notes').textContent=item?`${L.tones(item.chord).map(L.noteName).join('  ')}${item.chord.bass?`  over ${L.noteName(item.chord.bass)}`:''}`:'Add a chord to see how to play it.';
  const names=item?L.names(item.chord):{},parts=item?Object.fromEntries(L.tones(item.chord).map(tone=>[tone.pc,tone.interval])):{},low=item?L.bassOf(item.chord).pc:null;
  const tone=pc=>`<span class="tone ${pc===low?'chord-root':'chord'}">${prefs.intervals?parts[pc]||T.interval(pc,item.chord.root.pc):names[pc]}</span>`;
  const guitar=tuning('guitar'),found=item?shapeOf(item):{list:[],shape:null,index:0},whole=prefs.neck==='notes',end=Math.max(12,found.shape?.highest||0);
  el('shape-text').textContent=!item?'':found.shape?`${L.shapeText(found.shape.frets)}${found.shape.barre?`, bar fret ${found.shape.barre.fret}`:''}`:'No comfortable shape in this tuning';
  el('shape-count').textContent=found.list.length?`${found.index+1} of ${found.list.length}`:'';for(const id of['shape-back','shape-next'])el(id).disabled=found.list.length<2;
  drawInstrument(el('guitar'),{instrument:'guitar',tuning:guitar.pcs,labels:guitar.labels,start:0,end},(pc,string,fret)=>!item?'':whole?(pc in names&&(pc in parts)?tone(pc):''):!found.shape?'':found.shape.frets[string]===fret?tone(pc):fret===0&&found.shape.frets[string]===null?'<span class="tone muted" title="Do not play">×</span>':'');
  const bass=tuning('bass');drawInstrument(el('bass-neck'),{instrument:'bass',tuning:bass.pcs,labels:bass.labels,start:0,end:12},pc=>item&&pc in names?tone(pc):'');
  const hands=item?handsOf(chords())[live]:null,down=hands?new Set([...hands.left,...hands.right]):new Set();let white=0;
  el('turn-text').textContent=!hands?'':`Left ${label(hands.left)}, right ${label(hands.right)}`;el('turn-count').textContent=hands?item.turn==null?'Smoothest':`${hands.turn+1} of ${hands.turns}`:'';el('turn-auto').hidden=!item||item.turn==null;for(const id of['turn-back','turn-next'])el(id).disabled=!hands||hands.turns<2;
  function label(notes){return notes.map(note=>names[note%12]).join(' ')}
  el('piano').innerHTML='<div class="keyboard write-keys">'+Array.from({length:37},(_,i)=>{const note=48+i,mark=down.has(note)?tone(note%12):'';if([1,3,6,8,10].includes(note%12))return`<div class="piano-key black" style="left:${white/22*100}%">${mark}</div>`;white++;return`<div class="piano-key">${mark}</div>`}).join('')+'</div>';
}
function turnShape(by){const item=chords()[showing];if(!item)return;const {list,index}=shapeOf(item);if(!list.length)return;const next=list[T.mod(index+by,list.length)];picked=showing;change(()=>{item.shape=next.frets.map(fret=>fret??'x').join(' ')});preview(picked)}
function turnPiano(by){const item=chords()[showing];if(!item)return;const hands=handsOf(chords())[showing];picked=showing;change(()=>{item.turn=by===null?undefined:T.mod(hands.turn+by,hands.turns)});preview(picked)}

/* Chord library */
let library=null;
const diagram=shape=>{
  const count=shape.frets.length,base=shape.highest<=4?1:shape.lowest,x=i=>12+i*11,y=f=>14+(f-base+.5)*13;
  return`<svg viewBox="0 0 ${24+(count-1)*11} 72" width="${24+(count-1)*11}" height="72" role="img" aria-label="${L.shapeText(shape.frets)}">${Array.from({length:5},(_,i)=>`<path d="M12 ${14+i*13}H${x(count-1)}" stroke="#777" stroke-width="${i||base>1?1:3}"/>`).join('')}${shape.frets.map((fret,i)=>`<path d="M${x(i)} 14V66" stroke="#777"/>${fret===null?`<text x="${x(i)}" y="10" text-anchor="middle">×</text>`:fret===0?`<circle cx="${x(i)}" cy="7" r="3" fill="none" stroke="#ddd"/>`:`<circle cx="${x(i)}" cy="${y(fret)}" r="4.6" fill="#f0b54a"/>`}`).join('')}${base>1?`<text x="0" y="${y(base)+4}">${base}</text>`:''}</svg>`;
};
function openLibrary(){const item=current();library={chord:item?item.chord:L.parse(idea.key.tonic+(idea.key.mode==='minor'?'m':'')),search:''};el('search').value='';drawLibrary();el('library').showModal()}
function drawLibrary(){
  const at=key(),{chord}=library,plain={...chord,bass:null},words=library.search.toLowerCase().split(/\s+/).filter(Boolean);
  el('library-root').innerHTML=noteOptions(L.notesOf(at),chord.root);
  const card=(item,title,text,on,data)=>`<button type="button" class="${on?'on':''}" aria-pressed="${on}" ${data}><strong>${esc(L.name(item))}</strong><span>${title}</span><small>${text}</small></button>`;
  const simple=text=>text.toLowerCase().replace(/♯/g,'#').replace(/♭/g,'b'),match=type=>{const text=simple(type.label+' '+type.about+' '+type.group+' '+type.suffix+' '+noteLetter(chord)+type.suffix);return words.every(word=>text.includes(simple(word)))};
  const sections=L.GROUPS.map(group=>[group,L.TYPES.filter(type=>type.group===group&&match(type))]).filter(([,types])=>types.length);
  const basses=!words.length||words.some(word=>'slash bass inversion'.includes(word));
  el('library-list').innerHTML=(sections.map(([group,types])=>`<h3>${group}</h3><div class="write-cards">${types.map(type=>card({...plain,suffix:type.suffix},type.label,esc(type.about),type.suffix===chord.suffix,`data-type="${esc(type.suffix)}"`)).join('')}</div>`).join('')
    +(basses?`<h3>${esc(L.name(plain))} with a different bass note</h3><div class="write-cards">${Array.from({length:11},(_,i)=>spelled(T.mod(chord.root.pc+i+1,12),plain,at)).map(bass=>card({...plain,bass},'Slash chord',esc(L.bassRole(plain,bass)),bass.pc===chord.bass?.pc,`data-bass="${bass.pc}"`)).join('')}</div>`:''))||'<p>No chord type matches. Try “minor”, “sus”, “altered”, or “9”.</p>';
  const shapes=shapesOf(chord).slice(0,4);
  el('library-pick').innerHTML=`<div><strong>${esc(L.name(chord))}</strong><p>${L.tones(chord).map(L.noteName).join('  ')}${chord.bass?'  over '+L.noteName(chord.bass):''}</p></div><div class="write-diagrams">${shapes.map(diagram).join('')||'<p>No comfortable guitar shape in this tuning</p>'}</div>`;
  el('library-use').textContent=current()?`Replace ${L.name(current().chord)}`:'Use this chord';el('library-after').hidden=!current();
}
const noteLetter=chord=>L.noteName(chord.root);
function pickLibrary(next){library.chord=next;const list=el('library-list'),top=list.scrollTop;drawLibrary();list.scrollTop=top;preview(0,next)}

/* Page */
const field=(id,label,control)=>`<div class="study-field"><label for="write-${id}">${label}</label>${control}</div>`;
const select=(id,options,more='')=>`<select id="write-${id}"${more}>${options.map(([value,label])=>`<option value="${value}">${label}</option>`).join('')}</select>`;
const button=(id,text,kind='ghost small',more='')=>`<button class="btn ${kind}" id="write-${id}" type="button"${more}>${text}</button>`;
const strings=instrument=>field(instrument+'-tuning',instrument==='guitar'?'Guitar tuning':'Bass tuning',select(instrument+'-tuning',tuningOptions(instrument))+`<input class="tuning-custom" id="write-${instrument}-custom" aria-label="Custom ${instrument} tuning, low to high" placeholder="Low → high: D A D G" maxlength="40">`);
function build(){
  document.getElementById('write-content').innerHTML=`
<div class="write-bar">${field('idea','Idea',select('idea',[]))}${field('name','Name','<input id="write-name" maxlength="80" placeholder="New idea" autocomplete="off">')}<div class="toolbar">${button('new','New')}${button('duplicate','Duplicate')}${button('remove','Remove')}</div><div class="toolbar write-actions"><span class="write-status" id="write-status" role="status"></span>${button('undo','Undo')}${button('redo','Redo')}${button('to-logic','Create Logic file','secondary small')}</div></div>
<div class="write-controls">${field('tonic','Key',select('tonic',[]))}${field('mode','Mode',select('mode',[['major','Major'],['minor','Minor']]))}<label class="check" title="When you change the key, the chords move with it"><input id="write-move" type="checkbox"> Move chords</label>${strings('guitar')}${strings('bass')}${field('style','Band',select('style',Object.entries(T.STYLES).map(([id,style])=>[id,style.name])))}${field('sound','Chords played on',select('sound',[['auto','Match the band'],['piano','Piano'],['guitar','Guitar']]))}</div>
<p class="jam-message" id="write-message" role="alert"></p>
<section class="write-song" aria-label="Progression"><div class="write-parts"><div class="write-tabs" id="write-sections" role="group" aria-label="Sections"></div>${button('section-add','+ Section')}<input id="write-section-name" aria-label="Section name" maxlength="40" placeholder="Section name" autocomplete="off">${button('section-copy','Duplicate section')}${button('section-remove','Remove section')}<select id="write-ready" aria-label="Add a ready-made progression"></select></div><div class="write-progression" id="write-progression"></div><p class="hint" id="write-padding"></p></section>
<div class="write-desk"><section class="write-chord" aria-label="Chord"><div id="write-editor"><div class="write-name-row"><div class="field"><label for="write-chord-name">Chord</label><input id="write-chord-name" maxlength="24" spellcheck="false" autocomplete="off" aria-describedby="write-chord-error"></div>${button('hear','Hear')}${button('open-library','Chord library','secondary small')}</div><p class="form-error" id="write-chord-error" role="alert"></p><p id="write-explain"></p><div class="write-fields">${field('root','Root',select('root',[]))}${field('type','Type',select('type',[]))}${field('bass','Bass note',select('bass',[]))}${field('beats','Length',select('beats',LENGTHS))}</div><div class="toolbar">${button('left','← Earlier')}${button('right','Later →')}${button('chord-copy','Duplicate')}${button('chord-remove','Remove')}</div></div><div id="write-empty"><p>Choose a chord below, or open the library.</p>${button('empty-library','Chord library','secondary small')}</div><h2 id="write-suggest-title"></h2><div id="write-suggestions"></div></section>
<section class="write-play" aria-label="How to play it"><div class="write-now"><strong id="write-now"></strong><span id="write-now-notes"></span><label class="check"><input id="write-intervals" type="checkbox"> Intervals</label></div>
<div class="write-instrument"><div class="write-instrument-head"><h2>Guitar</h2><span id="write-shape-text"></span><div class="toolbar"><label class="check"><input id="write-all-notes" type="checkbox"> All notes</label>${button('shape-back','‹','ghost small',' aria-label="Previous guitar position"')}<span class="write-count" id="write-shape-count"></span>${button('shape-next','›','ghost small',' aria-label="Next guitar position"')}</div></div><div class="improv-map" id="write-guitar"></div></div>
<div class="write-instrument"><div class="write-instrument-head"><h2>Bass</h2><span>Every note of the chord; the ring is the bass note</span></div><div class="improv-map" id="write-bass-neck"></div></div>
<div class="write-instrument"><div class="write-instrument-head"><h2>Piano</h2><span id="write-turn-text"></span><div class="toolbar">${button('turn-auto','Smoothest')}${button('turn-back','‹','ghost small',' aria-label="Previous piano position"')}<span class="write-count" id="write-turn-count"></span>${button('turn-next','›','ghost small',' aria-label="Next piano position"')}</div></div><div class="improv-map" id="write-piano"></div></div></section></div>
<div class="field write-notes"><label for="write-notes">Notes and lyrics</label><textarea id="write-notes" rows="5" maxlength="100000"></textarea></div>
<div class="jam-install" id="write-install" hidden><p id="write-install-text">You are hearing simple generated sounds. Download the recorded instruments once (about 8 MB) for a better sound.</p>${button('install-button','Download sounds','secondary small')}</div>
<div class="desk"></div><div class="deck"><div class="transport write-transport"><button class="btn" id="write-play" type="button" aria-pressed="false">Play</button><span class="time" id="write-position" aria-live="off"></span><select id="write-scope" aria-label="What to play"><option value="section">This section</option><option value="all">Whole idea</option></select><div class="jam-tempo"><label for="write-tempo">Tempo</label><input id="write-tempo" type="number" min="40" max="240"><input id="write-tempo-range" type="range" min="40" max="240" aria-label="Tempo slider"></div><div class="toolbar write-mutes" role="group" aria-label="Mute">${PARTS.map(([part,label])=>`<button class="btn ghost small" type="button" data-write-mute="${part}">${label}</button>`).join('')}</div><div class="master"><label for="write-master">Master</label><input id="write-master" type="range" min="0" max="1" step=".01"></div></div></div>
<dialog id="write-library" aria-labelledby="write-library-title"><header><h2 id="write-library-title">Chord library</h2>${field('library-root','Root',select('library-root',[]))}<div class="study-field"><label for="write-search">Search</label><input id="write-search" type="search" placeholder="minor, sus, altered, 9…" autocomplete="off"></div>${button('library-close','Close')}</header><div id="write-library-list"></div><footer><div id="write-library-pick"></div><div class="toolbar">${button('library-use','','')}${button('library-after','Add after it','secondary')}</div></footer></dialog>
<dialog id="write-logic" aria-labelledby="write-logic-title"><h2 id="write-logic-title">The Logic file is ready</h2><p>Logic opens it as a new project with one track for each instrument, the tempo, and the chord names as markers. Then choose your own sounds. A text file with the chords is next to it.</p><code id="write-logic-note"></code><p class="form-error" id="write-logic-error" role="alert"></p><footer>${button('logic-open','Open in Logic Pro','')}${button('logic-finder','Show in Finder','secondary')}${button('logic-close','Close','ghost')}</footer></dialog>`;
  built=true;
  const on=(id,action,event='onclick')=>el(id)[event]=action;
  on('idea',e=>e.target.value&&openIdea(e.target.value),'onchange');on('name',e=>rename(e.target.value),'onchange');for(const action of['new','duplicate','remove'])on(action,()=>manage(action));
  on('undo',()=>step(history,future));on('redo',()=>step(future,history));on('to-logic',toLogic);on('logic-open',()=>openFile('logic'));on('logic-finder',()=>openFile('finder'));on('logic-close',()=>el('logic').close());
  on('tonic',e=>{const tonic=e.target.value;change(()=>{const from=key();idea.key.tonic=tonic;if(prefs.move)idea.sections.forEach(part=>part.chords.forEach(item=>Object.assign(item,{chord:L.transpose(item.chord,from,key()),shape:undefined})))})},'onchange');
  // The same note names the key of the other mode; a missing spelling takes its neighbor name.
  on('mode',e=>{const mode=e.target.value;change(()=>{const pc=T.KEYS[idea.key.mode].indexOf(idea.key.tonic);idea.key={mode,tonic:T.KEYS[mode][pc]}})},'onchange');
  on('move',e=>{prefs.move=e.target.checked;remember()},'onchange');el('move').checked=prefs.move;
  for(const instrument of['guitar','bass']){on(instrument+'-tuning',e=>change(()=>{idea.tuning[instrument]=e.target.value;if(e.target.value==='custom'&&!idea.custom_tuning[instrument])idea.custom_tuning[instrument]=IMPROV_TUNINGS[instrument].standard.join(' ')}),'onchange');on(instrument+'-custom',e=>change(()=>{idea.custom_tuning[instrument]=e.target.value}),'onchange')}
  on('style',e=>{const style=e.target.value;change(()=>{idea.style=style})},'onchange');on('sound',e=>{const value=e.target.value;change(()=>{idea.sound=value})},'onchange');
  on('sections',e=>{const tab=e.target.closest('[data-section]');if(!tab)return;section=Number(tab.dataset.section);picked=0;drawAll();if(run)play(0)});
  on('section-add',()=>{if(idea.sections.length>=12){message('An idea holds up to 12 sections.');return}change(()=>{idea.sections.splice(section+1,0,{name:['Verse','Chorus','Bridge','Intro','Outro'].find(title=>!idea.sections.some(part=>part.name===title))||'Section',chords:[]});section++;picked=0})});
  on('section-copy',()=>{if(idea.sections.length>=12){message('An idea holds up to 12 sections.');return}change(()=>{const part=idea.sections[section];idea.sections.splice(section+1,0,{name:(part.name+' 2').slice(0,40),chords:part.chords.map(item=>({...item}))});section++})});
  on('section-remove',()=>change(()=>{idea.sections.splice(section,1);section=Math.max(0,section-1);picked=0}));on('section-name',e=>change(()=>{idea.sections[section].name=e.target.value.trim()}),'onchange');
  on('ready',e=>{const choice=T.PROGRESSIONS[idea.key.mode][e.target.value];e.target.value='';if(!choice)return;const at=key(),items=T.timeline(T.parseProgression(choice[1],at).bars,at).map(({name,beats})=>({chord:L.parse(name),beats}));if(chords().length+items.length>64){message('A section holds up to 64 chords. Add another section.');return}change(()=>{const from=chords().length;chords().push(...items);picked=from})},'onchange');
  on('progression',e=>{const slot=e.target.closest('[data-chord]');if(!slot)return;picked=Number(slot.dataset.chord);if(run){play(picked);drawEditor();drawSuggestions();return}drawProgression();drawEditor();drawSuggestions();drawPlaying();preview();el('progression').querySelector(`[data-chord="${picked}"]`)?.focus()});
  on('chord-name',e=>{const chord=L.parse(e.target.value);if(!chord){el('chord-error').textContent='This is not a chord I know. Try Am7, F/G, or E7#9.';return}if(L.name(chord)!==L.name(current().chord))setChord(chord);else e.target.value=L.name(chord)},'onchange');
  on('hear',()=>preview());on('open-library',openLibrary);on('empty-library',openLibrary);
  on('root',e=>{const root=L.notesOf(key())[T.mod(Number(e.target.value)-key().tonic,12)],{chord}=current();setChord({...chord,root,bass:chord.bass?.pc===root.pc?null:chord.bass})},'onchange');
  on('type',e=>setChord({...current().chord,suffix:e.target.value}),'onchange');on('bass',e=>{const {chord}=current();setChord({...chord,bass:e.target.value===''?null:spelled(Number(e.target.value),chord,key())})},'onchange');
  on('beats',e=>{const beats=Number(e.target.value);change(()=>{current().beats=beats})},'onchange');
  const shift=by=>change(()=>{const list=chords(),[item]=list.splice(picked,1);picked+=by;list.splice(picked,0,item)});on('left',()=>shift(-1));on('right',()=>shift(1));
  on('chord-copy',()=>{if(chords().length<64)change(()=>{chords().splice(picked+1,0,{...current()});picked++})});on('chord-remove',()=>change(()=>chords().splice(picked,1)));
  on('shape-back',()=>turnShape(-1));on('shape-next',()=>turnShape(1));on('turn-back',()=>turnPiano(-1));on('turn-next',()=>turnPiano(1));on('turn-auto',()=>turnPiano(null));
  el('intervals').checked=prefs.intervals;on('intervals',e=>{prefs.intervals=e.target.checked;remember();drawPlaying()},'onchange');el('all-notes').checked=prefs.neck==='notes';on('all-notes',e=>{prefs.neck=e.target.checked?'notes':'shape';remember();drawPlaying()},'onchange');
  on('notes',e=>{idea.notes=e.target.value;saveSoon()},'oninput');
  on('play',()=>{run||el('play').textContent!=='Play'?stop():play()});el('scope').value=prefs.scope;on('scope',e=>{prefs.scope=e.target.value;remember();if(run)play();drawSuggestions()},'onchange');
  const tempo=value=>{idea.tempo=Math.min(240,Math.max(40,Math.round(Number(value))||96));el('tempo').value=el('tempo-range').value=idea.tempo;retime();saveSoon()};on('tempo',e=>tempo(e.target.value),'onchange');on('tempo-range',e=>tempo(e.target.value),'oninput');
  el('master').value=prefs.master;on('master',e=>{prefs.master=Number(e.target.value);applyMixer();remember()},'oninput');
  document.querySelectorAll('[data-write-mute]').forEach(item=>{const part=item.dataset.writeMute,show=()=>{item.classList.toggle('muted',Boolean(prefs.muted[part]));item.setAttribute('aria-pressed',String(!prefs.muted[part]));item.title=prefs.muted[part]?'Muted':'Playing'};show();item.onclick=()=>{prefs.muted[part]=!prefs.muted[part];show();applyMixer();remember()}});
  on('install-button',async()=>{await BandSounds.install(el('install-button'),el('install-text'));sound().catch(()=>{})});
  on('library-close',()=>el('library').close());on('search',e=>{library.search=e.target.value;drawLibrary()},'oninput');
  on('library-root',e=>pickLibrary({...library.chord,root:L.notesOf(key())[T.mod(Number(e.target.value)-key().tonic,12)],bass:null}),'onchange');
  on('library-list',e=>{const card=e.target.closest('button');if(!card)return;const {chord}=library;if(card.dataset.type!==undefined)pickLibrary({...chord,suffix:card.dataset.type,bass:null});else pickLibrary({...chord,bass:chord.bass?.pc===Number(card.dataset.bass)?null:spelled(Number(card.dataset.bass),{...chord,bass:null},key())})});
  on('library-use',()=>{el('library').close();setChord(library.chord)});on('library-after',()=>{el('library').close();addChord(library.chord)});
}
let opening=null;
async function open(){
  if(!built){build();idea=fresh();drawAll();opening=listIdeas().then(()=>{const last=ideas.includes(prefs.last)?prefs.last:ideas[0];if(last&&!history.length)return openIdea(last)}).catch(error=>message('Your ideas could not be read. '+error.message))}
  else if(!dirty)listIdeas().catch(()=>{});
}
function close(){if(!built)return;if(run||el('play').textContent!=='Play')stop();if(dirty)saveNow()}
document.addEventListener('visibilitychange',()=>{queue();if(document.hidden&&dirty)saveNow()});
window.addEventListener('beforeunload',event=>{if(dirty){saveNow();event.preventDefault()}});
document.addEventListener('keydown',event=>{
  if(!built||!document.getElementById('write').classList.contains('active')||event.target.closest('dialog'))return;
  const typing=event.target.closest('input:not([type=range],[type=checkbox]),textarea');
  if((event.metaKey||event.ctrlKey)&&event.code==='KeyZ'&&!typing){event.preventDefault();event.shiftKey?step(future,history):step(history,future);return}
  if(event.code!=='Space'||event.repeat||event.metaKey||event.ctrlKey||typing||event.target.closest('select,button,summary,a,input[type=checkbox]'))return;
  event.preventDefault();el('play').click();
});
return{open,close};
})();
