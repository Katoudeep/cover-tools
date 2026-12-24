// "Manage songs": see what each song uses on disk, bring it up to date, or remove it.
const SongManager=(()=>{
let dialog=null,songs=[],song=null,busy=false;
const el=id=>document.getElementById('songs-'+id);
const size=bytes=>bytes>=1e9?(bytes/1e9).toFixed(1)+' GB':Math.max(bytes?1:0,Math.round(bytes/1e6))+' MB';
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
function page(title,note,body,buttons){
  dialog.innerHTML=`<h2 id="songs-title">${esc(title)}</h2><p id="songs-note" role="status">${note}</p>${body}<footer>${buttons}</footer>`;
}
const button=(id,text,kind='ghost',type='button')=>`<button class="btn ${kind}" type="${type}" id="songs-${id}">${text}</button>`;
async function list(note=''){
  song=null;page('Manage songs','Reading the songs…','',button('close','Close'));el('close').onclick=()=>dialog.close();
  try{const response=await fetch('/api/songs'),body=await response.json();if(!response.ok)throw new Error(body.error);songs=body}
  catch(error){el('note').textContent='The songs could not be read. '+error.message;return}
  const total=songs.reduce((sum,item)=>sum+item.size,0),old=songs.filter(item=>item.outdated).length;
  const summary=songs.length?`${songs.length} song${songs.length===1?'':'s'}, ${size(total)} on this computer.${old?` ${old} made with an older version.`:''}`:'There are no songs yet.';
  page('Manage songs',(note?esc(note)+' ':'')+summary,`<ul id="songs-list">${songs.map((item,i)=>`<li><div><strong>${esc(item.name)}</strong><small class="${item.outdated?'old':''}">${item.outdated?'Made with an older version':item.stems?'Stems separated':'No stems yet'}</small></div><span class="size">${size(item.size)}</span><div class="toolbar"><button class="btn secondary small" type="button" data-reload="${i}" aria-label="Reload ${esc(item.name)}">Reload</button><button class="btn ghost small" type="button" data-remove="${i}" aria-label="Remove ${esc(item.name)}">Remove</button></div></li>`).join('')}</ul>`,button('close','Close'));
  el('close').onclick=()=>dialog.close();
  dialog.querySelectorAll('[data-reload]').forEach(b=>b.onclick=()=>askReload(songs[b.dataset.reload]));
  dialog.querySelectorAll('[data-remove]').forEach(b=>b.onclick=()=>askRemove(songs[b.dataset.remove]));
}
function askReload(item){
  song=item;const own=item.own_work.join(', '),keep=item.stems;
  page(`Reload ${item.name}`,'The song keeps its name and folder.',`<form id="songs-form"><fieldset>
<label class="choice"><input type="radio" name="way" value="update" ${keep?'checked':''}><span>Update the analysis</span><small>Repeats volume, beat, key, chords, and the drum MIDI if there is one. ${keep?'Keeps your stems, so nothing has to be separated again.':'Keeps the downloaded audio.'}</small></label>
<label class="choice"><input type="radio" name="way" value="download" ${keep?'':'checked'}><span>Download again and replace the files</span><small>Replaces the audio, stems, drum MIDI, analysis, corrections, and export packages. You separate the stems again in UVR.</small></label>
<div class="field indent" id="songs-download"><label for="songs-url">YouTube URL</label><input id="songs-url" type="url" value="${esc(item.url||'')}" placeholder="https://youtube.com/watch?v=...">
${own?`<label class="choice" style="margin-top:14px"><input type="checkbox" id="songs-everything"><span>Also replace my own files</span><small>This song has: ${esc(own)}. They are kept unless you select this.</small></label>`:''}
<p>The old files go to the Trash after the download has finished. If it fails, nothing changes.</p></div></fieldset></form>`,button('back','Back')+button('go','Reload song',''));
  const update=()=>{el('download').hidden=way()!=='download'},way=()=>dialog.querySelector('[name=way]:checked').value;
  dialog.querySelectorAll('[name=way]').forEach(input=>input.onchange=update);update();
  el('back').onclick=()=>list();
  const go=()=>{
    const download=way()==='download',url=el('url').value.trim();
    if(download&&!url){el('note').textContent='Paste the YouTube link of this song.';el('note').className='warn';el('url').focus();return}
    run('reload',download?{url,everything:Boolean(el('everything')?.checked)}:{keep_stems:true},download?'Downloading and analyzing. This can take a few minutes.':'Analyzing. This can take a minute or more.');
  };
  el('go').onclick=go;el('form').onsubmit=event=>{event.preventDefault();go()};
}
function askRemove(item){
  song=item;const own=item.own_work.join(', ');
  page(`Remove ${item.name}?`,`This removes the whole song: audio, stems, MIDI, analysis, and packages. ${size(item.size)}.`,`<form id="songs-form"><fieldset>
${own?`<p class="warn">It includes your own files: ${esc(own)}.</p>`:''}${item.archives?`<p>${item.archives} ZIP archive${item.archives===1?' stays':'s stay'} in ReadyToArchive.</p>`:''}
<label class="choice"><input type="radio" name="how" value="trash" checked><span>Move to the Trash</span><small>You can still get it back. The space is free after you empty the Trash.</small></label>
<label class="choice"><input type="radio" name="how" value="permanent"><span>Delete permanently</span><small>Frees ${size(item.size)} now. This cannot be undone.</small></label></fieldset></form>`,button('back','Back')+button('go','Move to Trash','danger'));
  const permanent=()=>dialog.querySelector('[name=how]:checked').value==='permanent';
  dialog.querySelectorAll('[name=how]').forEach(input=>input.onchange=()=>{el('go').textContent=permanent()?'Delete permanently':'Move to Trash'});
  el('form').onsubmit=event=>event.preventDefault();el('back').onclick=()=>list();
  el('go').onclick=()=>run('remove',{permanent:permanent()},'Removing the song.');
}
async function run(action,params,text){
  if(busy)return;busy=true;const {name}=song,open=currentProject===name;
  dialog.querySelectorAll('button,input').forEach(control=>control.disabled=true);el('note').className='';el('note').textContent=text;
  let note='';
  try{
    // Closing the song first stops playback and keeps its old settings from being saved again.
    if(open)await selectProject('');
    const response=await fetch('/api/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,params:{name,...params}})}),started=await response.json();
    if(!response.ok)throw new Error(started.error);
    let job=started;while(['queued','running'].includes(job.status)){await wait(700);const all=await fetch('/api/jobs').then(r=>r.json()).catch(()=>null);if(all)job=all.find(item=>item.id===started.id)||{...job,status:'failed',output:''}}
    const warned=job.output.includes('WARNING:');
    note=job.status!=='succeeded'?`${name}: ${jobMessage(job)}`:warned?jobMessage(job):action==='remove'?`${name} was ${params.permanent?'deleted':'moved to the Trash'}.`:params.keep_stems?`${name} is up to date.`:`${name} was downloaded again. Check the beat, then separate the stems.`;
  }catch(error){note=`${name}: ${error.message}`}
  busy=false;await loadConfig(false);
  if(open&&!currentProject&&projects.includes(name)){$('#current-project').value=name;await selectProject(name)}else if(!currentProject)renderNoProject();
  loadJobs();await list(note);
}
function open(){
  if(!dialog){dialog=document.createElement('dialog');dialog.id='songs';dialog.setAttribute('aria-labelledby','songs-title');document.body.append(dialog);dialog.oncancel=event=>{if(busy)event.preventDefault()}}
  dialog.showModal();if(!busy)list();
}
document.getElementById('manage-songs').onclick=open;
return{open};
})();
