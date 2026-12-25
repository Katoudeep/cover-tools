/* Lyrics on the Live page: find them in LRCLIB, let the vocals set the times, or tap the times.
   Times are in seconds of the song. Lines that still need a check are kept as a list of times
   in lyricsSettings.unsure, so a line is no longer unsure when its time changes. */
const Lyrics=(()=>{
let saved=null,past=[],timing='',language='',tap=null;
const el=id=>document.getElementById(id);
const same=(a,b)=>Math.abs(a-b)<.006;
const stamp=time=>{const hundredths=Math.round(Math.max(0,time)*100);return String(Math.floor(hundredths/6000)).padStart(2,'0')+':'+(hundredths%6000/100).toFixed(2).padStart(5,'0')};
const toText=lines=>lines.map(line=>line.time===null?line.text:'['+stamp(line.time)+']'+line.text).join('\n');
const plural=(count,word)=>count+' '+word+(count===1?'':'s');
async function api(path,data){
  const response=await fetch(path,data&&{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}),body=await response.json().catch(()=>({}));
  if(!response.ok)throw new Error(body.error||'CoverForge did not answer. Is it still running?');
  return body;
}
function say(text,bad=false){const message=el('lyrics-message');message.textContent=text;message.classList.toggle('bad',bad)}
function dialog(id,html){
  let box=el(id);if(!box){box=document.createElement('dialog');box.id=id;box.className='lyrics-dialog';document.body.append(box)}
  box.innerHTML=html;if(!box.open)box.showModal();return box;
}

// Called with every version that comes from the server.
function shown(body){
  saved=body;const lines=body.lines||[],timed=lines.filter(line=>line.time!==null).length,unsure=unsureLines(lines).length;
  el('lyrics-count').innerHTML=!lines.length?'':timed?`${timed===lines.length?plural(timed,'line')+', all with a time':timed+' of '+plural(lines.length,'line')+' have a time'}${unsure?` · <span class="unsure">${plural(unsure,'time')} to check</span>`:''}`:plural(lines.length,'line')+' without times';
  el('lyrics-undo').disabled=!past.length;
}
const unsureLines=lines=>lines.filter(line=>line.time!==null&&(saved?.settings?.unsure||[]).some(time=>same(time,line.time)));
function opened(){past=[];saved=null;el('lyrics-count').textContent='';el('lyrics-undo').disabled=true}
function remember(){
  if(!saved?.raw_lrc||past.at(-1)?.text===saved.raw_lrc)return;
  past.push({text:saved.raw_lrc,settings:{...saved.settings}});if(past.length>20)past.shift();
}
// New times belong to the song itself, so an earlier offset no longer applies.
async function replace(text,{unsure=[],offset=0}={}){
  remember();lyricsSettings.unsure=unsure;el('lyrics-timing-offset').value=String(offset);el('lyrics-editor').value=text;
  return saveLyrics();
}
async function undo(){
  const last=past.pop();if(!last)return;
  lyricsSettings.unsure=last.settings.unsure||[];el('lyrics-timing-offset').value=String(last.settings.practice_offset_seconds||0);el('lyrics-editor').value=last.text;
  if(await saveLyrics())say('Went back to the version before.');else past.push(last);
}
async function pasted(){
  const editor=el('lyrics-editor'),before=editor.value;
  try{
    const clean=await api('/api/lyrics-clean',{text:before});if(editor.value!==before)return;
    editor.value=clean.text;if(await saveLyrics()&&clean.removed)say(`Saved. Removed ${plural(clean.removed,'line')} that ${clean.removed===1?'is':'are'} not sung, such as [Chorus].`);
  }catch(error){say(error.message,true)}
}

/* 1. Find */
let measured=null;
function measure(){
  measured=null;const track=media?.mix||media?.source?.[0]||media?.stems?.[0];if(!track)return Promise.resolve();
  return new Promise(resolve=>{const audio=new Audio();audio.preload='metadata';audio.onloadedmetadata=()=>{measured=audio.duration;resolve()};audio.onerror=resolve;setTimeout(resolve,2500);audio.src=track.url});
}
function openFind(){
  const project=currentProject,length=measure();
  const box=dialog('lyrics-find',`<h2>Find lyrics</h2><p>Searches LRCLIB, a free and open lyrics database. Only the title and artist are sent.</p>
<form class="lyrics-fields"><div class="field"><label for="find-title">Title</label><input id="find-title" type="text" maxlength="200" autocomplete="off" required value="${esc(project.replace(/[-_]+/g,' ').trim())}"></div>
<div class="field"><label for="find-artist">Artist</label><input id="find-artist" type="text" maxlength="200" autocomplete="off"></div><button class="btn" type="submit">Search</button></form>
<p class="note" role="status"></p><ul id="lyrics-results"></ul><footer><button class="btn ghost push" type="button" data-close>Close</button></footer>`);
  const note=(text,bad)=>{const place=box.querySelector('.note');place.textContent=text;place.classList.toggle('bad',Boolean(bad))};
  box.querySelector('[data-close]').onclick=()=>box.close();el('find-title').select();
  box.querySelector('form').onsubmit=async event=>{
    event.preventDefault();const go=event.submitter||box.querySelector('form button');go.disabled=true;note('Searching…');el('lyrics-results').innerHTML='';
    try{
      await length;
      const {results}=await api('/api/lyrics-search',{project,title:el('find-title').value,artist:el('find-artist').value,seconds:measured});
      note(results.length?'':'Nothing was found. Try a shorter title or another spelling, or paste the words yourself.',!results.length);
      el('lyrics-results').innerHTML=results.map((item,i)=>`<li><div><strong>${esc(item.title)}</strong><small>${esc([item.artist,item.album].filter(Boolean).join(' · '))}</small>
<small class="${item.timed&&item.same_length?'good':''}">${item.timed?'With times':'Words only'}${item.seconds?' · '+fmt(item.seconds):''}${item.same_length?', same length as yours':item.difference?`, ${fmt(Math.abs(item.difference))} ${item.difference>0?'longer':'shorter'} than yours`:''}</small></div>
<button class="btn ${i?'ghost':''} small" type="button" data-use="${i}">Use</button><details><summary>Show the words</summary><pre>${esc(item.text.replace(/^\[[\d:.]+\] ?/gm,''))}</pre></details></li>`).join('');
      box.querySelectorAll('[data-use]').forEach(button=>button.onclick=async()=>{
        if(project!==currentProject)return box.close();
        box.querySelectorAll('[data-use]').forEach(other=>other.disabled=true);note('Comparing with your recording…');
        try{await use(results[button.dataset.use],project);box.close()}catch(error){note(error.message,true);box.querySelectorAll('[data-use]').forEach(other=>other.disabled=false)}
      });
    }catch(error){note(error.message,true)}finally{go.disabled=false}
  };
}
async function use(item,project){
  if(!item.timed){
    const clean=await api('/api/lyrics-clean',{text:item.text});if(project!==currentProject)return;
    if(!await replace(clean.text))throw new Error('The lyrics could not be saved.');
    say('Saved the words. Now set the times: from the vocals, or by tapping.');return;
  }
  const fit=await api('/api/lyrics-line-up',{project,raw_lrc:item.text});if(project!==currentProject)return;
  if(!await replace(fit.raw_lrc))throw new Error('The lyrics could not be saved.');
  const check=' Play the song in Review to check.';
  if(fit.checked)say(fit.shift?`Saved. Your recording starts at another moment, so all lines were moved ${Math.abs(fit.shift).toFixed(1)} s ${fit.shift>0?'later':'earlier'}.`+check:'Saved. The times fit your vocals.');
  else if(fit.reason==='no-vocals')say('Saved.'+(item.same_length?'':' The length is different from your recording.')+' There is no Vocals stem to compare with.'+check);
  else say('Saved, but it is not clear if the times fit your recording'+(item.same_length||!item.difference?'.':', which has a different length.')+' Play the song in Review. If they are wrong, set the times from the vocals or tap them.');
}

/* 2. From the vocals */
function guessLanguage(text){return/[\u3040-\u30ff]/.test(text)?'ja':/[\uac00-\ud7af]/.test(text)?'ko':/[\u4e00-\u9fff]/.test(text)?'zh':/[¿¡ñ]/i.test(text)?'es':/[ãõ]/i.test(text)?'pt':/ß/.test(text)?'de':null}
async function openVocals(){
  const project=currentProject;if(!await saveLyrics())return;
  if(!saved.lines.some(line=>line.text)){say('Paste the words first, or find them.',true);el('lyrics-editor').focus();return}
  let state;try{state=await api('/api/lyrics-timing?project='+encodeURIComponent(project))}catch(error){say(error.message,true);return}
  const missing=!state.vocals?'This needs the Vocals stem. Separate the song in Prepare first, or tap the times.':'',guess=guessLanguage(saved.raw_lrc)||language||'en';
  const box=dialog('lyrics-vocals',`<h2>Set the times from the vocals</h2><p>A speech program on this computer listens to your Vocals stem and matches every line. Nothing is sent to the internet.</p>
${missing?`<p class="note bad">${missing}</p>`:!state.installed?`<p class="note bad">The program lyric-align is not installed yet. Run this in Terminal once, then choose Check again.</p><code class="command">${esc(state.install_command)}</code>`:
`<div class="lyrics-fields"><div class="field"><label for="vocals-language">Language of the words</label><select id="vocals-language">${Object.entries(state.languages).map(([code,name])=>`<option value="${code}" ${code===guess?'selected':''}>${name}</option>`).join('')}</select></div>
<div class="field"><label for="vocals-model">Speech model</label><select id="vocals-model">${state.models.map(item=>`<option value="${item.name}" ${item.name==='medium'?'selected':''}>${item.name==='medium'?'Better':'Smaller and faster'}, ${item.ready?'ready':item.gigabytes+' GB download'}</option>`).join('')}</select></div></div>
<p>It can take several minutes. You can close this window and keep working. Repeated choruses are the hardest part, so check those.</p><p class="note" role="status">${timing?'It is already running.':''}</p>`}
<footer><button class="btn ghost push" type="button" data-close>Close</button>${missing?'':state.installed?`<button class="btn" type="button" data-start ${timing?'disabled':''}>Start</button>`:'<button class="btn" type="button" data-again>Check again</button>'}</footer>`);
  box.querySelector('[data-close]').onclick=()=>box.close();
  box.querySelector('[data-again]')?.addEventListener('click',openVocals);
  box.querySelector('[data-start]')?.addEventListener('click',async event=>{
    const note=box.querySelector('.note'),start=event.currentTarget;start.disabled=true;language=el('vocals-language').value;note.classList.remove('bad');
    try{
      note.textContent='Starting…';timing=project;
      const job=await api('/api/jobs',{action:'lyrics',params:{name:project,language,model:el('vocals-model').value}});
      follow(job,project,text=>{if(note.isConnected)note.textContent=text},()=>{if(note.isConnected&&box.open)box.close()},text=>{if(note.isConnected){note.textContent=text;note.classList.add('bad');start.disabled=false}});
    }catch(error){timing='';note.textContent=error.message;note.classList.add('bad');start.disabled=false}
  });
}
async function follow(job,project,progress,done,failed){
  let lost=0;
  while(['queued','running'].includes(job.status)){
    const text=jobMessage(job);progress(text);if(project===currentProject)say(text);
    await new Promise(resolve=>setTimeout(resolve,1500));
    try{const next=(await api('/api/jobs')).find(item=>item.id===job.id);if(!next)break;job=next;lost=0}catch{if(++lost>20)break}
  }
  timing='';const text=jobMessage(job);loadJobs();
  if(job.status!=='succeeded'){const why=['queued','running'].includes(job.status)?'The connection to CoverForge was lost.':text;failed(why);if(project===currentProject)say(why,true);return}
  done();if(project!==currentProject)return;
  remember();await loadLyrics();say(text);
}

/* 3. Tap */
async function openTap(){
  const project=currentProject,tracks=[];if(!await saveLyrics())return;
  if(!saved.lines.length){say('Paste the words first, or find them.',true);el('lyrics-editor').focus();return}
  const mix=media?.mix||media?.source?.[0],vocals=media?.stems?.find(item=>/vocal/i.test(item.name)&&!/no[ _]vocal|instrumental/i.test(item.name));
  if(mix)tracks.push(['Full song',mix.url]);if(vocals)tracks.push(['Vocals only',vocals.url]);
  if(!tracks.length){say('This project has no audio yet. Download the song in Prepare first.',true);return}
  stopAll();const offset=Number(lyricsSettings.practice_offset_seconds||0),unsure=unsureLines(saved.lines);
  // The offset becomes part of the times, so that what you hear here is what you see everywhere.
  const lines=saved.lines.map(line=>({text:line.text,time:line.time===null?null:Math.max(0,line.time+offset),unsure:unsure.includes(line)}));
  const box=dialog('lyrics-tap',`<header><h2>Tap the times</h2><span class="count" id="tap-count"></span><p>Play the song and press <kbd>Space</kbd> when each line starts. To correct a line, click it: the song goes back a little, and you tap again.</p></header>
<ol id="tap-lines">${lines.map((line,i)=>`<li><button type="button" data-line="${i}"><time></time><span>${esc(line.text)||'♪'}</span><small></small></button></li>`).join('')}</ol>
<div id="tap-deck"><input id="tap-seek" type="range" min="0" max="1000" value="0" aria-label="Position in the song">
<div class="row"><button class="btn secondary" type="button" id="tap-play">Play</button><button class="btn" type="button" id="tap-hit">Line starts now</button><button class="btn ghost" type="button" id="tap-back">Back one line</button></div>
<div class="row" id="tap-line-tools"><span id="tap-now">0:00</span><button class="btn ghost small" type="button" data-move="-.1">−0.1 s</button><button class="btn ghost small" type="button" data-move=".1">+0.1 s</button><button class="btn ghost small" type="button" id="tap-right">This time is right</button>
<select id="tap-track" class="push" aria-label="What to play">${tracks.map(([name,url])=>`<option value="${esc(url)}">${name}</option>`).join('')}</select><select id="tap-speed" aria-label="Speed"><option value="1">Normal speed</option><option value=".75">75% speed</option><option value=".5">50% speed</option></select></div>
<div class="row"><button class="btn ghost push" type="button" id="tap-close">Close</button><button class="btn" type="button" id="tap-save">Save times</button></div></div>`);
  const audio=new Audio(tracks[0][1]);audio.preload='auto';
  const first=lines.findIndex(line=>line.time===null||line.unsure);
  tap={box,audio,lines,project,next:Math.max(0,first),picked:lines[first]?.unsure?first:null,changed:false,timer:0};
  if(first>0){const before=lines.slice(0,first).findLast(line=>line.time!==null);if(before)audio.addEventListener('loadedmetadata',()=>{audio.currentTime=Math.max(0,before.time-1)},{once:true})}
  const later=offset!==0;if(later)tap.changed=true;
  audio.onplay=audio.onpause=audio.onended=()=>{if(tap)el('tap-play').textContent=audio.paused?'Play':'Pause'};
  audio.onerror=()=>{if(tap)el('tap-count').textContent='The audio could not be played.'};
  el('tap-play').onclick=playTap;el('tap-hit').onclick=hit;el('tap-back').onclick=back;el('tap-close').onclick=closeTap;el('tap-save').onclick=saveTap;
  el('tap-seek').oninput=event=>{if(audio.duration)audio.currentTime=event.target.value/1000*audio.duration;clock()};
  el('tap-speed').onchange=event=>{audio.defaultPlaybackRate=audio.playbackRate=Number(event.target.value);event.target.blur()};
  el('tap-track').onchange=event=>{const at=audio.currentTime,playing=!audio.paused;audio.src=event.target.value;audio.addEventListener('loadedmetadata',()=>{audio.currentTime=at;if(playing)audio.play()},{once:true});event.target.blur()};
  el('tap-right').onclick=()=>{const line=chosen();if(!line?.unsure)return;line.unsure=false;tap.changed=true;const other=lines.findIndex(item=>item.unsure);if(other<0)draw();else{choose(other);draw(true)}};
  box.querySelectorAll('[data-move]').forEach(button=>button.onclick=()=>{const line=chosen();if(!line||line.time===null)return;line.time=Math.max(0,line.time+Number(button.dataset.move));line.unsure=false;tap.changed=true;draw()});
  el('tap-lines').onclick=event=>{const button=event.target.closest('[data-line]');if(button)choose(Number(button.dataset.line))};
  box.oncancel=event=>{event.preventDefault();closeTap()};
  box.onkeydown=event=>{
    if(event.metaKey||event.ctrlKey||event.altKey||event.target.closest('select'))return;
    const act={Space:()=>audio.paused?playTap():hit(),KeyK:playTap,Backspace:back}[event.code];
    if(act){event.preventDefault();event.stopPropagation();if(!event.repeat)act()}
  };
  // A pressed Space would also click the button that has the focus.
  box.onkeyup=event=>{if(event.code==='Space'&&!event.target.closest('select'))event.preventDefault()};
  tap.timer=setInterval(clock,60);draw(true);el('tap-hit').focus();
}
// The tools work on the line that was tapped last, or on the one that was clicked.
const chosen=()=>tap.lines[tap.picked??tap.next-1];
function playTap(){const {audio}=tap;if(audio.paused)audio.play().catch(()=>{});else audio.pause()}
function hit(){
  const {lines,audio}=tap;if(tap.next>=lines.length)return;
  if(audio.paused&&!audio.currentTime){playTap();return}
  const line=lines[tap.next];line.time=Math.round(audio.currentTime*100)/100;line.unsure=false;tap.next++;tap.picked=null;tap.changed=true;draw(true);
}
function back(){
  if(!tap.next)return;tap.next--;tap.picked=null;
  const before=tap.lines.slice(0,tap.next).findLast(line=>line.time!==null);
  tap.audio.currentTime=Math.max(0,(tap.lines[tap.next].time??before?.time??0)-2);draw(true);
}
function choose(index){
  tap.next=tap.picked=index;const time=tap.lines[index].time??tap.lines.slice(0,index).findLast(line=>line.time!==null)?.time;
  if(time!==undefined&&time!==null)tap.audio.currentTime=Math.max(0,time-2);draw();
}
function draw(follow=false){
  const {lines,box}=tap;let latest=-1,bad=0,timed=0;
  box.querySelectorAll('[data-line]').forEach((button,i)=>{
    const {time,unsure}=lines[i],wrong=time!==null&&time<latest;if(time!==null){timed++;latest=Math.max(latest,time)}if(unsure||wrong)bad++;
    button.querySelector('time').textContent=time===null?'–':stamp(time);button.querySelector('small').textContent=wrong?'Before the line above':unsure?'Check':'';
    button.classList.toggle('up-next',i===tap.next);
  });
  el('tap-count').innerHTML=`${timed} of ${lines.length} timed${bad?` · <b>${bad} to check</b>`:''}`;
  const line=chosen(),done=tap.next>=lines.length;
  el('tap-hit').disabled=done;el('tap-hit').textContent=done?'All lines have a time':'Line starts now';
  box.querySelectorAll('[data-move]').forEach(button=>button.disabled=!line||line.time===null);el('tap-right').disabled=!line?.unsure;
  if(follow)box.querySelector(`[data-line="${Math.min(tap.next,lines.length-1)}"]`)?.scrollIntoView({block:'center',behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'});
  clock();
}
function clock(){
  if(!tap)return;const {audio,lines,box}=tap,time=audio.currentTime;
  el('tap-now').textContent=fmt(time)+' / '+fmt(audio.duration);if(audio.duration&&document.activeElement!==el('tap-seek'))el('tap-seek').value=String(time/audio.duration*1000);
  let now=-1,best=-1;lines.forEach((line,i)=>{if(line.time!==null&&line.time<=time+.01&&line.time>=best){best=line.time;now=i}});
  if(now!==tap.now){tap.now=now;box.querySelectorAll('.sung').forEach(item=>item.classList.remove('sung'));box.querySelector(`[data-line="${now}"]`)?.classList.add('sung')}
}
function endTap(){clearInterval(tap.timer);tap.audio.pause();tap.audio.removeAttribute('src');const {box}=tap;tap=null;box.close()}
function closeTap(){if(!tap.changed||confirm('Close without saving the new times?'))endTap()}
async function saveTap(){
  const {lines,project}=tap,button=el('tap-save');if(project!==currentProject){endTap();return}
  button.disabled=true;
  const kept=await replace(toText(lines),{unsure:lines.filter(line=>line.unsure&&line.time!==null).map(line=>Math.round(line.time*100)/100)});
  if(!tap)return;
  if(!kept){button.disabled=false;el('tap-count').textContent='Not saved. '+el('lyrics-message').textContent;return}
  endTap();const left=lines.filter(line=>line.time===null).length;
  say(left?`Saved. ${plural(left,'line')} still ${left===1?'has':'have'} no time.`:'Saved. All lines have a time.');
}

const ready=action=>()=>{if(!currentProject){say('Choose a project first.',true);return}action()};
el('lyrics-find-open').onclick=ready(openFind);el('lyrics-vocals-open').onclick=ready(openVocals);el('lyrics-tap-open').onclick=ready(openTap);el('lyrics-undo').onclick=undo;
el('lyrics-editor').addEventListener('paste',()=>setTimeout(pasted));
el('lyrics-editor').addEventListener('input',()=>say('Not saved yet'));
el('lyrics-editor').addEventListener('change',()=>{if(currentProject)saveLyrics()});
return{shown,opened};
})();
