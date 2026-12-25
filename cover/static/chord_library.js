// Chords for the Write page: every type with its sound, slash chords, how to play them, and what fits next.
// No page or audio code here, so cover/tests/test_chord_library.py can run it on its own.
const ChordLibrary=(()=>{
const {mod,spell,parseNote}=ImproviseTheory;
// Interval name: [letter steps above the root, semitones above the root].
const STEPS={'1':[0,0],'2':[1,2],'♭3':[2,3],'3':[2,4],'4':[3,5],'♭5':[4,6],'5':[4,7],'♯5':[4,8],'6':[5,9],'°7':[6,9],'♭7':[6,10],'7':[6,11],'♭9':[1,13],'9':[1,14],'♯9':[1,15],'11':[3,17],'♯11':[3,18],'♭13':[5,20],'13':[5,21]};
const GROUPS=['Triads','Open and added notes','Sevenths','Extended','Altered dominants'];
// [suffix, group, name, intervals, what it does, intervals that may be left out on guitar and piano]
const TYPES=[
  ['',0,'Major','1 3 5','Bright and settled.'],
  ['m',0,'Minor','1 ♭3 5','Darker and settled.'],
  ['°',0,'Diminished','1 ♭3 ♭5','Tense and unstable. Moves up a half step.'],
  ['+',0,'Augmented','1 3 ♯5','A raised 5th that wants to climb. Good between two chords.'],
  ['5',0,'Power chord','1 5','No third, so neither major nor minor. Made for distortion.'],
  ['sus2',1,'Suspended 2nd','1 2 5','The 2nd replaces the third. Open and airy.'],
  ['sus4',1,'Suspended 4th','1 4 5','The 4th replaces the third and wants to fall into it.'],
  ['add9',1,'Added 9th','1 3 5 9','A major chord with a little shine.','5'],
  ['m(add9)',1,'Minor added 9th','1 ♭3 5 9','Minor and wistful.','5'],
  ['add11',1,'Added 11th','1 3 5 11','The 4th rubs against the third. Common with open strings.','5'],
  ['6',1,'Sixth','1 3 5 6','Warm and old-fashioned. A calm last chord.','5'],
  ['m6',1,'Minor sixth','1 ♭3 5 6','Minor with a bittersweet edge.','5'],
  ['6/9',1,'Six nine','1 3 5 6 9','Rich but relaxed. Replaces a plain major chord.','5'],
  ['m6/9',1,'Minor six nine','1 ♭3 5 6 9','A dark, jazzy resting chord.','5'],
  ['7',2,'Dominant 7th','1 3 5 ♭7','Pulls to the chord a fourth above. The sound of blues.','5'],
  ['maj7',2,'Major 7th','1 3 5 7','Soft and dreamy.','5'],
  ['m7',2,'Minor 7th','1 ♭3 5 ♭7','Smooth and relaxed.','5'],
  ['m(maj7)',2,'Minor major 7th','1 ♭3 5 7','Minor with a mystery ending.','5'],
  ['m7♭5',2,'Half-diminished','1 ♭3 ♭5 ♭7','Starts the move home in a minor key.'],
  ['°7',2,'Diminished 7th','1 ♭3 ♭5 °7','Full tension. Links two chords a whole step apart.'],
  ['7sus4',2,'Dominant 7th suspended','1 4 5 ♭7','The pull of a 7th without the bite.','5'],
  ['maj7♯5',2,'Major 7th sharp 5','1 3 ♯5 7','Bright and unsettled.'],
  ['9',3,'Dominant 9th','1 3 5 ♭7 9','A fuller 7th chord. Funk and soul.','5'],
  ['maj9',3,'Major 9th','1 3 5 7 9','Lush and modern.','5'],
  ['m9',3,'Minor 9th','1 ♭3 5 ♭7 9','Deep and smooth. Neo soul.','5'],
  ['m(maj9)',3,'Minor major 9th','1 ♭3 5 7 9','Dark and cinematic.','5'],
  ['9sus4',3,'Dominant 9th suspended','1 4 5 ♭7 9','Wide and floating. Often written as a slash chord.','5'],
  ['11',3,'Dominant 11th','1 3 5 ♭7 9 11','Almost a suspended chord. The third is usually left out.','3 5'],
  ['m11',3,'Minor 11th','1 ♭3 5 ♭7 9 11','Open and deep.','5 9'],
  ['maj7♯11',3,'Major 7th sharp 11','1 3 5 7 ♯11','The Lydian sound: bright and floating.','5'],
  ['13',3,'Dominant 13th','1 3 5 ♭7 9 13','A 7th chord with a sweet top. Blues, funk, and jazz.','5 9'],
  ['maj13',3,'Major 13th','1 3 5 7 9 13','Very full and calm.','5 9'],
  ['m13',3,'Minor 13th','1 ♭3 5 ♭7 9 13','Full and slightly bright for a minor chord.','5 9'],
  ['7♭5',4,'7th flat 5','1 3 ♭5 ♭7','A sharp edge. Often slides down a half step.'],
  ['7♯5',4,'7th sharp 5','1 3 ♯5 ♭7','The augmented dominant. The raised 5th climbs into the next chord.'],
  ['7♭9',4,'7th flat 9','1 3 5 ♭7 ♭9','Dark pull. The usual dominant in a minor key.','5'],
  ['7♯9',4,'7th sharp 9','1 3 5 ♭7 ♯9','Major and minor third together. The “Hendrix chord”.','5'],
  ['7♯11',4,'7th sharp 11','1 3 5 ♭7 ♯11','A dominant with a bright, floating top.','5'],
  ['7♭13',4,'7th flat 13','1 3 5 ♭7 ♭13','A heavy, dramatic pull into a minor chord.','5'],
  ['9♯5',4,'9th sharp 5','1 3 ♯5 ♭7 9','Whole-tone color: blurred and rising.'],
  ['13♭9',4,'13th flat 9','1 3 5 ♭7 ♭9 13','Sweet and dark together. Pulls into a major chord.','5'],
  ['7♯5♭9',4,'7th sharp 5 flat 9','1 3 ♯5 ♭7 ♭9','Both the 5th and the 9th are changed. Strong pull into minor.'],
  ['7♯5♯9',4,'Altered 7th','1 3 ♯5 ♭7 ♯9','Everything that can change is changed. The most tension before home.']
].map(([suffix,group,label,intervals,about,skip=''])=>({suffix,group:GROUPS[group],label,about,intervals:intervals.split(' '),skip:new Set(skip.split(' '))}));
const BY_SUFFIX=new Map(TYPES.map(type=>[type.suffix,type]));
const ALIASES={maj:'',M:'',min:'m','-':'m',dim:'°',o:'°',aug:'+',sus:'sus4',sus2sus4:'sus4',add2:'add9',madd2:'m(add9)',madd9:'m(add9)',mmaj7:'m(maj7)',mmaj9:'m(maj9)',min6:'m6','69':'6/9',m69:'m6/9','6add9':'6/9',M7:'maj7','Δ':'maj7','Δ7':'maj7',ma7:'maj7',min7:'m7','-7':'m7',mM7:'m(maj7)',minmaj7:'m(maj7)','ø':'m7♭5','ø7':'m7♭5','min7♭5':'m7♭5','-7♭5':'m7♭5',dim7:'°7',o7:'°7','7sus':'7sus4','+maj7':'maj7♯5',M9:'maj9',min9:'m9','9sus':'9sus4',min11:'m11',M13:'maj13',min13:'m13','+7':'7♯5',aug7:'7♯5','7+':'7♯5','9+':'9♯5','+9':'9♯5','7♭9♯5':'7♯5♭9','7♯9♯5':'7♯5♯9','7alt':'7♯5♯9',alt:'7♯5♯9','7♭13♭9':'7♯5♭9'};

/* Reading and writing names */
function parse(text){
  const clean=String(text??'').trim().replace(/^[a-g]/,letter=>letter.toUpperCase()),named=/^([A-G][#♯b♭]?)(.*)$/.exec(clean);if(!named)return null;
  let suffix=named[2].replace(/[()\s,]/g,''),bass=null;
  const slash=/^(.*)\/([A-Ga-g][#♯b♭]?)$/.exec(suffix);
  if(slash){suffix=slash[1];bass=parseNote(slash[2][0].toUpperCase()+slash[2].slice(1))}
  suffix=suffix.replace(/maj|min|sus|dim|aug|add|alt/gi,word=>word.toLowerCase()).replace(/#/g,'♯').replace(/b/g,'♭');suffix=ALIASES[suffix]??suffix;
  if(!BY_SUFFIX.has(suffix))return null;
  const root=parseNote(named[1]);return{root,suffix,bass:bass&&bass.pc!==root.pc?bass:null};
}
const noteName=note=>spell(note.letter,note.pc);
const name=chord=>noteName(chord.root)+chord.suffix+(chord.bass?'/'+noteName(chord.bass):'');
const typeOf=chord=>BY_SUFFIX.get(chord.suffix);
// Double sharps and flats become the simple name of the same key.
const note=(letter,pc)=>parseNote(spell(mod(letter,7),mod(pc,12)));
const above=(from,[step,semitones])=>note(from.letter+step,from.pc+semitones);
const tones=chord=>typeOf(chord).intervals.map(interval=>({...above(chord.root,STEPS[interval]),interval}));
const has=(chord,...intervals)=>intervals.some(interval=>typeOf(chord).intervals.includes(interval));
const isMinor=chord=>has(chord,'♭3');
const bassOf=chord=>chord.bass||chord.root;
// How the note names of a chord read: its own spelling first, then the bass.
function names(chord){return Object.fromEntries([...(chord.bass?[chord.bass]:[]),...tones(chord)].map(tone=>[tone.pc,noteName(tone)]))}

/* Keys */
// Where a note sits in a key: a step of the scale, raised or lowered. This is what moves when the key changes.
function place(from,key){
  let best=null;
  key.scale.forEach((step,degree)=>{const shift=mod(from.pc-step.pc+6,12)-6;if(Math.abs(shift)>1)return;const cost=Math.abs(shift)*4+(step.letter===from.letter?0:3)+(shift>0?.5:0);if(!best||cost<best.cost)best={degree,shift,cost}});
  return best;
}
const unplace=({degree,shift},key)=>note(key.scale[degree].letter,key.scale[degree].pc+shift);
// E reads easier than F♭, unless the key itself has an F♭.
const EASIER={'F♭':'E','C♭':'B','E♯':'F','B♯':'C'};
const plain=(item,key)=>{const easier=EASIER[noteName(item)];return easier&&!key.scale.some(step=>noteName(step)===noteName(item))?parseNote(easier):item};
function transpose(chord,from,to){const move=item=>item&&plain(unplace(place(item,from),to),to);return{...chord,root:move(chord.root),bass:move(chord.bass)}}
// The twelve notes, spelled for the key.
const notesOf=key=>Array.from({length:12},(_,i)=>note(key.letter+[0,1,1,2,2,3,3,4,5,5,6,6][i],key.tonic+i));
const NUMERALS=['I','II','III','IV','V','VI','VII'];
function numeral(chord,key){
  const {degree,shift}=place(chord.root,key),low=isMinor(chord),suffix=chord.suffix==='m7♭5'?'ø7':low?chord.suffix.replace(/^m/,''):chord.suffix;
  return(shift>0?'♯':shift<0?'♭':'')+(low?NUMERALS[degree].toLowerCase():NUMERALS[degree])+suffix;
}
const inKey=(chord,key)=>{const scale=new Set(key.scale.map(step=>step.pc));return[...tones(chord),bassOf(chord)].every(tone=>scale.has(tone.pc))};

/* A different note in the bass */
const BASS_ROLES=['the root','the ♭9: very tense','the 9th: floats, like a suspended chord','the minor third: first inversion','the third: first inversion, light and moving','the 4th: hides which chord is home','the ♭5: tense','the 5th: second inversion, wants to move on','the ♯5: dark','the 6th: turns it into a minor 7th chord','the ♭7: falls to the note below','the major 7th: a step on the way down'];
function bassRole(chord,bass){
  const semitones=mod(bass.pc-chord.root.pc,12);
  if(!semitones)return'Root in the bass';
  if(semitones===6&&has(chord,'♭5'))return'The ♭5 in the bass: second inversion';if(semitones===8&&has(chord,'♯5'))return'The ♯5 in the bass: second inversion';
  if(semitones===10&&has(chord,'♭7'))return'The ♭7 in the bass: third inversion, falls to the note below';if(semitones===11&&has(chord,'7'))return'The 7th in the bass: third inversion';
  if(semitones===3&&has(chord,'3'))return'The ♯9 in the bass: tense';if(semitones===4&&has(chord,'♭3'))return'A major third under a minor chord: harsh';
  if(semitones===9&&typeOf(chord).suffix)return'The 6th in the bass: a darker chord with a new root';
  const text=BASS_ROLES[semitones];return text[0].toUpperCase()+text.slice(1).replace(':',' in the bass:');
}

/* How to play it */
const GUITAR=[30,35,40,45,50,55,59,64],BASS=[23,28,33,38,43,48];
// Real pitches for a tuning given as note names: each string takes the octave nearest to its usual one.
function pitches(notes,instrument='guitar'){
  const count=notes.length,usual=instrument==='bass'?(count>=5?BASS.slice(0,count):BASS.slice(1,1+count)):GUITAR.slice(-count);
  return notes.map((pc,i)=>{const near=usual[i]??usual.at(-1);return near+mod(pc-near+6,12)-6});
}
const needed=chord=>{const type=typeOf(chord);return tones(chord).filter(tone=>!type.skip.has(tone.interval)).map(tone=>tone.pc)};
// Every shape one hand can hold, best first. `tuning` holds real pitches, low string first; null is a string not played.
function guitarShapes(chord,tuning,limit=8){
  const allowed=new Set(tones(chord).map(tone=>tone.pc)),low=bassOf(chord).pc,must=new Set([...needed(chord),low]),wanted=allowed.size,count=tuning.length,found=new Map();
  function judge(frets){
    const played=frets.map((fret,i)=>fret===null?null:mod(tuning[i]+fret,12)),sounding=played.filter(pc=>pc!==null),have=new Set(sounding);
    if(sounding.length<Math.min(3,count)&&!(wanted===2&&sounding.length>=2))return;for(const pc of must)if(!have.has(pc))return;
    const first=played.findIndex(pc=>pc!==null),last=played.findLastIndex(pc=>pc!==null),holes=played.slice(first,last).filter(pc=>pc===null).length;
    const pressed=frets.map((fret,i)=>[fret,i]).filter(([fret])=>fret),lowest=pressed.length?Math.min(...pressed.map(([fret])=>fret)):0,highest=pressed.length?Math.max(...pressed.map(([fret])=>fret)):0;
    const together=pressed.filter(([fret])=>fret===lowest).map(([,i])=>i),barre=together.length>1&&!frets.slice(together[0],together.at(-1)+1).includes(0);
    const fingers=pressed.length-(barre?together.length-1:0);if(fingers>4||highest-lowest>3)return;
    const open=frets.filter(fret=>fret===0).length,bassTwice=!allowed.has(low)&&sounding.filter(pc=>pc===low).length>1;if(bassTwice)return;
    const score=(count-sounding.length)*3+holes*5+(highest-lowest)*1.2+fingers*.8+lowest+(wanted-new Set(sounding.filter(pc=>allowed.has(pc))).size)*2+(barre?2:0)+(lowest>4?open*3:0);
    const id=frets.join();if(!found.has(id))found.set(id,{frets:frets.slice(),score,lowest,highest,fingers,barre:barre?{fret:lowest,from:together[0],to:together.at(-1)}:null});
  }
  const frets=Array(count).fill(null);
  for(let from=1;from<=12;from++){
    (function next(string,started,holes){
      if(string===count){if(started)judge(frets);return}
      frets[string]=null;next(string+1,started,started?holes+1:0);
      const options=[0];for(let fret=from;fret<from+4&&fret<=14;fret++)options.push(fret);
      if(holes<=1)for(const fret of options){const pc=mod(tuning[string]+fret,12);if(started?!allowed.has(pc):pc!==low)continue;frets[string]=fret;next(string+1,true,holes)}
      frets[string]=null;
    })(0,false,0);
  }
  const chosen=[];
  for(const shape of[...found.values()].sort((a,b)=>a.score-b.score)){
    // A shape that differs on one string only, or leaves strings out, is the same idea.
    if(chosen.some(other=>other.frets.filter((fret,i)=>fret!==shape.frets[i]).length<2||shape.frets.every((fret,i)=>fret===null||fret===other.frets[i])))continue;
    chosen.push(shape);if(chosen.length===limit)break;
  }
  return chosen.length?[chosen[0],...chosen.slice(1).sort((a,b)=>a.lowest-b.lowest||a.score-b.score)]:[];
}
const shapeText=frets=>{const wide=frets.some(fret=>fret>9);return frets.map(fret=>fret===null?'x':fret).join(wide?' ':'')};
// Left hand: the bass note. Right hand: the chord, closed. Big chords leave the root to the left hand.
function pianoHands(chord,turn=null,previous=null){
  const left=[48+bassOf(chord).pc],type=typeOf(chord),all=tones(chord);
  const right=(all.length>4?all.filter(tone=>tone.interval!=='1'&&(!type.skip.has(tone.interval)||tone.interval==='9')):all).map(tone=>tone.pc);
  const sorted=[...new Set(right)].sort((a,b)=>mod(a-right[0],12)-mod(b-right[0],12));
  const turns=sorted.map((_,i)=>{const order=[...sorted.slice(i),...sorted.slice(0,i)],notes=[60+order[0]];for(const pc of order.slice(1)){let n=notes.at(-1)+1;while(n%12!==pc)n++;notes.push(n)}return notes});
  if(turn!==null&&turns[turn%turns.length])return{left,right:turns[turn%turns.length],turn:turn%turns.length,turns:turns.length};
  // The turn whose notes lie nearest to the chord before.
  const middle=previous?previous.reduce((a,b)=>a+b,0)/previous.length:67,distance=notes=>(previous?notes.reduce((sum,n)=>sum+Math.min(...previous.map(p=>Math.abs(p-n))),0):0)+Math.abs(notes.reduce((a,b)=>a+b,0)/notes.length-middle);
  const best=turns.reduce((a,b)=>distance(b)<distance(a)?b:a);
  return{left,right:best,turn:turns.indexOf(best),turns:turns.length};
}

/* A progression as the band reads it. Chords are cut at bar lines; the last one fills its bar. */
function timeline(items,key,voicing=()=>undefined){
  const segments=[],total=items.reduce((sum,item)=>sum+item.beats,0),padding=mod(-total,4);let beat=0;
  items.forEach((item,index)=>{
    const chord=item.chord,all=tones(chord);let left=item.beats+(index===items.length-1?padding:0);
    while(left>0){
      const beats=Math.min(left,4-beat%4);
      segments.push({index,name:name(chord),root:chord.root.pc,bass:chord.bass?.pc,tones:all.map(tone=>tone.pc),scale:key.scale.map(step=>step.pc),bar:Math.floor(beat/4),beat,beats,voicing:voicing(index)});
      beat+=beats;left-=beats;
    }
  });
  return{segments,beats:beat,padding};
}

/* What could go here */
const MOVES={major:{0:[4,5,3,1],1:[4,6,3],2:[5,3,1],3:[4,0,1],4:[0,5,3],5:[3,1,4],6:[0,2]},minor:{0:[5,6,3,4],1:[4,6],2:[5,3,6],3:[4,0,6],4:[0,5],5:[2,6,3],6:[0,2,5]}};
function diatonic(degree,key,sevenths){
  const at=offset=>key.scale[(degree+offset)%7],size=offset=>mod(at(offset).pc-at(0).pc,12);
  const [third,fifth,seventh]=[size(2),size(4),size(6)],triad=third===4?'':fifth===6?'°':'m';
  return{root:at(0),bass:null,suffix:!sevenths?triad:third===4?(seventh===11?'maj7':'7'):fifth===6?'m7♭5':'m7'};
}
function suggest({previous=null,current=null,next=null,key,sevenths=false}){
  const make=(root,suffix,bass=null)=>({root:plain(root,key),suffix,bass:bass&&plain(bass,key)}),used=new Set(current?[name(current)]:[]),groups=[];
  const group=(title,list,limit)=>{const items=[];for(const [chord,why]of list){const id=name(chord);if(used.has(id)||items.length>=limit)continue;used.add(id);items.push({chord,name:id,why})}if(items.length)groups.push({title,items})};
  const home=noteName(key.scale[0]),target=next&&!(current&&next.root.pc===current.root.pc&&next.suffix===current.suffix&&!previous)?next:null;

  const after=previous?place(previous.root,key):null,order=[...(after&&!after.shift?MOVES[key.mode][after.degree]:[]),0,3,4,5,1,2,6];
  const homely=[...new Set(order)].map(degree=>[diatonic(degree,key,sevenths),(key.mode==='major'?['Home','Moves away softly','Unsettled, halfway','Opens up','Wants to go home','The minor side of home','Restless, climbs home']:['Home','Tense, sets up the 5th chord','The major side of home','Moves away, darker','Leads home gently','Lifts the mood','Rises back to home'])[degree]]);
  // In a minor key the dominant borrows its major third, so it can pull home.
  if(key.mode==='minor')homely.splice(1,0,[make(key.scale[4],'7'),'Major third: pulls home much harder than the minor one']);
  group('In the key',homely.filter(([chord])=>!previous||name(chord)!==name(previous)),6);

  if(target){
    const to=noteName(target.root)+(isMinor(target)?'m':''),five=above(target.root,[4,7]),dark=isMinor(target);
    group(`Leads to ${name(target)}`,[
      [make(five,'7'),target.root.pc===key.tonic?`Dominant: the strongest pull to ${to}`:`Secondary dominant: borrows the pull to ${to}`],
      [make(above(target.root,[6,11]),'°7'),`Diminished: climbs a half step into ${to}`],
      [make(above(target.root,[1,1]),'7'),`Replaces ${noteName(five)}7: slides down a half step into ${to}`],
      [make(five,dark?'7♭9':'7♯5'),dark?'Altered dominant: darker, for a minor chord':'Augmented dominant: the raised 5th climbs into it'],
      [make(above(target.root,[1,2]),dark?'m7♭5':'m7'),`Starts a two-step approach. Follow it with ${noteName(five)}7`],
      [make(five,'7♯5♯9'),'Altered dominant: the most tension'],
      [make(five,'9sus4'),'The same pull, soft and open']
    ],7);
  }
  if(previous||target){
    const from=previous?bassOf(previous):null,into=target?bassOf(target):null,near=(a,b)=>{const gap=mod(b.pc-a.pc,12);return gap===1||gap===2||gap===10||gap===11},list=[];
    const chords=[...(previous?[previous]:[]),...(target?[target]:[]),...[0,3,4,5,1,2].map(degree=>diatonic(degree,key,false))];
    const walks=notesOf(key).filter(bass=>(from&&into)?near(from,bass)&&near(bass,into)&&from.pc!==into.pc:into?near(bass,into):near(from,bass));
    const scale=new Set(key.scale.map(step=>step.pc));walks.sort((a,b)=>scale.has(b.pc)-scale.has(a.pc));
    for(const bass of walks)for(const chord of chords){
      const base={...chord,bass:null},inside=tones(base).some(tone=>tone.pc===bass.pc);
      if(base.root.pc===bass.pc||(!inside&&(chord!==previous||!scale.has(bass.pc))))continue;
      list.push([make(base.root,base.suffix,bass),`Bass walks ${[from,bass,into].filter(Boolean).map(noteName).join(' → ')}`]);
    }
    // Two chords per bass note keep the list varied.
    const seen={},varied=list.filter(([chord])=>(seen[chord.bass.pc]=(seen[chord.bass.pc]||0)+1)<=2);
    if(from&&into&&from.pc!==into.pc&&![1,6].includes(mod(from.pc-target.root.pc,12)))varied.push([make(target.root,target.suffix,from),`${name(target)} early, while the bass stays on ${noteName(from)}`]);
    if(target){const five=above(target.root,[4,7]);varied.splice(1,0,[make(five,isMinor(target)?'7':'',above(target.root,[6,11])),`Third in the bass: it climbs a half step into ${noteName(target.root)}`])}
    group('Different bass note',varied,5);
  }
  const at=(degree,shift=0)=>note(key.scale[degree].letter,key.scale[degree].pc+shift),still=current||diatonic(0,key,false);
  group('More color',[
    ...(key.mode==='major'?[[make(at(3),'m'),`Borrowed from ${home} minor: sad turn`],[make(at(5,-1),''),`Borrowed from ${home} minor: big and cinematic`],[make(at(6,-1),''),`Borrowed from ${home} minor: rock sound`],[make(at(3),'maj7♯11'),'Lydian: bright and floating'],[make(at(0),'+'),'Augmented: the raised 5th wants to climb']]
      :[[make(at(3),''),'From the Dorian mode: brighter'],[make(at(1,-1),'maj7'),'A half step above home: dark and dramatic'],[make(at(0),''),'Major home: a surprise ending'],[make(at(4),'+'),'Augmented dominant: strong pull home'],[make(at(0),'m(maj7)'),'Home with a mystery ending']]),
    ...(typeOf(still).suffix===''?[[make(still.root,'add9'),`${name({...still,bass:null})} with more shine`]]:typeOf(still).suffix==='m'?[[make(still.root,'m9'),`${name({...still,bass:null})} but deeper`]]:[])
  ],6);
  return groups;
}
// One line about the chord where it stands.
function explain(chord,next,key){
  const type=typeOf(chord),lines=[];
  if(chord.bass)lines.push(bassRole(chord,chord.bass)+'.');
  if(next&&has(chord,'3')&&has(chord,'♭7')&&mod(next.root.pc-chord.root.pc,12)===5)lines.push(next.root.pc===key.tonic?`Pulls home to ${name(next)}.`:`Secondary dominant: pulls to ${name(next)}.`);
  else if(next&&has(chord,'♭5')&&has(chord,'°7','♭3')&&mod(next.root.pc-chord.root.pc,12)===1)lines.push(`Climbs into ${name(next)}.`);
  lines.push(type.about);
  return lines.join(' ');
}
return{GROUPS,TYPES,parse,name,noteName,typeOf,tones,names,bassOf,bassRole,transpose,notesOf,numeral,inKey,pitches,guitarShapes,shapeText,pianoHands,timeline,suggest,explain,semitones:interval=>STEPS[interval][1]};
})();
