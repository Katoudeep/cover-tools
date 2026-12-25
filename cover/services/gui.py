from __future__ import annotations

import hashlib
import json
import mimetypes
import subprocess
import sys
import threading
import uuid
import webbrowser
from dataclasses import dataclass, field
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlparse

from cover.services.audio_pipeline import analyze_project_source
from cover.services import chord_correction, count_in
from cover.services.beat_grid import apply_correction, correction_path, load_correction, save_correction
from cover.services.config import get_workspace_paths
from cover.services.gui_page import INDEX_HTML as PROJECT_GUI_HTML
from cover.services.ideas import IdeaConflict, idea_request, ideas_root, list_ideas, load_idea
from cover.services.loudness import volume_match
from cover.services.lyric_timing import LANGUAGES, MODELS, line_up, timing_status
from cover.services.lyrics import clean_lyrics, load_lyrics, save_lyrics
from cover.services.lyrics_search import search_lyrics
from cover.services.song_files import describe_songs, song_folder, valid_youtube_url
from cover.services.song_analysis import (
    analyze_project,
    load_analysis,
    load_detected_analysis,
    mix_audio,
)


INDEX_HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Cover Tools</title>
  <style>
    :root{--ink:#18211b;--muted:#667068;--paper:#f3f0e8;--card:#fffdf7;--line:#d8d4c9;--green:#225f46;--green2:#174432;--amber:#d9982b;--red:#a43a32;--shadow:0 20px 50px rgba(36,43,37,.12)}
    *{box-sizing:border-box} body{margin:0;color:var(--ink);background:radial-gradient(circle at 12% 0,#fff8df 0,transparent 30%),linear-gradient(135deg,#e9efe8,#f4efe7 60%,#e8e4da);font:15px/1.5 ui-sans-serif,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;min-height:100vh}
    .shell{max-width:1180px;margin:auto;padding:38px 24px 60px}.hero{display:flex;justify-content:space-between;align-items:end;gap:24px;margin-bottom:24px}.eyebrow{font-size:12px;letter-spacing:.18em;text-transform:uppercase;color:var(--green);font-weight:800}.hero h1{font:700 clamp(38px,6vw,70px)/.92 Georgia,serif;margin:8px 0}.hero p{color:var(--muted);max-width:600px;margin:0}.status{display:flex;align-items:center;gap:8px;background:#e1eee5;color:var(--green2);padding:9px 13px;border-radius:999px;font-weight:700;white-space:nowrap}.dot{width:9px;height:9px;background:#36a168;border-radius:50%;box-shadow:0 0 0 4px #c8e5d2}
    .grid{display:grid;grid-template-columns:1.15fr .85fr;gap:22px}.panel{background:rgba(255,253,247,.9);border:1px solid rgba(216,212,201,.9);border-radius:22px;box-shadow:var(--shadow);overflow:hidden}.panel-head{padding:22px 24px 14px;border-bottom:1px solid var(--line)}.panel-head h2{font:700 24px Georgia,serif;margin:0}.panel-head p{color:var(--muted);margin:4px 0 0}.tabs{display:flex;gap:7px;padding:16px 20px 0;overflow:auto}.tab{border:1px solid var(--line);background:transparent;padding:9px 13px;border-radius:999px;color:var(--muted);font-weight:700;cursor:pointer}.tab.active{background:var(--ink);color:white;border-color:var(--ink)}.form{display:none;padding:22px 24px 26px}.form.active{display:block}.field{margin-bottom:15px}.row{display:grid;grid-template-columns:1fr 1fr;gap:14px}label{display:block;font-size:12px;font-weight:800;letter-spacing:.04em;margin-bottom:6px}input,select{width:100%;border:1px solid var(--line);background:white;border-radius:11px;padding:12px 13px;font:inherit;outline:none}input:focus,select:focus{border-color:var(--green);box-shadow:0 0 0 3px rgba(34,95,70,.12)}.check{display:flex;align-items:center;gap:9px;margin:4px 0 18px}.check input{width:auto}.btn{border:0;background:var(--green);color:white;padding:12px 17px;border-radius:11px;font-weight:800;cursor:pointer}.btn:hover{background:var(--green2)}.btn.secondary{background:var(--ink)}.btn.danger{background:var(--red)}.hint{font-size:12px;color:var(--muted);margin:10px 0 0}.jobs{padding:16px;max-height:650px;overflow:auto}.empty{color:var(--muted);padding:40px 20px;text-align:center}.job{border:1px solid var(--line);border-radius:15px;margin-bottom:12px;background:white;overflow:hidden}.job-top{display:flex;justify-content:space-between;gap:12px;padding:13px 14px}.job-title{font-weight:800}.badge{font-size:11px;text-transform:uppercase;letter-spacing:.08em;font-weight:900;padding:4px 8px;border-radius:99px;background:#eee}.badge.running{background:#fff0cb;color:#845900}.badge.succeeded{background:#daf0e1;color:#276143}.badge.failed{background:#f7d9d5;color:#8b2d27}.log{margin:0;background:#202721;color:#dfe9df;padding:13px 14px;max-height:240px;overflow:auto;white-space:pre-wrap;font:12px/1.45 ui-monospace,SFMono-Regular,Menlo,monospace}.toolbar{display:flex;gap:9px;padding:0 16px 16px}.small{font-size:12px;padding:8px 11px}.project-list{font-size:12px;color:var(--muted);margin-top:6px}.listen-section{margin-top:18px;border-top:1px solid var(--line);padding-top:16px}.listen-section h3{font:700 18px Georgia,serif;margin:0 0 10px}.native-audio{width:100%}.transport{display:flex;align-items:center;gap:10px;margin:12px 0}.transport input{padding:0}.time{font:12px ui-monospace,monospace;color:var(--muted);min-width:74px}.channel{display:grid;grid-template-columns:minmax(90px,1fr) auto 110px;gap:10px;align-items:center;padding:10px 0;border-bottom:1px solid var(--line)}.channel strong{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.mute{background:#e8e6df;color:var(--ink);padding:7px 10px}.mute.on{background:var(--red);color:white}.media-note{padding:12px;border-radius:10px;background:#eef2ec;color:var(--muted)}@media(max-width:850px){.grid{grid-template-columns:1fr}.hero{align-items:start;flex-direction:column}.row{grid-template-columns:1fr}.channel{grid-template-columns:1fr auto}.channel input{grid-column:1/-1}}
  </style>
</head>
<body><main class="shell">
  <header class="hero"><div><div class="eyebrow">Local production workspace</div><h1>Cover Tools</h1><p>Download source audio, prepare stem separation, transcribe drums, and archive a finished cover—all from one private control panel.</p></div><div class="status"><span class="dot"></span>Running locally</div></header>
  <section class="grid"><div class="panel"><div class="panel-head"><h2>Start a workflow</h2><p>Commands run exactly as they do in the terminal.</p></div>
    <nav class="tabs"><button class="tab active" data-tab="new">New song</button><button class="tab" data-tab="listen">Listen</button><button class="tab" data-tab="uvr">UVR stems</button><button class="tab" data-tab="drums">Drum MIDI</button><button class="tab" data-tab="finish">Archive</button><button class="tab" data-tab="doctor">Doctor</button></nav>
    <form class="form active" id="new"><div class="field"><label>PROJECT NAME</label><input name="name" required placeholder="e.g. everlong"></div><div class="field"><label>YOUTUBE URL</label><input name="url" type="url" required placeholder="https://www.youtube.com/watch?v=..."></div><button class="btn">Download & create project</button><p class="hint">Downloads the highest-quality available audio and creates the standard project folders.</p></form>
    <section class="form" id="listen"><div class="field"><label>PROJECT</label><select id="listen-project"><option value="">Choose a project</option></select></div><button class="btn" id="load-media" type="button">Load audio & MIDI</button><div id="media-workspace"><p class="media-note">Choose a project to load its source audio, separated stems, and drum MIDI.</p></div></section>
    <form class="form" id="uvr"><div class="field"><label>PROJECT NAME</label><input name="name" required list="projects" placeholder="Choose an active project"></div><button class="btn">Prepare UVR</button><p class="hint">Uses the short master when available, otherwise the downloaded source WAV; then opens Ultimate Vocal Remover.</p></form>
    <form class="form" id="drums"><div class="field"><label>PROJECT NAME</label><input name="name" list="projects" placeholder="Project mode"></div><div class="field"><label>OR EXISTING DRUM STEM</label><input name="input" placeholder="/absolute/path/to/Drums.wav"></div><div class="row"><div class="field"><label>BPM (OPTIONAL)</label><input name="bpm" type="number" min="1" step="0.01" placeholder="120"></div><div class="field"><label>THRESHOLDS (OPTIONAL)</label><input name="thresholds" placeholder=".22,.24,.32,.22,.30"></div></div><label class="check"><input name="force" type="checkbox"> Replace existing MIDI output</label><button class="btn">Generate drum MIDI</button><p class="hint">Writes five-class General MIDI and analysis metadata without changing the source stem.</p></form>
    <form class="form" id="finish"><div class="field"><label>PROJECT NAME</label><input name="name" required list="projects" placeholder="Choose an active project"></div><label class="check"><input name="delete_active" type="checkbox"> Delete active project after ZIP is created</label><button class="btn danger">Create archive</button><p class="hint">Deletion is optional. Leave it unchecked until the ZIP has been verified.</p></form>
    <form class="form" id="doctor"><p>Check required tools, local workspace paths, archive availability, and the optional ADTOF worker.</p><button class="btn secondary">Run diagnostics</button></form>
    <datalist id="projects"></datalist>
  </div><aside class="panel"><div class="panel-head"><h2>Activity</h2><p>Live output from background tasks.</p></div><div class="jobs" id="jobs"><div class="empty">No jobs yet. Start a workflow to see its progress here.</div></div><div class="toolbar"><button class="btn secondary small" id="refresh" type="button">Refresh</button><button class="btn secondary small" id="clear" type="button">Clear finished</button></div></aside></section>
</main><script>
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)]; let jobs=[];
$$('.tab').forEach(b=>b.onclick=()=>{$$('.tab,.form').forEach(x=>x.classList.remove('active'));b.classList.add('active');$('#'+b.dataset.tab).classList.add('active')});
function formData(form){const d=Object.fromEntries(new FormData(form));form.querySelectorAll('input[type=checkbox]').forEach(x=>d[x.name]=x.checked);return d}
$$('form').forEach(f=>f.onsubmit=async e=>{e.preventDefault();const p=formData(f);if(f.id==='finish'&&p.delete_active&&!confirm('Delete the active project after creating the ZIP? This cannot be undone from Cover Tools.'))return;const res=await fetch('/api/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:f.id,params:p})});const body=await res.json();if(!res.ok){alert(body.error||'Unable to start job');return}await loadJobs()});
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
async function loadJobs(){const r=await fetch('/api/jobs');jobs=await r.json();renderJobs()}
function renderJobs(){const box=$('#jobs');if(!jobs.length){box.innerHTML='<div class="empty">No jobs yet. Start a workflow to see its progress here.</div>';return}box.innerHTML=jobs.map(j=>`<article class="job"><div class="job-top"><div><div class="job-title">${esc(j.action_label)}</div><small>${esc(j.started_at||'Queued')}</small></div><span class="badge ${j.status}">${esc(j.status)}</span></div><pre class="log">${esc(j.output||'Waiting…')}</pre></article>`).join('')}
async function loadConfig(){const r=await fetch('/api/config');const c=await r.json();$('#projects').innerHTML=c.projects.map(p=>`<option value="${esc(p)}">`).join('');$('#listen-project').innerHTML='<option value="">Choose a project</option>'+c.projects.map(p=>`<option value="${esc(p)}">${esc(p)}</option>`).join('')}
let stemAudios=[],midiContext=null;
function fmt(t){if(!isFinite(t))return'0:00';return Math.floor(t/60)+':'+String(Math.floor(t%60)).padStart(2,'0')}
function renderMedia(m){const source=m.source[0];let h='';if(source)h+=`<div class="listen-section"><h3>Downloaded song</h3><audio class="native-audio" controls preload="metadata" src="${source.url}"></audio><p class="hint">${esc(source.name)}</p></div>`;else h+='<p class="media-note">No downloaded source audio found.</p>';
  h+='<div class="listen-section"><h3>Stem mixer</h3>';if(m.stems.length){h+=`<div class="transport"><button class="btn small" id="stems-play" type="button">Play all</button><span class="time" id="stems-time">0:00</span><input id="stems-seek" type="range" min="0" max="1000" value="0"></div><div id="channels">`+m.stems.map((s,i)=>`<div class="channel"><strong title="${esc(s.name)}">${esc(s.name)}</strong><button class="btn mute" data-mute="${i}" type="button">Mute</button><input data-volume="${i}" type="range" min="0" max="1" step="0.01" value="1"><audio data-stem="${i}" preload="metadata" src="${s.url}"></audio></div>`).join('')+'</div>'}else h+='<p class="media-note">No audio stems found in 03_Stems yet.</p>';h+='</div>';
  h+='<div class="listen-section"><h3>MIDI drum preview</h3>';if(m.midi.length)h+=`<select id="midi-file">${m.midi.map(x=>`<option value="${x.url}">${esc(x.name)}</option>`).join('')}</select><div class="transport"><button class="btn" id="midi-play" type="button">Play local drum kit</button><button class="btn secondary" id="midi-stop" type="button">Stop</button></div><p class="hint">Built-in synthesized kick, snare, hi-hat, tom, and cymbal sounds. The MIDI stays on this computer.</p>`;else h+='<p class="media-note">No MIDI file found below 03_Stems.</p>';h+='</div>';$('#media-workspace').innerHTML=h;wireMedia()}
function wireMedia(){stemAudios=$$('[data-stem]');const play=$('#stems-play');if(play){play.onclick=async()=>{if(stemAudios.some(a=>!a.paused)){stemAudios.forEach(a=>a.pause());play.textContent='Play all'}else{const t=Math.min(...stemAudios.map(a=>a.currentTime||0));stemAudios.forEach(a=>a.currentTime=t);await Promise.allSettled(stemAudios.map(a=>a.play()));play.textContent='Pause'}};const seek=$('#stems-seek'),clock=$('#stems-time');stemAudios[0].ontimeupdate=()=>{const a=stemAudios[0];clock.textContent=fmt(a.currentTime);if(a.duration)seek.value=String(a.currentTime/a.duration*1000);stemAudios.slice(1).forEach(x=>{if(Math.abs(x.currentTime-a.currentTime)>.08)x.currentTime=a.currentTime})};seek.oninput=()=>{const d=stemAudios[0].duration;if(d)stemAudios.forEach(a=>a.currentTime=Number(seek.value)/1000*d)}}$$('[data-mute]').forEach(b=>b.onclick=()=>{const a=stemAudios[Number(b.dataset.mute)];a.muted=!a.muted;b.classList.toggle('on',a.muted);b.textContent=a.muted?'Muted':'Mute'});$$('[data-volume]').forEach(v=>v.oninput=()=>stemAudios[Number(v.dataset.volume)].volume=Number(v.value));if($('#midi-play'))$('#midi-play').onclick=playMidi;if($('#midi-stop'))$('#midi-stop').onclick=stopMidi}
function readVar(d,p){let v=0,b;do{b=d.getUint8(p.i++);v=(v<<7)|(b&127)}while(b&128);return v}
function parseMidi(buf){const d=new DataView(buf),tracks=d.getUint16(10),division=d.getUint16(12),notes=[],tempos=[{tick:0,us:500000}];let off=14;for(let tr=0;tr<tracks;tr++){off+=4;const end=off+4+d.getUint32(off);off+=4;let tick=0,status=0;while(off<end){const p={i:off};tick+=readVar(d,p);off=p.i;let b=d.getUint8(off++);if(b<128)off--;else status=b;if(status===255){const type=d.getUint8(off++),q={i:off},len=readVar(d,q);off=q.i;if(type===81&&len===3)tempos.push({tick,us:(d.getUint8(off)<<16)|(d.getUint8(off+1)<<8)|d.getUint8(off+2)});off+=len;continue}if(status===240||status===247){const q={i:off},len=readVar(d,q);off=q.i+len;continue}const kind=status&240,ch=status&15,n=d.getUint8(off++);let vel=0;if(kind!==192&&kind!==208)vel=d.getUint8(off++);if(kind===144&&vel>0&&ch===9)notes.push({tick,n,vel})}}tempos.sort((a,b)=>a.tick-b.tick);function sec(t){let s=0,last=0,us=500000;for(const x of tempos){if(x.tick>t)break;s+=(x.tick-last)*us/division/1e6;last=x.tick;us=x.us}return s+(t-last)*us/division/1e6}return notes.map(x=>({...x,time:sec(x.tick)}))}
function noise(ctx,at,dur,gain,hp){const len=Math.ceil(ctx.sampleRate*dur),buf=ctx.createBuffer(1,len,ctx.sampleRate),a=buf.getChannelData(0);for(let i=0;i<len;i++)a[i]=Math.random()*2-1;const src=ctx.createBufferSource(),f=ctx.createBiquadFilter(),g=ctx.createGain();src.buffer=buf;f.type='highpass';f.frequency.value=hp;g.gain.setValueAtTime(gain,at);g.gain.exponentialRampToValueAtTime(.001,at+dur);src.connect(f).connect(g).connect(ctx.destination);src.start(at)}
function tone(ctx,at,freq,dur,gain){const o=ctx.createOscillator(),g=ctx.createGain();o.frequency.setValueAtTime(freq,at);o.frequency.exponentialRampToValueAtTime(Math.max(35,freq*.55),at+dur);g.gain.setValueAtTime(gain,at);g.gain.exponentialRampToValueAtTime(.001,at+dur);o.connect(g).connect(ctx.destination);o.start(at);o.stop(at+dur)}
function hit(ctx,at,n,v){const g=.12+.5*v/127;if(n===36||n===35)tone(ctx,at,120,.22,g);else if(n===38||n===40){noise(ctx,at,.16,g,900);tone(ctx,at,190,.1,g*.35)}else if(n===42||n===44||n===46)noise(ctx,at,n===46?.32:.07,g*.35,5500);else if([41,43,45,47,48,50].includes(n))tone(ctx,at,220-(n-41)*12,.3,g*.7);else noise(ctx,at,.7,g*.4,2800)}
async function playMidi(){stopMidi();const url=$('#midi-file').value,buf=await(await fetch(url)).arrayBuffer(),events=parseMidi(buf);midiContext=new AudioContext();const start=midiContext.currentTime+.08;events.forEach(e=>hit(midiContext,start+e.time,e.n,e.vel))}
function stopMidi(){if(midiContext){midiContext.close();midiContext=null}}
$('#load-media').onclick=async()=>{const p=$('#listen-project').value;if(!p)return;stopMidi();stemAudios.forEach(a=>a.pause());const r=await fetch('/api/media-list?project='+encodeURIComponent(p));const m=await r.json();if(!r.ok){alert(m.error);return}renderMedia(m)};
$('#refresh').onclick=loadJobs;$('#clear').onclick=async()=>{await fetch('/api/jobs/finished',{method:'DELETE'});loadJobs()};loadConfig();loadJobs();setInterval(loadJobs,1800);
</script></body></html>"""


@dataclass
class Job:
    id: str
    action: str
    action_label: str
    command: list[str]
    status: str = "queued"
    output: str = ""
    started_at: str | None = None
    finished_at: str | None = None
    return_code: int | None = None
    project: str = ""
    _process: subprocess.Popen[str] | None = field(default=None, repr=False)

    def public(self) -> dict[str, Any]:
        return {key: value for key, value in vars(self).items() if not key.startswith("_")}


class JobManager:
    def __init__(self) -> None:
        self._jobs: list[Job] = []
        self._lock = threading.Lock()

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            return [job.public() for job in reversed(self._jobs)]

    def start(self, action: str, params: dict[str, Any]) -> Job:
        command, label = build_command(action, params)
        project = str(params.get("name", "")).strip()
        job = Job(id=uuid.uuid4().hex, action=action, action_label=label, command=command, project=project)
        with self._lock:
            # Files must not be replaced or removed while something else works on them.
            for other in self._jobs:
                if project and other.project == project and other.status in {"queued", "running"} and (
                    {action, other.action} & {"reload", "remove"}
                ):
                    raise ValueError(f"Wait until “{other.action_label}” has finished.")
            self._jobs.append(job)
        threading.Thread(target=self._run, args=(job,), daemon=True).start()
        return job

    def clear_finished(self) -> None:
        with self._lock:
            self._jobs = [job for job in self._jobs if job.status in {"queued", "running"}]

    def _run(self, job: Job) -> None:
        with self._lock:
            job.status = "running"
            job.started_at = datetime.now(timezone.utc).isoformat()
        try:
            process = subprocess.Popen(
                job.command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            job._process = process
            assert process.stdout is not None
            for line in process.stdout:
                with self._lock:
                    job.output += line
            code = process.wait()
            with self._lock:
                job.return_code = code
                job.status = "succeeded" if code == 0 else "failed"
        except Exception as exc:
            with self._lock:
                job.output += f"\nUnable to run command: {exc}\n"
                job.status = "failed"
                job.return_code = -1
        finally:
            with self._lock:
                job.finished_at = datetime.now(timezone.utc).isoformat()
                job._process = None


def _required_text(params: dict[str, Any], name: str) -> str:
    value = str(params.get(name, "")).strip()
    if not value:
        raise ValueError(f"{name.replace('_', ' ').title()} is required.")
    return value


def build_command(action: str, params: dict[str, Any]) -> tuple[list[str], str]:
    base = [sys.executable, "-m", "cover"]
    if action == "new":
        name, url = _required_text(params, "name"), _required_text(params, "url")
        valid_youtube_url(url)
        return base + ["new", "--name", name, "--url", url], f"Create {name}"
    if action == "reload":
        name = _required_text(params, "name")
        song_folder(get_workspace_paths()["active"], name)
        command = base + ["reload", "--name", name, "--yes"]
        if params.get("keep_stems") is True:
            return command + ["--keep-stems"], f"Update analysis · {name}"
        command += ["--url", valid_youtube_url(_required_text(params, "url"))]
        if params.get("everything") is True:
            command.append("--everything")
        return command, f"Download again · {name}"
    if action == "remove":
        name = _required_text(params, "name")
        song_folder(get_workspace_paths()["active"], name)
        command = base + ["remove", "--name", name, "--yes"]
        if params.get("permanent") is True:
            command.append("--permanent")
        return command, f"Remove {name}"
    if action == "uvr":
        name = _required_text(params, "name")
        return base + ["uvr", "--name", name], f"Prepare UVR · {name}"
    if action == "analyze-audio":
        name = _required_text(params, "name")
        command = base + ["analyze", "--name", name]
        if params.get("force") is True:
            command.append("--force")
        return command, f"Analyze source · {name}"
    if action == "validate-audio":
        name = _required_text(params, "name")
        command = base + ["validate", "--name", name]
        if params.get("force") is True:
            command.append("--force")
        return command, f"Validate stems · {name}"
    if action == "prepare-recording":
        name = _required_text(params, "name")
        rate = str(params.get("sample_rate", "48000")).strip()
        if rate not in {"44100", "48000", "88200", "96000"}:
            raise ValueError("Unsupported recording sample rate.")
        command = base + ["prepare", "--name", name, "--profile", "recording", "--sample-rate", rate]
        command.append("--instrumental" if params.get("instrumental") is True else "--no-instrumental")
        command.append("--match-volume" if params.get("match_volume") is True else "--no-match-volume")
        if params.get("force") is True:
            command.append("--force")
        return command, f"Recording package · {name}"
    if action == "prepare-live":
        name = _required_text(params, "name")
        rate = str(params.get("sample_rate", "48000")).strip()
        bpm = str(params.get("bpm", "120")).strip()
        meter = str(params.get("meter", "4/4")).strip()
        count_in = str(params.get("count_in", "2")).strip()
        if rate not in {"44100", "48000", "88200", "96000"}:
            raise ValueError("Unsupported live sample rate.")
        try:
            if not 30 <= float(bpm) <= 300:
                raise ValueError
        except ValueError as exc:
            raise ValueError("Live BPM must be between 30 and 300.") from exc
        if meter not in {"2/4", "3/4", "4/4", "5/4", "6/8", "7/8"} or count_in not in {"0", "1", "2", "4"}:
            raise ValueError("Unsupported meter or count-in.")
        command = base + ["prepare", "--name", name, "--profile", "live", "--sample-rate", rate,
                          "--bpm", bpm, "--meter", meter, "--count-in", count_in]
        command.append("--vocals" if params.get("vocals") is True else "--no-vocals")
        command.append("--guitars" if params.get("guitars") is True else "--no-guitars")
        command.append("--match-volume" if params.get("match_volume") is True else "--no-match-volume")
        return command, f"Live package · {name}"
    if action == "drums":
        name = str(params.get("name", "")).strip()
        input_audio = str(params.get("input", "")).strip()
        if not name and not input_audio:
            raise ValueError("Project name or existing drum stem is required.")
        command = base + ["drums"]
        if name:
            command += ["--name", name]
        if input_audio:
            command += ["--input", input_audio]
        bpm = str(params.get("bpm", "")).strip()
        thresholds = str(params.get("thresholds", "")).strip()
        if bpm:
            command += ["--bpm", bpm]
        if thresholds:
            command += ["--thresholds", thresholds]
        if params.get("force") is True:
            command.append("--force")
        return command, f"Transcribe drums · {name or Path(input_audio).name}"
    if action == "finish":
        name = _required_text(params, "name")
        command = base + ["finish", "--name", name]
        if params.get("delete_active") is True:
            command.append("--delete-active")
        return command, f"Archive {name}"
    if action == "lyrics":
        name = _required_text(params, "name")
        song_folder(get_workspace_paths()["active"], name)
        language, model = str(params.get("language", "")), str(params.get("model", "medium"))
        if language not in LANGUAGES or model not in MODELS:
            raise ValueError("Unknown language or model.")
        return base + ["lyrics", "--name", name, "--language", language, "--model", model], f"Time the lyrics · {name}"
    if action == "sounds":
        return base + ["sounds"], "Download instrument sounds"
    if action == "doctor":
        return base + ["doctor"], "Environment diagnostics"
    raise ValueError("Unknown action.")


JOBS = JobManager()

STATIC_ROOT = Path(__file__).resolve().parents[1] / "static"
STATIC_FILES = {
    "band_sounds.js", "beats.css", "beats.js", "chord_library.js", "chords.css", "chords.js", "improvise.css",
    "improvise.js", "improvise_theory.js", "lyrics.css", "lyrics.js", "songs.css", "songs.js", "write.css", "write.js",
    "sounds/bass.json", "sounds/drums.json", "sounds/guitar.json", "sounds/piano.json",
}
AUDIO_SUFFIXES = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".aif", ".aiff", ".ogg"}
SESSION_FILE = "coverforge.session.json"
VOLUME_LOCK = threading.Lock()


def _project_folder(project: str) -> Path:
    if not project or Path(project).name != project:
        raise ValueError("Invalid project name.")
    active = get_workspace_paths()["active"].resolve()
    folder = (active / project).resolve()
    if folder.parent != active or not folder.is_dir():
        raise ValueError("Project not found.")
    return folder


def project_media(project: str) -> dict[str, Any]:
    folder = _project_folder(project)

    def entries(paths: list[Path]) -> list[dict[str, str]]:
        result = []
        for path in sorted(paths):
            relative = path.relative_to(folder).as_posix()
            result.append(
                {
                    "name": path.name,
                    "path": relative,
                    "url": f"/api/media?project={quote(project)}&path={quote(relative)}",
                }
            )
        return result

    source_dir = folder / "01_Source_Audio"
    stems_dir = folder / "03_Stems"
    sources = [path for path in source_dir.rglob("*") if path.is_file() and path.suffix.lower() in AUDIO_SUFFIXES] if source_dir.exists() else []
    stems = [
        path
        for path in stems_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in AUDIO_SUFFIXES and "MIDI" not in path.parts
    ] if stems_dir.exists() else []
    midi = [path for path in stems_dir.rglob("*.mid") if path.is_file()] if stems_dir.exists() else []
    midi += [path for path in stems_dir.rglob("*.midi") if path.is_file()] if stems_dir.exists() else []
    tracked = sources + stems + midi
    metadata = folder / "04_DAW_Project" / "song.analysis.json"
    if metadata.is_file():
        tracked.append(metadata)
    if correction_path(folder).is_file():
        tracked.append(correction_path(folder))
    if chord_correction.correction_path(folder).is_file():
        tracked.append(chord_correction.correction_path(folder))
    if count_in.count_in_path(folder).is_file():
        tracked.append(count_in.count_in_path(folder))
    mix = mix_audio(folder)
    recording_manifests = sorted(
        (folder / "06_Exports" / "Recording").glob("*/manifest.json"),
        key=lambda path: path.stat().st_mtime_ns,
    )
    live_manifests = sorted(
        (folder / "06_Exports" / "Live").glob("*/manifest.json"),
        key=lambda path: path.stat().st_mtime_ns,
    )
    pipeline_paths = {
        "source_analysis": folder / "04_DAW_Project" / "Analysis" / "source.analysis.json",
        "stem_validation": folder / "04_DAW_Project" / "Analysis" / "stems.validation.json",
        "recording_manifest": recording_manifests[-1] if recording_manifests else folder / "06_Exports" / "Recording" / "logic-48k-24bit" / "manifest.json",
        "live_manifest": live_manifests[-1] if live_manifests else folder / "06_Exports" / "Live" / "logic-live-48k" / "manifest.json",
    }
    tracked.extend(path for path in pipeline_paths.values() if path.is_file())
    pipeline: dict[str, Any] = {}
    for name, path in pipeline_paths.items():
        if path.is_file():
            try:
                pipeline[name] = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                pipeline[name] = {"error": "Metadata could not be read."}
    fingerprint = "\n".join(
        f"{path.relative_to(folder).as_posix()}:{path.stat().st_size}:{path.stat().st_mtime_ns}"
        for path in sorted(set(tracked))
    )
    return {
        "source": entries(sources),
        "mix": entries([mix])[0] if mix else None,
        "beat_correction": load_correction(folder),
        "chord_correction": chord_correction.load_correction(folder),
        "stems": entries(stems),
        "midi": entries(midi),
        "analysis": load_analysis(folder),
        "pipeline": pipeline,
        "revision": hashlib.sha256(fingerprint.encode("utf-8")).hexdigest(),
    }


def latest_recording_package(project: str) -> Path:
    folder = _project_folder(project)
    manifests = sorted(
        (folder / "06_Exports" / "Recording").glob("*/manifest.json"),
        key=lambda path: path.stat().st_mtime_ns,
        reverse=True,
    )
    if not manifests:
        raise ValueError("No Cover Recording package has been created yet.")
    package = manifests[0].parent.resolve()
    if folder not in package.parents or not package.is_dir():
        raise ValueError("Recording package is unavailable.")
    return package


def project_beat(project: str, correction: Any, save: bool, count_ins: Any = None) -> dict[str, Any]:
    """The song's beat with a correction and count-ins applied, for a preview or to keep.

    Without `count_ins`, the saved ones are used and stay as they are.
    """
    folder = _project_folder(project)
    detected = load_detected_analysis(folder)
    if detected is None:
        raise ValueError("Analyze the song first.")
    corrected = apply_correction(detected, correction)
    corrected = count_in.apply_count_ins(corrected, count_in.load_count_ins(folder) if count_ins is None else count_ins)
    if save:
        save_correction(folder, correction)
        if count_ins is not None:
            count_in.save_count_ins(folder, count_ins)
    return corrected


def project_chords(project: str, correction: Any) -> dict[str, Any]:
    """Keeps the user's chords and key, and returns the analysis that includes them."""
    folder = _project_folder(project)
    if load_detected_analysis(folder) is None:
        raise ValueError("Analyze the song first.")
    chord_correction.save_correction(folder, correction)
    return load_analysis(folder) or {}


def project_volume(project: str) -> dict[str, Any]:
    """The playback gain that matches this song with the others. Never above 0 dB."""
    folder = _project_folder(project)
    # One at a time: two pages opening the same song would write the same file.
    with VOLUME_LOCK:
        result = volume_match(analyze_project_source(folder)["loudness"])
    if result["gain_db"] is not None and result["gain_db"] > 0:
        result.update(gain_db=0.0, reaches_target=False)
    return result


def load_project_session(project: str) -> dict[str, Any]:
    path = _project_folder(project) / SESSION_FILE
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def save_project_session(project: str, settings: Any) -> dict[str, Any]:
    if not isinstance(settings, dict):
        raise ValueError("Session settings must be an object.")
    path = _project_folder(project) / SESSION_FILE
    path.write_text(json.dumps(settings, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return settings


def pitch_project_media(project: str, semitones: int) -> dict[str, Any]:
    if semitones < -12 or semitones > 12:
        raise ValueError("Pitch must be between -12 and +12 semitones.")
    media = project_media(project)
    if semitones == 0:
        return {"semitones": 0, "stems": media["stems"], "cached": True}
    folder = _project_folder(project)
    cache = folder / ".coverforge-cache" / f"pitch_{semitones:+d}"
    cache.mkdir(parents=True, exist_ok=True)
    factor = 2 ** (semitones / 12)
    rendered: list[dict[str, str]] = []
    for item in media["stems"]:
        source = folder / item["path"]
        identity = hashlib.sha1(item["path"].encode("utf-8")).hexdigest()[:10]
        destination = cache / f"{identity}_{source.stem}.wav"
        if not destination.is_file() or destination.stat().st_mtime_ns < source.stat().st_mtime_ns:
            probe = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "a:0",
                    "-show_entries",
                    "stream=sample_rate",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    str(source),
                ],
                capture_output=True,
                text=True,
            )
            if probe.returncode != 0:
                raise RuntimeError(probe.stderr.strip() or "FFprobe could not inspect the stem.")
            try:
                sample_rate = int(probe.stdout.strip())
            except ValueError as exc:
                raise RuntimeError("FFprobe returned an invalid sample rate.") from exc
            shifted_rate = round(sample_rate * factor)
            audio_filter = f"asetrate={shifted_rate},aresample={sample_rate},atempo={1 / factor:.10f}"
            temporary = destination.with_suffix(".partial.wav")
            completed = subprocess.run(
                [
                    "ffmpeg",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-i",
                    str(source),
                    "-vn",
                    "-af",
                    audio_filter,
                    "-c:a",
                    "pcm_s16le",
                    str(temporary),
                ],
                capture_output=True,
                text=True,
            )
            if completed.returncode != 0:
                temporary.unlink(missing_ok=True)
                raise RuntimeError(completed.stderr.strip() or "FFmpeg could not prepare the pitch preview.")
            temporary.replace(destination)
        relative = destination.relative_to(folder).as_posix()
        rendered.append(
            {
                "name": item["name"],
                "path": relative,
                "url": f"/api/media?project={quote(project)}&path={quote(relative)}",
            }
        )
    return {"semitones": semitones, "stems": rendered, "cached": True}


def resolve_project_media(project: str, relative_path: str) -> Path:
    folder = _project_folder(project)
    requested = (folder / relative_path).resolve()
    if folder not in requested.parents or not requested.is_file():
        raise ValueError("Media file not found.")
    allowed = AUDIO_SUFFIXES | {".mid", ".midi"}
    if requested.suffix.lower() not in allowed:
        raise ValueError("Unsupported media type.")
    return requested


class GuiHandler(BaseHTTPRequestHandler):
    server_version = "CoverTools/0.1"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _json(self, payload: Any, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path: Path) -> None:
        size = path.stat().st_size
        start, end = 0, size - 1
        range_header = self.headers.get("Range")
        status = HTTPStatus.OK
        if range_header and range_header.startswith("bytes="):
            try:
                first, last = range_header[6:].split("-", 1)
                start = int(first) if first else 0
                end = int(last) if last else size - 1
                end = min(end, size - 1)
                if start < 0 or start > end:
                    raise ValueError
                status = HTTPStatus.PARTIAL_CONTENT
            except ValueError:
                self.send_error(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                return
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if path.suffix.lower() in {".mid", ".midi"}:
            content_type = "audio/midi"
        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        if status == HTTPStatus.PARTIAL_CONTENT:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with path.open("rb") as stream:
            stream.seek(start)
            remaining = length
            while remaining:
                chunk = stream.read(min(64 * 1024, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            body = PROJECT_GUI_HTML.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if parsed.path.startswith("/static/"):
            name = parsed.path.removeprefix("/static/")
            if name not in STATIC_FILES or not (STATIC_ROOT / name).is_file():
                self._json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
                return
            try:
                self._file(STATIC_ROOT / name)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return
        if parsed.path == "/api/jobs":
            self._json(JOBS.list())
            return
        if parsed.path == "/api/config":
            try:
                active = get_workspace_paths()["active"]
                projects = sorted(path.name for path in active.iterdir() if path.is_dir()) if active.exists() else []
                self._json({"projects": projects})
            except Exception as exc:
                self._json({"projects": [], "warning": str(exc)})
            return
        if parsed.path == "/api/songs":
            try:
                self._json(describe_songs(get_workspace_paths()))
            except (OSError, ValueError, KeyError) as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if parsed.path in {"/api/ideas", "/api/idea"}:
            try:
                root = ideas_root(get_workspace_paths())
                if parsed.path == "/api/idea":
                    self._json(load_idea(root, parse_qs(parsed.query).get("name", [""])[0]))
                else:
                    self._json({"ideas": list_ideas(root), "folder": str(root)})
            except (OSError, ValueError, KeyError) as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if parsed.path == "/api/media-list":
            try:
                project = parse_qs(parsed.query).get("project", [""])[0]
                self._json(project_media(project))
            except ValueError as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if parsed.path == "/api/volume":
            try:
                self._json(project_volume(parse_qs(parsed.query).get("project", [""])[0]))
            except (OSError, RuntimeError, ValueError) as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if parsed.path == "/api/session":
            try:
                project = parse_qs(parsed.query).get("project", [""])[0]
                self._json(load_project_session(project))
            except ValueError as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if parsed.path == "/api/lyrics":
            try:
                project = parse_qs(parsed.query).get("project", [""])[0]
                self._json(load_lyrics(_project_folder(project)))
            except ValueError as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if parsed.path == "/api/lyrics-timing":
            try:
                self._json(timing_status(_project_folder(parse_qs(parsed.query).get("project", [""])[0])))
            except (OSError, ValueError) as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if parsed.path == "/api/media":
            try:
                query = parse_qs(parsed.query)
                project = query.get("project", [""])[0]
                relative = query.get("path", [""])[0]
                self._file(resolve_project_media(project, relative))
            except ValueError as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return
        self._json({"error": "Not found"}, HTTPStatus.NOT_FOUND)

    def _from_this_app(self) -> bool:
        """Other websites open in the browser must not be able to change or remove songs."""
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        if host.rsplit(":", 1)[0] in {"127.0.0.1", "localhost"} and origin in {None, f"http://{host}"}:
            return True
        self._json({"error": "This request did not come from CoverForge."}, HTTPStatus.FORBIDDEN)
        return False

    def do_POST(self) -> None:
        if not self._from_this_app():
            return
        if self.path == "/api/lyrics":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 600_000:
                    raise ValueError("Invalid lyrics request size.")
                payload = json.loads(self.rfile.read(length))
                project = _project_folder(str(payload.get("project", "")))
                self._json(save_lyrics(project, payload.get("raw_lrc"), payload.get("settings")))
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if self.path in {"/api/lyrics-search", "/api/lyrics-clean", "/api/lyrics-line-up"}:
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 600_000:
                    raise ValueError("Invalid lyrics request size.")
                payload = dict(json.loads(self.rfile.read(length)))
                if self.path == "/api/lyrics-clean":
                    self._json(clean_lyrics(payload.get("text")))
                    return
                project = _project_folder(str(payload.get("project", "")))
                if self.path == "/api/lyrics-line-up":
                    self._json(line_up(project, payload.get("raw_lrc")))
                    return
                seconds = payload.get("seconds")
                seconds = float(seconds) if isinstance(seconds, (int, float)) and 0 < seconds < 36_000 else None
                self._json({"results": search_lyrics(payload.get("title"), payload.get("artist", ""), seconds)})
            except (OSError, RuntimeError, ValueError, TypeError, json.JSONDecodeError) as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if self.path == "/api/reveal-recording":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 4_000:
                    raise ValueError("Invalid request size.")
                payload = json.loads(self.rfile.read(length))
                package = latest_recording_package(str(payload.get("project", "")))
                completed = subprocess.run(["open", str(package)], capture_output=True, text=True, check=False)
                if completed.returncode != 0:
                    raise RuntimeError(completed.stderr.strip() or "Finder could not open the package.")
                self._json({"ok": True, "path": str(package)})
            except (ValueError, RuntimeError, TypeError, json.JSONDecodeError) as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if self.path == "/api/pitch-preview":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 4_000:
                    raise ValueError("Invalid request size.")
                payload = json.loads(self.rfile.read(length))
                semitones = int(payload.get("semitones", 0))
                self._json(pitch_project_media(str(payload.get("project", "")), semitones))
            except (ValueError, RuntimeError, TypeError, json.JSONDecodeError) as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if self.path == "/api/session":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 64_000:
                    raise ValueError("Invalid request size.")
                payload = json.loads(self.rfile.read(length))
                self._json(save_project_session(str(payload.get("project", "")), payload.get("settings")))
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if self.path == "/api/beat":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 8_000:
                    raise ValueError("Invalid request size.")
                payload = json.loads(self.rfile.read(length))
                self._json(project_beat(
                    str(payload.get("project", "")), payload.get("correction"), payload.get("save") is True,
                    payload.get("count_ins"),
                ))
            except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if self.path == "/api/chords":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 500_000:
                    raise ValueError("Invalid request size.")
                payload = json.loads(self.rfile.read(length))
                self._json(project_chords(str(payload.get("project", "")), payload.get("correction")))
            except (OSError, ValueError, TypeError, AttributeError, json.JSONDecodeError) as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if self.path == "/api/ideas":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 4_000_000:
                    raise ValueError("Invalid request size.")
                self._json(idea_request(ideas_root(get_workspace_paths()), dict(json.loads(self.rfile.read(length)))))
            except IdeaConflict as exc:
                self._json({"error": str(exc)}, HTTPStatus.CONFLICT)
            except (OSError, RuntimeError, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if self.path == "/api/analyze":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 4_000:
                    raise ValueError("Invalid request size.")
                payload = json.loads(self.rfile.read(length))
                folder = _project_folder(str(payload.get("project", "")))
                self._json(analyze_project(folder))
            except (ValueError, RuntimeError, TypeError, json.JSONDecodeError) as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if self.path != "/api/jobs":
            self._json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 64_000:
                raise ValueError("Invalid request size.")
            payload = json.loads(self.rfile.read(length))
            job = JOBS.start(str(payload.get("action", "")), dict(payload.get("params", {})))
            self._json(job.public(), HTTPStatus.ACCEPTED)
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def do_DELETE(self) -> None:
        if not self._from_this_app():
            return
        if self.path == "/api/jobs/finished":
            JOBS.clear_finished()
            self._json({"ok": True})
            return
        self._json({"error": "Not found"}, HTTPStatus.NOT_FOUND)


def serve_gui(port: int = 8765, open_browser: bool = True) -> None:
    address = ("127.0.0.1", port)
    server = ThreadingHTTPServer(address, GuiHandler)
    url = f"http://{address[0]}:{address[1]}"
    print(f"CoverForge GUI: {url}")
    print("Press Control-C to stop.")
    if open_browser:
        threading.Timer(0.35, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Cover Tools GUI.")
    finally:
        server.server_close()
