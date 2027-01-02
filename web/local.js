// Takes the place of viewer.py when the viewer is one page without a server: the duel engine runs in the page, as WebAssembly.
// DATA (from release.py): cards, decks, ais, facts, sizes, pics, and `engine`, a gzipped file in base64: the parts named in DATA.parts.
// The same as in viewer.py: table, step, action, question, option, reasons, and what happens for each message of host.c.
// A page can't wait inside the engine for a person. So the engine is stopped at each question, and after the answer it plays the duel again
// up to there. The AI doesn't think during that, all its decisions are known, so it takes a few hundredths of a second.
function engineThread(){
 const PAGES=3328,ROM=0x8000000,RAM=0x2F00000,NET=0xC000000,OWN=0xA000000;let memory,m,module,end=0,job,view,answers,heard,quiet,from,at;
 const io=(call,fd,p,n)=>{if(!n)return 1;if(call==4){if(!quiet)postMessage({b:m.slice(p,p+n)});return 1}
  if(from==0){m.set(job,p);from=1;return 1}if(from==1){m.set(view,p);from=2;return 1}
  if(heard>=answers.length){postMessage({ask:heard});throw 'ask'}
  const a=answers[heard],w=Int32Array.of(a.length,...a);m.set(new Uint8Array(w.buffer).subarray(at,at+n),p);at+=n;
  if(at>=4*w.length){at=0;heard++;if(heard==answers.length&&quiet)quiet=false}return 1};
 onmessage=async e=>{const d=e.data;try{
  if(d.parts){memory=new WebAssembly.Memory({initial:PAGES,maximum:PAGES});m=new Uint8Array(memory.buffer);m.set(d.parts.ram,RAM);m.set(d.parts.net,NET);const v=new DataView(d.parts.rom.buffer,d.parts.rom.byteOffset);
   for(let o=0;o<d.parts.rom.length;){const a=v.getUint32(o,true),n=v.getUint32(o+4,true);m.set(d.parts.rom.subarray(o+8,o+8+n),ROM+a);o+=8+n}
   module=await WebAssembly.compile(d.parts.wasm);postMessage({ready:1});return}
  job=d.job;view=d.view;answers=d.answers;quiet=d.quiet;heard=from=at=0;if(end)m.fill(0,OWN,end);
  const x=new WebAssembly.Instance(module,{env:{memory,io,stopped(){throw 'end'}}});end=x.exports.__heap_base.value;x.exports.start(1)
 }catch(err){if(err!='ask'&&err!='end')postMessage({error:String(err&&err.stack||err)})}};
}
const LOCAL=(()=>{
 const NONE=65535,S=DATA.sizes,C=DATA.cards,name=c=>C[c]?C[c].name:'nothing',cap=t=>t?t[0].toUpperCase()+t.slice(1).toLowerCase():t;
 // ---- A duel's memory, and moves in words ----
 function table(b){const v=new DataView(b.buffer,b.byteOffset),w=o=>v.getUint16(o,true),i=o=>v.getInt32(o,true),many=(o,n)=>Array.from({length:n},(_,k)=>w(o+2*k)),sides=[];
  for(const p of[0,1]){const o=p*0x50A,field=[];
   for(let s=0;s<6;s++){const q=o+0x1A4+s*0x88;if(!b[q+6]){field.push(null);continue}
    field.push({cards:many(q,b[q+6]),energy:many(q+8,b[q+0x20]),tool:w(q+0x22),damage:w(q+0x2C),cond:b[q+0x2E],hp:i(0xAC0+4*(p*6+s)),played:w(q+0x30),gives:Array.from({length:b[q+0x20]},(_,k)=>i(0xAC0+48+4*((p*6+s)*12+k))).map(x=>[x&255,x>>8]),off:i(0xAC0+624+4*(p*6+s))})}
   sides.push({deck:many(o,b[o+0x80]).reverse(),hand:many(o+0x82,b[o+0x102]),discard:many(o+0x104,b[o+0x194]),prizes:b[o+0x1A2],prize:many(o+0x196,b[o+0x1A2]),field,supporter:b[o+0x4D4],attached:b[o+0x4D5],retreated:b[o+0x4D6]})}
  return{sides,turn:i(0xA24),player:i(0xA1C),first:i(0xA20),stadium:w(0xA28),owner:b[0xA2C],winner:i(0xA30)}}
 const say=(k,a,c,card,on)=>{const x=C[card];switch(k){case 0:return'play '+name(card);case 1:return`evolve ${name(on)} into ${name(card)}`;case 2:return`attach ${name(card)} to ${name(on)}`;case 3:return'play '+name(card)+(on!=NONE?' on '+name(on):'');
  case 4:return'retreat for '+name(card);case 5:return`use ${name(card)}'s ${x?.powers[c]?.name||'power'}`;case 6:return'attack with '+(x?.attacks[a]?.name||'another attack');case 7:return`discard ${name(card)} from play`;case 8:return'use the Stadium'}return'end the turn'};
 function action(t,p,act){const k=act&255,a=act>>8&255,c=act>>16&255,s=t.sides[p],f=s.field,top=i=>i<6&&f[i]?f[i].cards.at(-1):NONE,card=k<4&&a<s.hand.length?s.hand[a]:k==4||k==5||k==7?top(a):k==6?top(0):NONE;
  const on=k==1||k==2||k==3&&card!=NONE&&C[card].stage==3?c:k==4||k==5||k==7?a:k==6?0:-1;let text=say(k,a,c,card,k<4&&on>=0?top(on):NONE);
  if(on>=0&&[1,2,3,4,5,7].includes(k)&&[0,1,2,3,4,5].filter(i=>name(top(i))==name(top(on))).length>1)text+=on?` (Bench ${on})`:' (Active)';return{act,text,hand:k<4?a:-1,on}}
 const TITLE=['Choose the Active Pokemon','Choose Pokemon for the Bench','How many cards to draw?','Choose the new Active Pokemon','Choose Energy','Switch with which Pokemon?',"Choose one of the rival's Benched Pokemon","Choose one of the rival's Pokemon",'Choose one of your Pokemon','Choose one of your Benched Pokemon','Choose from the deck','Choose from the discard pile','Choose from the hand','Where to put a damage counter?','Yes or no?','Choose a type','Choose an attack',"Choose from the rival's hand",'Choose an HP number','Choose a Prize card'];
 function option(words,t,h,v){const[p,kind,,,,other]=h,me=t.sides[p],they=t.sides[p^1],src=other?they:me,x={value:v},spot=()=>h[9]>=0&&h[9]<6&&(h[10]==0||h[10]==1)?t.sides[h[10]].field[h[9]]:null,card=pile=>{if(v>=0&&v<pile.length)x.card=pile[v],x.text=name(pile[v])};
  if(kind==0||kind==1)card(me.hand);else if(kind==12)card(src.hand);else if(kind==17)card(they.hand);else if(kind==10)card([...src.deck].reverse());else if(kind==11)card(src.discard);else if(kind==4){if(spot())card(spot().energy)}
  else if([3,5,6,7,8,9,13].includes(kind)&&v>=0&&v<6){const side=[6,7,13].includes(kind)?p^1:p,f=t.sides[side].field[v];if(f)Object.assign(x,{card:f.cards.at(-1),text:name(f.cards.at(-1))+(v?` (Bench ${v})`:' (Active)'),side,slot:v})}
  else if(kind==14){const q=words[0].split('|');x.text=q.length>2?cap(v?q[1]:q[2]):v?'Yes':'No'}else if(kind==15&&v>=0&&v<10)x.text='Grass Fire Water Lightning Psychic Fighting Darkness Metal Dragon Colorless'.split(' ')[v];
  else if(kind==16){const f=spot(),q=C[f?f.cards.at(-1):h[11]]?.attacks[v];if(q)x.text=q.name}else if(kind==19)x.text='Prize '+(v+1);
  x.text??=String(v);return x}
 // ---- The engine, in a thread of its own ----
 let thread,ready,duel=null;
 async function begin(){const raw=Uint8Array.from(atob(DATA.engine),c=>c.charCodeAt(0)),all=new Uint8Array(await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer()),parts={};DATA.engine='';let o=0;
  for(const[k,n]of DATA.parts)parts[k]=all.slice(o,o+=n);LOCAL.parts=parts;await fresh()}
 function fresh(){thread?.terminate();thread=new Worker(URL.createObjectURL(new Blob([`(${engineThread})()`],{type:'text/javascript'})));
  return new Promise((yes,no)=>{thread.onmessage=e=>{if(e.data.ready){thread.onmessage=e=>duel?.hear(e.data);yes()}else no(e.data.error)};thread.onerror=e=>no(e.message);thread.postMessage({parts:LOCAL.parts})})}
 class Duel{
  constructor(setup,forced,human){Object.assign(this,{id:Math.random().toString(36).slice(2),setup,human,forced,answers:[],items:[],before:[],done:'',waiting:false,wake:[],buf:new Uint8Array(0),count:0});this.run(forced,false)}
  run(answers,quiet){this.buf=new Uint8Array(0);const s=this.setup,whole=b=>{const a=new Int32Array(S.brain);a.set(b);return a},job=new Uint8Array(8+8*S.brain+240),v=new DataView(job.buffer);
   v.setUint32(0,s.seed,true);job.set([s.ai[0].level??1,s.ai[1].level??1,3,0],4);job.set(new Uint8Array(whole(s.ai[0].brain).buffer),8);job.set(new Uint8Array(whole(s.ai[1].brain).buffer),8+4*S.brain);job.set(new Uint8Array(Uint16Array.from(s.cards.flat()).buffer),8+8*S.brain);
   const view=Int32Array.of(...this.human,answers.length,s.coach?1:0,...whole(s.coach||s.ai[0].brain));thread.postMessage({job,view:new Uint8Array(view.buffer),answers,quiet})}
  tell(){for(const f of this.wake.splice(0))f()}
  hear(d){if(this.done)return;if(d.error){console.error(d.error);this.done='The duel stopped early: the engine crashed.';this.waiting=false;return this.tell()}
   if(d.ask!=null){this.waiting=true;return this.tell()}
   const b=new Uint8Array(this.buf.length+d.b.length);b.set(this.buf);b.set(d.b,this.buf.length);this.buf=b;
   while(this.buf.length>=8){const[k,n]=new Int32Array(this.buf.slice(0,8).buffer);if(this.buf.length<8+n)break;const x=this.buf.slice(8,8+n);this.buf=this.buf.slice(8+n);this.take(k,x)}}
  take(kind,b){const v=new DataView(b.buffer),i=o=>v.getInt32(o,true),ints=(o,n)=>Array.from({length:n},(_,k)=>i(o+4*k)),shorts=(o,n)=>Array.from({length:n},(_,k)=>v.getInt16(o+2*k,true)),last=()=>this.items.at(-1),known=who=>who==2;
   if(kind==1)this.now=table(b);
   else if(kind==2){if(this.items.length)(last().events??=[]).push(ints(0,4));else this.before.push(ints(0,4))}
   else if(kind==5)this.why=this.reasons(b);
   else if(kind==3){const[p,who,m]=ints(0,3),options=Array.from({length:m},(_,k)=>action(this.now,p,b[12+3*k]|b[13+3*k]<<8|b[14+3*k]<<16));this.items.push({t:'move',p,state:this.now,why:this.why??null,options,asked:who==1,decision:this.answers.length});if(known(who)&&!this.told())return;this.why=null;this.asked=true}
   else if(kind==6){const[p,act]=ints(0,2),x=action(this.now,p,act);if(this.asked)last().act=x;else{this.items.push({t:'move',p,state:this.now,why:this.why??null,act:x,decision:this.answers.length});this.answers.push([act])}this.why=null;this.asked=false}
   else if(kind==9)this.words=[0,96].map(o=>{let s='';for(;o<b.length&&b[o];o++)s+=String.fromCharCode(b[o]);return s});
   else if(kind==4)this.ask=[ints(0,14),shorts(56,i(8))];
   else if(kind==7){const[h,list]=this.ask,n=h[2],who=h[12],scores=ints(0,b.length-2*h[13]>>2),idea=shorts(b.length-2*h[13],h[13]),q=this.words[0],x={t:'choice',p:h[0],kind:h[1],state:this.now,title:q?cap(q.split('|')[0]).replace('pokemon','Pokemon'):this.words[1]&&h[1]==14?`Use ${this.words[1]}?`:TITLE[h[1]]||'Choose',options:list.map(v=>option(this.words,this.now,h,v)),least:h[3],most:h[4],scores:scores.length==n?scores:[],asked:who==1,decision:this.answers.length};
    if(who==1)x.idea=idea,this.items.push(x);else if(who){this.items.push(x);if(!this.told())return;x.picks=this.answers.at(-1)}else{this.answers.push(idea);x.picks=idea;this.items.push(x)}}
   else if(kind==8){this.items.push({t:'end',state:this.now,p:this.now.winner});this.done='end'}
   if(this.items.length==1&&this.before.length)this.items[0].before=this.before;this.tell()}
  reasons(b){const v=new DataView(b.buffer),i=o=>v.getInt32(o,true),now=this.now,p=now.player,who=i(0),F=S.facts,out={coach:!!who,plays:action(now,p,i(4)),rule:0,lines:[],net:+((who?this.setup.coach:this.setup.ai[p].brain)[S.judge]<0)};
   for(let n=i(12),k=0;k<n;k++){const o=16+k*S.why,[score,first,guesses,ends,steps]=[0,4,8,12,16].map(q=>i(o+q));if(!guesses)continue;
    out.lines.push({score,first,text:action(now,p,first).text,ends,stop:k==n-1,line:Array.from({length:steps},(_,j)=>{const q=o+20+S.step*j;return say(b[q],b[q+1],b[q+2],v.getUint16(q+4,true),v.getUint16(q+6,true))}),worth:Array.from({length:F+1},(_,j)=>i(o+20+S.steps*S.step+4*j))})}
   out.lines.sort((a,b)=>b.score-a.score);return out}
  allowed(x,a){return x.t=='move'?a.length==1&&(a[0]==9||x.options.some(o=>o.act==a[0])):a.length>=x.least&&a.length<=x.most&&new Set(a).size==a.length&&a.every(v=>x.options.some(o=>o.value==v))}
  // A decision that was known from the start. Online it may come from the other page, so it is checked
  told(){const a=this.forced[this.answers.length];if(this.setup.people&&!this.allowed(this.items.at(-1),a)){this.done='The duel stopped: a move in it is not allowed.';this.waiting=false;this.tell();return false}this.answers.push(a);return true}
  answer(k,a){const x=this.items.at(-1);if(!this.waiting||k!=this.answers.length)return false;const ok=this.allowed(x,a);
   if(ok){this.waiting=false;if(x.t=='choice')x.picks=a;this.answers.push(a);this.run(this.answers.slice(),true)}return ok}
 }
 const about=x=>({id:x.id,seed:x.setup.seed,decks:x.setup.decks,ais:x.setup.ai.map(a=>a.name),human:x.human,forced:x.forced.length,people:x.setup.people||'',names:x.setup.names,open:!!x.setup.open});
 async function start(setup,forced,human){if(duel){const busy=!duel.waiting&&duel.done!='end';duel.done='stopped';duel.tell();duel=null;if(busy)await fresh()}duel=new Duel(setup,forced,human);return about(duel)}
 const calls={
  '/cards':()=>C,'/setup':()=>({decks:DATA.decks.map(d=>d.name),kinds:DATA.decks.map(d=>d.kind),ais:DATA.ais.map(({id,name})=>({id,name})),facts:DATA.facts,lists:DATA.decks.map(d=>d.cards),engine:DATA.engineId,now:duel&&duel.done!='stopped'?[about(duel)]:[]}),
  '/items':async q=>{const x=duel,a=+q.get('from');if(!x||x.id!=q.get('id'))return{gone:true};if(x.items.length<=a+1&&!x.done&&!(x.waiting&&x.items.length>a&&!q.has('seen')))await new Promise(f=>{x.wake.push(f);setTimeout(f,2000)});return{items:x.items.slice(a,a+40),more:x.items.length>a+40,waiting:x.waiting,done:x.done}},
  '/new':d=>{if(d.people){const L=d.cards?d.cards.map((c,i)=>({name:d.decks[i],cards:c})):d.decks.map(i=>DATA.decks[i]),ai=DATA.ais.find(a=>a.id=='original');
    return start({people:d.people,open:!!d.open,names:d.names,seed:(+d.seed>>>0)||1+Math.floor(Math.random()*4294967294),cards:L.map(x=>x.cards),decks:L.map(x=>x.name.toUpperCase()),ai:[ai,ai],coach:null},d.answers||[],[1,1])}
   const pick=i=>DATA.decks[/^\d+$/.test(i)&&+i<DATA.decks.length?+i:Math.floor(Math.random()*DATA.decks.length)],decks=d.decks.map(pick),ai=d.ais.map(x=>DATA.ais.find(a=>a.id==x)||DATA.ais[0]);return start({seed:(+d.seed>>>0)||1+Math.floor(Math.random()*4294967294),cards:decks.map(x=>x.cards),decks:decks.map(x=>x.name.toUpperCase()),ai,coach:DATA.ais[0].brain},[],[+(d.you===0),+(d.you===1)])},
  '/answer':d=>({ok:!!duel&&duel.id==d.id&&duel.answer(d.decision,d.picks)}),
  '/again':d=>start(duel.setup,duel.answers.slice(0,d.decision),duel.setup.people?[1,1]:[+(d.you===0),+(d.you===1)]),
  '/flag':d=>{const x=duel,a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify({note:String(d.note||'').slice(0,2000),item:x.items[d.item],answers:x.answers,human:x.human,setup:x.setup,version:DATA.version})],{type:'application/json'}));a.download='rspk-html-battler-'+new Date().toISOString().slice(0,19).replace(/:/g,'-')+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),9e3);return{ok:true}}};
 const call=async(path,d)=>{ready??=begin();await ready;const u=new URL(path,'http://x');return structuredClone(await calls[u.pathname](d||u.searchParams))};
 call.card=id=>DATA.pics?`cards/${id}.${DATA.pics}`:`https://images.pokemontcg.io/${id.replace('-','/')}.png`;
 call.duel=()=>duel;return call})();
