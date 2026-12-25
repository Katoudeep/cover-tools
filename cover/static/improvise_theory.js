// Music rules for the Improvise page: spelling, chords, scales, and the backing band.
// No page or audio code here, so cover/tests/test_improvise.py can run it on its own.
const ImproviseTheory=(()=>{
const LETTERS=['C','D','E','F','G','A','B'],NATURAL=[0,2,4,5,7,9,11];
const mod=(n,m)=>((n%m)+m)%m;
const KEYS={major:['C','D♭','D','E♭','E','F','F♯','G','A♭','A','B♭','B'],minor:['C','C♯','D','E♭','E','F','F♯','G','G♯','A','B♭','B']};
const MODE_STEPS={major:[0,2,4,5,7,9,11],minor:[0,2,3,5,7,8,10]};
const SIMPLE=['C','C♯','D','E♭','E','F','F♯','G','A♭','A','B♭','B'];
const NUMERALS=['I','II','III','IV','V','VI','VII'];

// A chord is a list of [letter steps above the root, semitones above the root].
const QUALITIES={
  major:{name:'',tones:[[0,0],[2,4],[4,7]]},minor:{name:'m',tones:[[0,0],[2,3],[4,7]]},
  dim:{name:'°',tones:[[0,0],[2,3],[4,6]]},aug:{name:'+',tones:[[0,0],[2,4],[4,8]]},
  sus2:{name:'sus2',tones:[[0,0],[1,2],[4,7]]},sus4:{name:'sus4',tones:[[0,0],[3,5],[4,7]]},
  six:{name:'6',tones:[[0,0],[2,4],[4,7],[5,9]]},m6:{name:'m6',tones:[[0,0],[2,3],[4,7],[5,9]]},
  dom7:{name:'7',tones:[[0,0],[2,4],[4,7],[6,10]]},maj7:{name:'maj7',tones:[[0,0],[2,4],[4,7],[6,11]]},
  m7:{name:'m7',tones:[[0,0],[2,3],[4,7],[6,10]]},m7b5:{name:'m7♭5',tones:[[0,0],[2,3],[4,6],[6,10]]},
  dim7:{name:'°7',tones:[[0,0],[2,3],[4,6],[6,9]]}
};

function parseNote(text){
  const m=/^([A-G])([#♯b♭]?)$/.exec(text);if(!m)return null;
  const letter=LETTERS.indexOf(m[1]),shift=/[#♯]/.test(m[2])?1:/[b♭]/.test(m[2])?-1:0;
  return{letter,pc:mod(NATURAL[letter]+shift,12)};
}
function spell(letter,pc){
  const natural=NATURAL[mod(letter,7)],shift=mod(pc-natural+6,12)-6;
  if(Math.abs(shift)>1)return SIMPLE[mod(pc,12)];
  return LETTERS[mod(letter,7)]+(shift===1?'♯':shift===-1?'♭':'');
}
function keyOf(tonic,mode){
  const root=parseNote(KEYS[mode][mod(tonic,12)]);
  return{tonic:mod(tonic,12),mode,letter:root.letter,scale:MODE_STEPS[mode].map((step,i)=>({letter:mod(root.letter+i,7),pc:mod(root.pc+step,12)}))};
}

const NAMED_SUFFIX={'':'major','m':'minor','-':'minor','min':'minor','°':'dim','dim':'dim','o':'dim','+':'aug','aug':'aug','sus2':'sus2','sus4':'sus4','sus':'sus4','6':'six','m6':'m6','7':'dom7','maj7':'maj7','M7':'maj7','Δ':'maj7','Δ7':'maj7','m7':'m7','min7':'m7','m7b5':'m7b5','m7♭5':'m7b5','ø':'m7b5','ø7':'m7b5','°7':'dim7','dim7':'dim7','o7':'dim7'};
const UPPER_SUFFIX={'':'major','7':'dom7','maj7':'maj7','M7':'maj7','Δ':'maj7','Δ7':'maj7','6':'six','sus2':'sus2','sus4':'sus4','sus':'sus4','+':'aug','aug':'aug'};
const LOWER_SUFFIX={'':'minor','7':'m7','m7':'m7','6':'m6','°':'dim','dim':'dim','o':'dim','°7':'dim7','dim7':'dim7','o7':'dim7','ø':'m7b5','ø7':'m7b5','7b5':'m7b5','7♭5':'m7b5','m7b5':'m7b5','m7♭5':'m7b5'};
const NUMERAL_SUFFIX={major:'',minor:'',dim:'°',aug:'+',sus2:'sus2',sus4:'sus4',six:'6',m6:'6',dom7:'7',maj7:'maj7',m7:'7',m7b5:'ø7',dim7:'°7'};
const IS_LOWER=new Set(['minor','dim','m6','m7','m7b5','dim7']);

// Chord numbers are relative to the key's own scale: VII in a minor key is the flat seventh.
function parseChord(token,key){
  const roman=/^([#♯b♭]?)(VII|VI|IV|V|III|II|I|vii|vi|iv|v|iii|ii|i)(.*)$/.exec(token);
  if(roman){
    const upper=roman[2]===roman[2].toUpperCase(),quality=(upper?UPPER_SUFFIX:LOWER_SUFFIX)[roman[3]];
    if(!quality)return null;
    const degree=NUMERALS.indexOf(roman[2].toUpperCase()),flat=/[b♭]/.test(roman[1]),sharp=/[#♯]/.test(roman[1]);
    // People also write bVII in minor; the scale is already flat there.
    const already=flat&&key.mode==='minor'&&[2,5,6].includes(degree),shift=sharp?1:flat&&!already?-1:0;
    return{degree,shift,quality};
  }
  const named=/^([A-G][#♯b♭]?)(.*)$/.exec(token);if(!named)return null;
  const note=parseNote(named[1]),quality=NAMED_SUFFIX[named[2]];if(!note||!quality)return null;
  // Read a chord name in the key's own spelling, so C♯ in A♭ becomes D♭.
  let best=null;
  for(let degree=0;degree<7;degree++){
    const shift=mod(note.pc-key.scale[degree].pc+6,12)-6;if(Math.abs(shift)>1)continue;
    const cost=Math.abs(shift)*4+(key.scale[degree].letter===note.letter?0:1)+(shift>0?.5:0);
    if(!best||cost<best.cost)best={degree,shift,quality,cost};
  }
  return{degree:best.degree,shift:best.shift,quality};
}
function numeral(chord){
  const text=NUMERALS[chord.degree],body=IS_LOWER.has(chord.quality)?text.toLowerCase():text;
  return(chord.shift>0?'♯':chord.shift<0?'♭':'')+body+NUMERAL_SUFFIX[chord.quality];
}
// One chord per bar, or bars divided by | with up to four chords in each. % repeats the previous bar.
function parseProgression(text,key){
  const clean=String(text).trim();if(!clean)return{error:'Enter at least one chord.'};
  const split=part=>part.trim().split(/[\s,–—]+|-(?=[#♯b♭]?[IViv%A-G])/).filter(Boolean);
  const bars=clean.includes('|')?clean.split('|').map(split).filter(bar=>bar.length):split(clean).map(token=>[token]);
  if(!bars.length)return{error:'Enter at least one chord.'};
  if(bars.length>32)return{error:'Use 32 bars or fewer.'};
  const parsed=[];
  for(const bar of bars){
    if(bar.length>4)return{error:'Use up to four chords in one bar.'};
    if(bar.length===1&&bar[0]==='%'){if(!parsed.length)return{error:'% needs a bar before it.'};parsed.push(parsed.at(-1).slice());continue}
    const chords=[];
    for(const token of bar){const chord=parseChord(token,key);if(!chord)return{error:`“${token}” is not a chord I know.`};chords.push(chord)}
    parsed.push(chords);
  }
  return{bars:parsed};
}
function progressionText(bars){
  const shared=bars.some(bar=>bar.length>1);
  return bars.map(bar=>bar.map(numeral).join(' ')).join(shared?' | ':' ');
}

// The key's scale, with any note the chord changes swapped in: E7 in A minor turns G into G♯.
function scaleFor(root,tones,key,blues,quality){
  if(blues&&quality==='dom7')return[0,2,4,5,7,9,10].map((step,i)=>({letter:mod(root.letter+i,7),pc:mod(root.pc+step,12)}));
  return key.scale.map(note=>tones.find(tone=>tone.letter===note.letter)||note);
}
function buildChord(chord,key,{sevenths=false,blues=false}={}){
  const degree=key.scale[chord.degree],root={letter:degree.letter,pc:mod(degree.pc+chord.shift,12)};
  const tonesOf=quality=>QUALITIES[quality].tones.map(([step,semitones])=>({letter:mod(root.letter+step,7),pc:mod(root.pc+semitones,12)}));
  let quality=chord.quality,tones=tonesOf(quality);
  if(sevenths&&['major','minor','dim'].includes(quality)){
    const seventh=scaleFor(root,tones,key).find(note=>note.letter===mod(root.letter+6,7)),size=mod(seventh.pc-root.pc,12);
    quality={major:{10:'dom7',11:'maj7'},minor:{10:'m7',11:'m7'},dim:{10:'m7b5',9:'dim7'}}[quality][size]||quality;
    tones=tonesOf(quality);
  }
  const scale=scaleFor(root,tones,key,blues,quality),has7=tones.length>3&&!['six','m6'].includes(quality);
  return{name:spell(root.letter,root.pc)+QUALITIES[quality].name,numeral:numeral({...chord,quality}),quality,root:root.pc,
    tones:tones.map(tone=>tone.pc),
    // Guide tones carry the harmony: the third (or the suspended note) and the seventh.
    guides:[tones[1].pc,(has7?tones[3]:tones[2]).pc],
    scale:scale.map(note=>note.pc),
    names:Object.fromEntries([...key.scale,...scale,...tones].map(note=>[note.pc,spell(note.letter,note.pc)]))};
}
// Where each guide tone goes in the next chord: the closest guide tone, or the same note.
function guideMoves(from,to){
  const gap=(a,b)=>{const d=mod(b-a,12);return Math.min(d,12-d)};
  const [a,b]=from.guides,[c,d]=to.guides,straight=gap(a,c)+gap(b,d),crossed=gap(a,d)+gap(b,c);
  return straight<=crossed?[[a,c],[b,d]]:[[a,d],[b,c]];
}
// Flat list of chords with their position in beats. Chords that share a bar split its four beats.
const SPLITS={1:[4],2:[2,2],3:[2,1,1],4:[1,1,1,1]};
function timeline(bars,key,options={}){
  const blues=key.mode==='major'&&bars.some(bar=>bar.some(chord=>chord.degree===0&&!chord.shift&&chord.quality==='dom7'));
  const segments=[];
  bars.forEach((bar,index)=>{let beat=index*4;bar.forEach((chord,i)=>{const beats=SPLITS[bar.length][i];segments.push({...buildChord(chord,key,{...options,blues}),bar:index,beat,beats});beat+=beats})});
  return segments;
}

const PROGRESSIONS={
  major:[['Pop','I V vi IV'],['Fifties','I vi IV V'],['Three-chord rock','I IV V IV'],['Rock with flat seven','I ♭VII IV I'],['Canon','I V vi iii IV I IV V'],
    ['Borrowed iv ballad','I iii IV iv'],['Jazz ii–V–I','ii7 V7 Imaj7 Imaj7'],['Jazz turnaround','Imaj7 | vi7 | ii7 | V7'],['12-bar blues','I7 I7 I7 I7 IV7 IV7 I7 I7 V7 IV7 I7 V7']],
  minor:[['Minor pop','i VI III VII'],['Andalusian','i VII VI V'],['Rock minor','i VI VII i'],['Dorian groove','i7 IV7'],['Minor ii–V–i','iiø7 V7 i7 i7'],
    ['Circle of fifths','iv7 VII7 IIImaj7 VImaj7 iiø7 V7 i7 i7'],['Minor blues','i7 i7 i7 i7 iv7 iv7 i7 i7 VI7 V7 i7 V7']]
};

// The band. Positions are in beats from the start of a bar; [position, length, velocity].
// Each part has two versions of its bar: the second one appears now and then so the loop breathes.
// swing moves the off-beat eighth: .5 is straight, .667 is a triplet shuffle.
const K=36,X=37,S=38,H=42,P=44,O=46,R=51,B=53,LOW=45,HIGH=48,CRASH=49,T=1/3;
const every=(step,from=0)=>{const out=[];for(let p=from;p<4-1e-6;p+=step)out.push(p);return out};
const hits=(note,velocity,...positions)=>positions.map(p=>[p,note,velocity]);
const hats=(loud,soft,step=.5)=>every(step).map(p=>[p,H,p%1?soft:loud]);
const triplets=[0,T,2*T,1,1+T,1+2*T,2,2+T,2+2*T,3,3+T,3+2*T];
const STYLES={
  held:{name:'Held chords, no drums',swing:.5,tempo:80,sound:'piano',drums:[[],[]],bass:[[[0,3.9,.8,'root']],[[0,3.9,.8,'root']]],chords:[[[0,3.9,.65]],[[0,3.9,.65]]]},
  rock:{name:'Rock',swing:.5,tempo:112,sound:'guitar',
    drums:[[...hits(K,.95,0,2,2.5),...hits(S,.92,1,3),...hats(.6,.38)],
      [...hits(K,.95,0,1.5,2.5),...hits(S,.92,1,3),...hits(S,.2,2.25),...hats(.6,.38).filter(([p])=>p!==3.5),[3.5,O,.5]]],
    bass:[every(.5).map(p=>[p,.45,p%1?.7:.9,'root']),
      [[0,.9,.95,'root'],[1,.45,.75,'root'],[1.5,.45,.8,'root'],[2,.9,.9,'fifth'],[3,.45,.8,'root'],[3.5,.45,.75,'approach']]],
    chords:[[[0,1.4,.85],[1.5,.45,.6],[2,1.3,.8],[3.5,.45,.6]],[[0,1.9,.85],[2,.45,.7],[2.5,.9,.75],[3.5,.45,.6]]]},
  driving:{name:'Driving rock',swing:.5,tempo:156,sound:'guitar',
    drums:[[...hits(K,.95,0,1.5,2),...hits(S,.95,1,3),...every(.5).map(p=>[p,H,p%1?.5:.66])],
      [...hits(K,.95,0,.5,2,2.5),...hits(S,.95,1,3),...every(.5).map(p=>[p,H,p%1?.5:.66])]],
    bass:[every(.5).map(p=>[p,.42,p%1?.84:.95,'root']),every(.5).map(p=>[p,.42,p%1?.84:.95,p===3.5?'approach':p>=3?'fifth':'root'])],
    chords:[every(.5).map(p=>[p,.3,p%1?.5:p?.62:.85]),[[0,1.4,.9],[1.5,1.4,.8],[3,.45,.7],[3.5,.45,.7]]]},
  blues:{name:'Blues shuffle',swing:.667,tempo:92,sound:'piano',
    drums:[[...hits(K,.9,0,2),...hits(S,.88,1,3),...hits(R,.6,0,1,2,3),...hits(R,.36,.5,1.5,2.5,3.5)],
      [...hits(K,.9,0,1.5,2),...hits(S,.88,1,3),...hits(S,.2,2.5),...hits(R,.6,0,1,2,3),...hits(R,.36,.5,1.5,2.5,3.5)]],
    bass:[[[0,.95,.95,'root'],[1,.95,.8,'third'],[2,.95,.88,'fifth'],[3,.95,.8,'approach']],
      [[0,.6,.95,'root'],[.5,.3,.6,'root'],[1,.95,.82,'third'],[2,.6,.88,'fifth'],[2.5,.3,.6,'fifth'],[3,.95,.8,'approach']]],
    chords:[[[.5,.35,.6],[1.5,.35,.75],[2.5,.35,.55],[3.5,.35,.7]],[[0,.9,.65],[1.5,.35,.75],[2,.4,.5],[3.5,.35,.7]]]},
  slowblues:{name:'Slow blues 12/8',swing:.5,tempo:58,sound:'piano',
    drums:[[...hits(K,.88,0,2,1+2*T),...hits(S,.85,1,3),...triplets.map(p=>[p,H,p%1?.3:.5])],
      [...hits(K,.88,0,2,2+2*T),...hits(S,.85,1,3),...hits(S,.18,1+2*T),...triplets.map(p=>[p,H,p%1?.3:.5])]],
    bass:[[[0,.9,.95,'root'],[1,.6,.75,'third'],[1+2*T,.3,.6,'fifth'],[2,.9,.88,'root'],[3,.6,.75,'fifth'],[3+2*T,.3,.7,'approach']],
      [[0,.6,.95,'root'],[2*T,.3,.62,'root'],[1,.9,.75,'third'],[2,.9,.88,'fifth'],[3,.6,.75,'seventh'],[3+2*T,.3,.7,'approach']]],
    chords:[[[0,1.6,.6],[2,.6,.5],[2+2*T,.3,.45],[3,.8,.55]],[[T,.28,.4],[2*T,.28,.5],[1,.8,.6],[2+T,.28,.4],[2+2*T,.28,.5],[3,.8,.6]]]},
  funk:{name:'Funk',swing:.5,tempo:100,sound:'guitar',
    drums:[[...hits(K,.98,0,2.5),...hits(K,.6,.75),...hits(S,.92,1,3),...hits(S,.22,1.75,2.25),...every(.25).filter(p=>p!==3.5).map(p=>[p,H,p%1===0?.55:p%.5?.24:.42]),[3.5,O,.45]],
      [...hits(K,.98,0,1.5,2.75),...hits(S,.92,1,3),...hits(S,.22,.75,1.75,3.75),...every(.25).filter(p=>p!==1.5).map(p=>[p,H,p%1===0?.55:p%.5?.24:.42]),[1.5,O,.4]]],
    bass:[[[0,.4,1,'root'],[.75,.2,.72,'octave'],[1.5,.3,.78,'seventh'],[1.75,.2,.7,'octave'],[2.5,.4,.92,'root'],[3.25,.2,.62,'fifth'],[3.5,.4,.8,'approach']],
      [[0,.6,1,'root'],[1.25,.2,.65,'root'],[1.5,.4,.85,'octave'],[2.25,.2,.65,'fifth'],[2.75,.4,.9,'root'],[3.5,.4,.8,'approach']]],
    chords:[[[.5,.12,.5],[1.25,.12,.75],[1.5,.12,.55],[2.75,.12,.6],[3.25,.12,.8],[3.5,.12,.5]],[[0,.12,.6],[.75,.12,.7],[1.5,.4,.75],[2.5,.12,.55],[2.75,.12,.7],[3.75,.12,.6]]]},
  soul:{name:'Soul',swing:.54,tempo:82,sound:'piano',
    drums:[[...hits(K,.9,0,1.75,2.5),...hits(S,.8,1,3),...hits(S,.18,2.25),...hats(.46,.32)],
      [...hits(K,.9,0,.75,2.5),...hits(S,.8,1,3),...hits(S,.18,1.75,3.75),...hats(.46,.32)]],
    bass:[[[0,.9,.95,'root'],[1.75,.2,.65,'fifth'],[2,.4,.8,'octave'],[2.5,.9,.88,'root'],[3.5,.4,.72,'approach']],
      [[0,.65,.95,'root'],[.75,.7,.75,'root'],[2.5,.4,.85,'fifth'],[3,.4,.7,'seventh'],[3.5,.4,.72,'approach']]],
    chords:[[[0,1.4,.65],[1.75,.7,.5],[2.5,1.4,.6]],[[.5,.9,.6],[1.5,.9,.55],[2.5,.4,.5],[3,.9,.55]]]},
  ballad:{name:'Ballad',swing:.5,tempo:72,sound:'piano',
    drums:[[...hits(K,.8,0),...hits(K,.55,2.5),...hits(X,.6,1,3),...hats(.36,.24)],
      [...hits(K,.8,0,2),...hits(K,.45,1.5),...hits(X,.6,1,3),...hats(.36,.24)]],
    bass:[[[0,1.9,.85,'root'],[2,1.4,.72,'fifth'],[3.5,.45,.6,'approach']],[[0,2.4,.85,'root'],[2.5,.45,.6,'fifth'],[3,.95,.65,'approach']]],
    chords:[[[0,1.95,.7],[2,1.9,.55]],[[0,.95,.65],[1,.95,.5],[2,.95,.6],[3,.95,.5]]]},
  bossa:{name:'Bossa nova',swing:.5,tempo:128,sound:'guitar',alternate:true,
    drums:[[...hits(K,.6,0,2),...hits(K,.36,1.5,3.5),...hits(X,.62,0,1.5,3),...hats(.32,.24)],
      [...hits(K,.6,0,2),...hits(K,.36,1.5,3.5),...hits(X,.62,1,2.5),...hats(.32,.24)]],
    bass:[[[0,1.4,.88,'root'],[1.5,.45,.62,'fifth'],[2,1.4,.8,'fifth'],[3.5,.45,.62,'approach']],[[0,1.4,.88,'root'],[1.5,.45,.62,'root'],[2,1.4,.8,'fifth'],[3.5,.45,.62,'approach']]],
    chords:[[[0,.8,.62],[1.5,.4,.55],[2.5,.4,.55],[3,.8,.6]],[[.5,.4,.55],[1.5,.8,.62],[3,.4,.55]]]},
  jazz:{name:'Jazz swing',swing:.64,tempo:126,sound:'piano',
    drums:[[...hits(R,.62,0,2),...hits(R,.72,1,3),...hits(R,.42,1.5,3.5),...hits(P,.5,1,3),...hits(K,.16,0,1,2,3)],
      [...hits(R,.62,0,2),...hits(R,.72,1,3),...hits(R,.42,1.5,3.5),...hits(P,.5,1,3),...hits(K,.16,0,1,2,3),...hits(S,.24,1.5),...hits(K,.42,3.5)]],
    bass:[[[0,.95,.9,'root'],[1,.95,.78,'third'],[2,.95,.85,'fifth'],[3,.95,.8,'approach']],
      [[0,.95,.9,'root'],[1,.95,.78,'fifth'],[2,.95,.85,'octave'],[3,.95,.8,'approach']]],
    chords:[[[0,.9,.6],[1.5,.35,.65]],[[.5,.35,.6],[2.5,.9,.62]]]}
};
// Fills for the last beat of a round, used in turn.
const FILLS=[[[3,S,.55],[3.25,S,.4],[3.5,HIGH,.7],[3.75,LOW,.8]],[[3,S,.7],[3.5,S,.6],[3.75,S,.75]],[[3,HIGH,.7],[3.25,HIGH,.55],[3.5,LOW,.75],[3.75,LOW,.8]]];
const SWUNG_FILLS=[[[3,S,.6],[3.5,LOW,.7]],[[3,HIGH,.6],[3.5,S,.6]]];
const variant=(style,bar,round)=>style.alternate?bar%2:bar%4===3||(round%2===1&&bar%4===1)?1:0;
const swung=(position,swing)=>{const beat=Math.floor(position+1e-9),part=position-beat;return beat+(part<.5?part*2*swing:swing+(part-.5)*2*(1-swing))};

// Nearest pitch to `around` for a pitch class, kept inside the range.
function near(pc,around,low,high){
  let best=null;for(let n=low;n<=high;n++)if(n%12===pc&&(best===null||Math.abs(n-around)<Math.abs(best-around)))best=n;return best;
}
// Chord voicing: every tone, in the octave closest to the previous chord, so harmony moves smoothly.
function voice(chord,previous,low=52,high=74){
  const centre=previous?previous.reduce((a,b)=>a+b,0)/previous.length:63,options=[];
  for(let turn=0;turn<chord.tones.length;turn++)for(let base=low;base<low+12;base++){
    if(base%12!==chord.tones[turn])continue;
    const notes=[base];for(let i=1;i<chord.tones.length;i++){let n=notes.at(-1)+1;while(n%12!==chord.tones[(turn+i)%chord.tones.length])n++;notes.push(n)}
    for(const lift of[0,12])if(notes.at(-1)+lift<=high)options.push(notes.map(n=>n+lift));
  }
  const cost=notes=>previous?notes.reduce((sum,n)=>sum+Math.min(...previous.map(p=>Math.abs(p-n))),0)+previous.reduce((sum,p)=>sum+Math.min(...notes.map(n=>Math.abs(p-n))),0)+Math.abs(notes.reduce((a,b)=>a+b,0)/notes.length-centre)*.1+Math.abs(centre-63)*.05*Math.abs(notes[0]-58)*.1:Math.abs(notes.reduce((a,b)=>a+b,0)/notes.length-63);
  return options.reduce((best,notes)=>cost(notes)<cost(best)?notes:best);
}
function bassNote(role,chord,next,root){
  const offset=pc=>mod(pc-chord.root,12),third=offset(chord.tones[1]),fifth=offset(chord.tones[2]??chord.tones[1]),fourth=offset(chord.tones[3]??chord.root),seventh=fourth<9?12:fourth,ahead=next.bass??next.root;
  // With another note in the bass, stay on it: the band must not blur the slash chord.
  if(chord.bass!==undefined&&chord.bass!==chord.root&&role!=='approach')return role==='octave'?root+12:root;
  if(role==='third')return root+third;if(role==='fifth')return root+fifth;if(role==='seventh')return root+seventh;if(role==='octave')return root+12;
  if(role==='approach'){
    if(ahead===mod(root,12))return chord.bass===undefined||chord.bass===chord.root?root+fifth:root;
    // Step into the next root from a scale note where there is one, otherwise from a half step below.
    const target=near(ahead,root+3,28,43),steps=[-1,1,-2,2].map(step=>target+step);
    return steps.find(n=>chord.scale.includes(mod(n,12))&&n!==root)??target-1;
  }
  return root;
}
// Every note the band plays in one round. Times are in beats from the start of the round.
// `after` is the chord that follows the round, which differs when the key is about to change.
function arrange(segments,styleName,{round=0,after=segments[0]}={}){
  const style=STYLES[styleName]||STYLES.rock,total=segments.at(-1).beat+segments.at(-1).beats,bars=total/4,events=[];
  const push=(beat,part,note,velocity,beats=.1)=>events.push({beat,part,note,velocity:Math.min(1,velocity),beats});
  const quiet=['ballad','bossa','soul'].includes(styleName),straight=style.swing<.6&&styleName!=='slowblues';
  for(let bar=0;bar<bars;bar++){
    // A short fill in the last beat shows where the form starts again.
    const fill=bar===bars-1&&bars>=4&&!quiet&&styleName!=='held';
    for(const[position,note,velocity]of style.drums[variant(style,bar,round)]){if(fill&&position>=3)continue;push(bar*4+swung(position,style.swing),'drums',note,velocity)}
    if(fill){const list=straight?FILLS:SWUNG_FILLS;list[round%list.length].forEach(([p,n,v])=>push(bar*4+swung(p,style.swing),'drums',n,v))}
  }
  if(round>0&&styleName!=='held')push(0,'drums',CRASH,quiet?.25:.5);
  let voicing=null;
  segments.forEach((chord,index)=>{
    const next=segments[index+1]||after,start=chord.beat%4,end=start+chord.beats,root=near(chord.bass??chord.root,34,28,43),version=variant(style,chord.bar,round);
    voicing=chord.voicing||voice(chord,voicing);
    const place=position=>chord.beat-start+swung(position,style.swing),limit=chord.beat+chord.beats;
    // The pattern follows the bar, but every chord change starts on its own root.
    const bass=style.bass[version].filter(([p])=>p>=start&&p<end);
    if(!bass.length||bass[0][0]!==start)bass.unshift([start,Math.min(bass.length?bass[0][0]-start:chord.beats,1)*.9,.9,'root']);
    bass.forEach(([p,beats,velocity,role],i)=>{
      const part=i===0?'root':chord.beats<4&&i===bass.length-1?'approach':role,beat=place(p);
      push(beat,'bass',bassNote(part,chord,next,root),velocity,Math.min(beats,limit-beat));
    });
    const comp=style.chords[version].filter(([p])=>p>=start&&p<end);
    if(!comp.length)comp.push([start,Math.min(chord.beats,1)*.8,.65]);
    comp.forEach(([p,beats,velocity])=>{const beat=place(p);voicing.forEach(note=>push(beat,'chords',note,velocity,Math.min(beats,limit-beat)))});
  });
  return{events:events.sort((a,b)=>a.beat-b.beat),beats:total};
}

// The key for the next round. `random` is passed in so tests can control it.
function nextKey(tonic,change,random=Math.random){
  if(change==='fourths')return mod(tonic+5,12);if(change==='half')return mod(tonic+1,12);
  if(change==='random')return mod(tonic+1+Math.floor(random()*11),12);return tonic;
}

/* Chords from an analyzed song */
function songKey(text){
  const [name,mode]=String(text||'').split(/\s+/),note=parseNote(name||'');
  return{tonic:note?note.pc:0,mode:/minor/i.test(mode||'')?'minor':'major'};
}
// One or two chords per bar: the chord heard longest in each half. Estimated chords are too noisy for more.
function songBars(analysis){
  const beats=analysis?.beat_times||[],positions=analysis?.beat_positions||[],chords=analysis?.chords||[];
  if(!chords.length)return[];
  let starts=beats.filter((_,i)=>positions[i]===1);if(starts.length<2)starts=analysis?.downbeat_times||[];
  const bars=[];let held=chords[0].chord;
  // The band needs a third. A power chord gets the one that belongs to the key.
  const home=songKey(analysis.key),inKey=pc=>MODE_STEPS[home.mode].includes(mod(pc-home.tonic,12));
  const playable=name=>{const power=/^([A-G][♯♭]?)5$/.exec(name);return power?power[1]+(inKey(parseNote(power[1]).pc+3)&&!inKey(parseNote(power[1]).pc+4)?'m':''):name};
  const longest=(from,to)=>{const time={};for(const c of chords){const shared=Math.min(to,c.end)-Math.max(from,c.start);if(shared>0)time[c.chord]=(time[c.chord]||0)+shared}
    const best=Object.entries(time).sort((a,b)=>b[1]-a[1])[0];if(best)held=best[0];return playable(held)};
  for(let i=0;i+1<starts.length;i++){
    const from=starts[i],to=starts[i+1],middle=(from+to)/2,first=longest(from,middle),second=longest(middle,to);
    bars.push({start:from,chords:first===second?[first]:[first,second]});
  }
  return bars;
}
const barsText=bars=>bars.map(bar=>bar.chords.join(' ')).join(' | ');
// Four- and eight-bar passages that come back, most useful first.
function songLoops(bars){
  const names=bars.map(bar=>bar.chords.join(' ')),found=new Map();
  for(const size of[4,8])for(let start=0;start+size<=names.length;start++){
    const loop=names.slice(start,start+size);
    if(new Set(loop).size<2||(size===8&&loop.slice(0,4).join()===loop.slice(4).join()))continue;
    let count=0;for(let i=start;i+size<=names.length;)if(loop.every((name,k)=>names[i+k]===name)){count++;i+=size}else i++;
    if(count<2)continue;
    // The same loop started from another bar is not a new idea.
    const turns=loop.map((_,i)=>[...loop.slice(i),...loop.slice(0,i)].join('|')).sort()[0],old=found.get(turns);
    if(!old||count>old.count)found.set(turns,{from:start,bars:size,count});
  }
  return[...found.values()].sort((a,b)=>b.count*b.bars-a.count*a.bars||a.from-b.from).slice(0,5);
}
// The semitones of a note above a chord's root, as musicians name them.
const INTERVALS=['R','♭2','2','♭3','3','4','♭5','5','♭6','6','♭7','7'];
const interval=(pc,root)=>INTERVALS[mod(pc-root,12)];

return{KEYS,PROGRESSIONS,STYLES,mod,spell,parseNote,keyOf,parseProgression,progressionText,timeline,guideMoves,voice,arrange,nextKey,songKey,songBars,barsText,songLoops,interval};
})();
