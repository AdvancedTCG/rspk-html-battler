// Two people, each in their own browser. There is no game server: both pages play the same duel, and only send each other their decisions.
// The same start number and the same decisions give the same duel, so each page works out everything by itself. That also means that each page
// knows the whole duel, and only hides the rival's cards. Good for friends, no protection against someone who changes the page.
// The pages find each other through the free PeerJS service with a short code, or with two long texts that the players send each other.
// After that they are connected directly (WebRTC), or through a relay of PeerJS when a network doesn't allow that.
// Uses from viewer.html: $, get, post, keep, SETUP, D, items, waiting, done, open_, deckOf, draw
const NET=(()=>{
 const SERVICE=JSON.parse(keep('battler-service')||'{}'),PREFIX='rspk-html-battler-',LETTERS='ABCDEFGHJKMNPQRSTUVWXYZ23456789',VERSION=1;
 // SERVICE: empty is the free PeerJS service. For an own PeerServer: {host:'example.org',port:443,path:'/',secure:true}
 const ICE={iceServers:[{urls:['stun:stun.l.google.com:19302','stun:stun.cloudflare.com:3478']},{urls:['turn:eu-0.turn.peerjs.com:3478','turn:us-0.turn.peerjs.com:3478'],username:'peerjs',credential:'peerjsp'}]};
 const luck=n=>Array.from(crypto.getRandomValues(new Uint32Array(n)),x=>LETTERS[x%LETTERS.length]).join(''),number=()=>crypto.getRandomValues(new Uint32Array(1))[0],clean=s=>String(s??'').replace(/[\p{C}\s]+/gu,' ').trim().slice(0,20),wait=ms=>new Promise(r=>setTimeout(r,ms));
 // R: the room. duel: {id, seat, setup, g, log, over}. g counts the times that a decision was taken back. log: {a: decision, h: how the table looked, s: whose}
 let R=null,pc=null,dc=null,conn=null,finder=null,tries=0,running='',given=-1,begun=0;
 const on=()=>dc?.readyState=='open',send=m=>{if(on())dc.send(JSON.stringify(m))};
 const store=()=>{try{R?.duel&&!R.duel.over?sessionStorage.battler=JSON.stringify({host:R.host,code:R.code,token:R.token,other:R.other,rival:R.rival,duel:R.duel}):sessionStorage.removeItem('battler')}catch(e){}};
 const kept=()=>{try{return JSON.parse(sessionStorage.battler||'null')}catch(e){return null}};
 function room(host,code,old){close();R={host,code,token:old?.token||luck(16),other:old?.other||'',rival:old?.rival||'',duel:old?.duel||null,mine:null,theirs:null,say:'',met:false};tries=0;show()}
 function close(){const was=R;R=null;begun++;unlink();finder?.destroy();finder=null;if(was)running=''}
 function unlink(){const p=pc,c=dc,k=conn;pc=dc=conn=null;try{k?.close();c?.close();p?.close()}catch(e){}}
 function tell(t,bad){if(R){R.say=t;R.bad=!!bad}show()}

 // ---- The connection ----
 function watch(p){pc=p;p.addEventListener('connectionstatechange',()=>{if(p!=pc)return;if(p.connectionState=='failed'||p.connectionState=='closed')lost();else if(p.connectionState=='disconnected'&&on())tell('The connection is shaky…');else if(p.connectionState=='connected'&&R?.met)tell('')})}
 function use(c){dc=c;c.onopen=()=>{if(c==dc)hello()};c.onmessage=e=>{if(c==dc)hear(e.data)};c.addEventListener('close',()=>{if(c==dc)lost()})}
 function line(mine){unlink();const p=new RTCPeerConnection(ICE);watch(p);if(mine)use(p.createDataChannel('duel'));else p.ondatachannel=e=>{if(p==pc)use(e.channel)};return p}
 // Everything about the way to this PC goes in one message, so wait until the browser has collected it
 const whole=async p=>{await Promise.race([wait(4000),new Promise(r=>{const f=()=>p.iceGatheringState=='complete'&&r();p.addEventListener('icegatheringstatechange',f);f()})]);return{type:p.localDescription.type,sdp:p.localDescription.sdp}};
 async function offer(){const p=line(true);await p.setLocalDescription(await p.createOffer());return whole(p)}
 async function reply(o){const p=line(false);await p.setRemoteDescription(o);await p.setLocalDescription(await p.createAnswer());return whole(p)}
 function lost(){if(!R)return;unlink();R.met=false;R.theirs=null;if(!R.code)return tell('The connection is lost. Use "Connect with two texts" again, and the duel goes on where it was.',true);
  if(R.host)tell(`The connection is lost. Waiting for ${R.rival||'your friend'} to come back…`,true);else{tell('The connection is lost. Trying again…',true);again(R)}}
 async function again(r){if(tries++>60)return tell("The connection didn't come back. Leave the room and join again.",true);await wait(Math.min(1500*tries,8000));if(R==r&&!on()&&!r.host)join(r)}

 // ---- Finding each other with a code ----
 const NOSERVICE='The code service can\'t be reached. Check your internet connection, or use "Connect with two texts" below.',find=(id,token)=>new Peer(PREFIX+id,{...SERVICE,token,config:ICE,debug:0});
 // PeerJS made the connection. From here on it is used like one from the two texts
 function take(c,failed){unlink();conn=c;let open=false;const end=()=>{if(conn==c&&!open){open=true;conn=null;try{c.close()}catch(e){}failed()}};c.on('open',()=>{if(conn!=c)return;open=true;watch(c.peerConnection);use(c.dataChannel);hello()});c.on('error',end);c.on('close',end);setTimeout(end,30000)}
 function host(r){let open=false;const p=finder=find(r.code,r.token),mine=()=>R==r&&finder==p,waiting=()=>tell(r.duel?`Waiting for ${r.rival||'your friend'} to come back…`:'Waiting for your friend to join…');
  p.on('open',()=>{open=true;if(mine()&&!on())waiting()});
  p.on('connection',c=>{if(!mine())return c.close();const t=String(c.metadata?.token||'');if(t!=r.other&&(on()||conn)){c.on('open',()=>{c.dataChannel.send('{"t":"full"}');setTimeout(()=>c.close(),1000)});return}
   r.other=t;tell('Your friend is here. Connecting…');take(c,waiting)});
  const retry=async()=>{await wait(4000);if(!mine())return;if(p.destroyed)host(r);else if(p.disconnected)p.reconnect()};
  p.on('error',e=>{if(!mine()||!p.destroyed)return;if(e.type=='unavailable-id'&&!r.duel&&!open){r.code=luck(8);host(r);return show()}if(!on()&&!r.duel&&!tries++)tell(NOSERVICE,true);retry()});p.on('disconnected',()=>{if(mine()&&!p.destroyed)retry()})}
 function join(r){finder?.destroy();let over=false;const p=finder=find(luck(16),luck(16)),no=t=>{if(over||R!=r||finder!=p)return;over=true;unlink();p.destroy();r.duel?again(r):tell(t,true)};tell(r.duel?'The connection is lost. Trying again…':'Looking for your friend…');
  p.on('open',()=>{if(R==r&&finder==p)take(p.connect(PREFIX+r.code,{metadata:{token:r.token},serialization:'raw',reliable:true}),()=>no("You found each other, but your networks don't allow a connection. Another network often helps, such as a phone's hotspot."))});
  p.on('error',e=>{if(!on())no(e.type=='peer-unavailable'?'Nobody is waiting with that code. Check the code, and that your friend still has the page open.':NOSERVICE)})}

 // ---- Finding each other with two texts, without any service ----
 const pipe=async(b,s)=>new Uint8Array(await new Response(new Blob([b]).stream().pipeThrough(s)).arrayBuffer());
 const pack=async o=>'RSPK'+btoa(String.fromCharCode(...await pipe(JSON.stringify(o),new CompressionStream('deflate-raw')))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
 const unpack=async(t,type)=>{t=t.replace(/\s+/g,'');if(!/^RSPK[\w-]{50,20000}$/.test(t))throw'This is not the whole text. Copy all of it, from RSPK to the end.';let o;try{o=JSON.parse(new TextDecoder().decode(await pipe(Uint8Array.from(atob(t.slice(4).replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0)),new DecompressionStream('deflate-raw'))))}catch(e){throw'The text is damaged. Copy it again.'}
  if(o.type!=type)throw type=='offer'?'This is an answer. Paste it under "You invite" instead.':'This is an invitation. Paste it under "You were invited" instead.';return o};

 // ---- What the two pages say to each other ----
 function hello(){tries=0;send({t:'hello',v:VERSION,engine:SETUP.engine,name:R.name=(R.duel&&!R.duel.over&&R.duel.setup.names[R.duel.seat])||clean($('name').value)||(R.host?'Player 1':'Player 2'),duel:R.duel&&!R.duel.over?R.duel:null})}
 const deckOk=c=>Array.isArray(c)&&c.length==60&&c.every(x=>Number.isInteger(x)&&x>=0&&x<CARDS.length),logOk=l=>Array.isArray(l)&&l.length<5000&&l.every(x=>x&&Array.isArray(x.a)&&x.a.length<=128&&x.a.every(Number.isInteger)&&(x.s==0||x.s==1));
 const setupOk=s=>s&&Number.isInteger(s.seed)&&s.seed>0&&s.seed<2**32&&s.cards?.length==2&&s.cards.every(deckOk)&&s.decks?.length==2&&s.names?.length==2,tidy=s=>({seed:s.seed,cards:s.cards,decks:s.decks.map(x=>String(x).slice(0,60)),names:s.names.map(clean)});
 function hear(raw){let m;try{m=JSON.parse(raw)}catch(e){return}if(!R||!m)return;const d=R.duel,now=d&&!d.over&&m.g===d.g;
  if(m.t=='full'){const r=R;R=null;show('Somebody else has already joined with that code.');if(r)unlink();finder?.destroy();finder=null}
  else if(m.t=='hello'){if(m.v!=VERSION||m.engine!=SETUP.engine){const r=R;send({t:'version'});return setTimeout(()=>{if(R==r){const t='You have different versions of the battler. Both of you need the newest download.';close();R=null;show(t)}},300)}
   R.rival=clean(m.name)||'Your friend';if(R.rival==R.name)R.rival+=' (rival)';R.met=true;tell('');const o=m.duel;
   if(o&&setupOk(o.setup)&&logOk(o.log)&&(o.seat==0||o.seat==1)&&Number.isInteger(o.g)){const mine=d&&!d.over?d:null;
    if(!mine||mine.id!=o.id&&!R.host||mine.id==o.id&&(o.g>mine.g||o.g==mine.g&&o.log.length>mine.log.length)){const same=mine?.id==o.id&&mine.g==o.g;R.duel={id:String(o.id).slice(0,40),seat:1-o.seat,setup:tidy(o.setup),g:o.g,log:o.log,over:false};store();if(!same||running!=o.id+o.g)begin();else pump()}}
   if(R.duel&&!R.duel.over&&running!=R.duel.id+R.duel.g)begin();if(R.mine)send({t:'ready',deck:R.mine,luck:R.luck});show();draw_()}
  else if(m.t=='version')hear(JSON.stringify({t:'hello',v:-1}));
  else if(m.t=='ready'){R.theirs=m.deck&&deckOk(m.deck.cards)?{name:String(m.deck.name).slice(0,60),cards:m.deck.cards}:null;R.luck2=m.luck>>>0;show();both()}
  else if(m.t=='start'&&!R.host&&setupOk(m.setup)){R.duel={id:String(m.id).slice(0,40),seat:1,setup:tidy(m.setup),g:0,log:[],over:false};begin()}
  else if(m.t=='move'&&now&&m.k===d.log.length&&logOk([{a:m.a,s:0}])){d.log.push({a:m.a,h:m.h,s:1-d.seat});store();pump()}
  else if(m.t=='back'&&now&&d.log[m.k]?.s===1-d.seat)banner(`${R.rival} asks to take back a move (turn ${turnOf(m.k)}).`,[['Allow',()=>{if(R?.duel!=d||d.over||d.g!=m.g)return;d.g++;d.log.length=m.k;send({t:'rewind',g:d.g,k:m.k});begin()}],['No',()=>send({t:'no'})]]);
  else if(m.t=='no')banner(`${R.rival} doesn't want to take that back.`,[['OK']]);
  else if(m.t=='rewind'&&d&&!d.over&&m.g===d.g+1&&Number.isInteger(m.k)&&d.log[m.k]?.s===d.seat){d.g++;d.log.length=m.k;begin()}
  else if(m.t=='quit'&&d&&!d.over){over();halt(`${R.rival} gave up, so you win.`)}
  else if(m.t=='broken'&&d&&!d.over){over();halt(BROKEN)}
  else if(m.t=='bye'){const n=R.rival,was=d&&!d.over&&running;if(d&&!d.over)over();close();R=null;if(was)halt(`${n} left.`);show(`${n} left the room.`)}}
 const turnOf=k=>items.find(x=>x.decision==k)?.state.turn??'?',BROKEN='The two pages no longer agree about the duel, so it stopped. You can start a new one from the room.';
 function both(){if(!R.host||!R.mine||!R.theirs||!on())return;const setup={seed:(R.luck^R.luck2)>>>0||1,cards:[R.mine.cards,R.theirs.cards],decks:[R.mine.name,R.theirs.name],names:[R.name,R.rival]},id=luck(12);R.duel={id,seat:0,setup,g:0,log:[],over:false};send({t:'start',id,setup});begin()}

 // ---- The duel ----
 async function begin(){const r=R,d=r.duel,n=++begun;r.mine=r.theirs=null;running=d.id+d.g;given=d.log.length-1;store();banner();polling++;
  const a=await post('/new',{people:'online',...d.setup,answers:d.log.map(x=>x.a)});if(n!=begun||R!=r)return;open_({...a,seat:d.seat},d.log.length);show()}
 // A short number for how the table looks. Both pages must find the same one
 function look(x){let h=2166136261;const f=v=>{h=Math.imul(h^(v&65535),16777619)},s=x.state;f(s.turn);f(s.stadium);f(x.p);for(const q of s.sides){for(const l of[q.deck,q.hand,q.discard,q.prize]){f(l.length);l.forEach(f)}for(const m of q.field)if(!m)f(7);else{m.cards.forEach(f);m.energy.forEach(f);f(m.tool);f(m.damage);f(m.cond)}}return h>>>0}
 const asks=()=>{const x=items.at(-1);return D?.people=='online'&&R?.duel&&!R.duel.over&&running==R.duel.id+R.duel.g&&waiting&&x?.asked&&!x.act&&!x.picks?x:null};
 // Gives the engine the decisions that came from the other page
 async function pump(){const x=asks(),d=R?.duel,l=x&&d.log[x.decision];if(!l||x.decision<=given)return;given=x.decision;if(l.s!=x.p||l.h!=null&&l.h!=look(x))return broken();waiting=false;const r=await post('/answer',{id:D.id,decision:x.decision,picks:l.a});if(!r.ok&&R?.duel==d)broken()}
 function mine(x,v){const d=R?.duel;if(asks()!=x||x.p!=d.seat||x.decision!=d.log.length)return false;given=x.decision;const l={a:[...v],h:look(x),s:d.seat};d.log.push(l);store();send({t:'move',g:d.g,k:x.decision,a:l.a,h:l.h});return true}
 function over(){if(R?.duel){R.duel.over=true;store();show()}}
 function halt(t){polling++;waiting=false;done=t;banner(t,[['Back to the room',lobby],['Look at the duel']]);draw_()}
 function broken(){send({t:'broken'});over();halt(BROKEN)}
 const draw_=()=>{if(D&&!$('duel').hidden&&items.length)draw()};
 function lobby(){$('duel').hidden=true;$('start').hidden=false;$('back').hidden=true;banner();mode('online');show()}
 function leave(){if(D?.people!='online')return false;if(!R?.duel||R.duel.over)return lobby(),true;
  banner(`Give up this duel${R.rival?' against '+R.rival:''}?`,[['Give up',()=>{send({t:'quit'});over();polling++;lobby()}],['Play on']]);return true}
 function back(k){if(!on())return banner('Not connected at the moment.',[['OK']]);send({t:'back',g:R.duel.g,k});banner(`Asked ${R.rival}. You can play on until there is an answer.`,[['OK']])}
 function banner(t,buttons=[]){const b=$('banner');b.hidden=!t;if(!t)return;b.innerHTML=`<span>${esc(t)}</span>`;for(const[n,f]of buttons){const k=document.createElement('button');k.textContent=n;k.onclick=()=>{b.hidden=true;f?.()};b.append(k)}}

 // ---- The room on the start page ----
 function show(t){const r=R,met=!!r?.met&&on(),old=!r&&kept();$('meet').hidden=!!r&&!r.text;$('bycode').hidden=!!r;$('room').hidden=!r;$('resume').hidden=!old?.duel;if(old?.duel)$('resume').textContent=`Go on with the duel against ${old.rival||'your friend'}`;
  $('netsay').textContent=r?r.say:t||'';$('netsay').className=(r?r.bad:t)?'down':'soft';if(!r){$('status').textContent='';return}
  $('invite').hidden=met||!r.host||!r.code;$('code').textContent=r.code.replace(/(....)/,'$1 ');$('table2').hidden=!met;
  $('with').textContent=r.rival?`You are connected with ${r.rival}.`:'';$('ready').textContent=r.mine?'Not ready yet':'Ready';$('d2').disabled=!!r.mine;
  $('they').textContent=r.theirs?`${r.rival} is ready.`:r.mine?`Waiting until ${r.rival} is ready…`:`Pick a deck, then press Ready. The duel starts when you are both ready.`;
  const s=$('status');s.textContent=D?.people=='online'?met&&!r.say?`Connected with ${r.rival}`:r.say||'':'';s.className=met?'soft':'down'}
 const copy=(t,b)=>navigator.clipboard?.writeText(t).then(()=>{const w=b.textContent;b.textContent='Copied';setTimeout(()=>b.textContent=w,1500)},()=>{});
 const able=()=>typeof RTCPeerConnection!='undefined'||(show("This browser can't make direct connections. Try Chrome, Edge or Firefox."),false);
 $('host').onclick=()=>{if(able()){room(true,luck(8));tell('Getting a code ready…');host(R)}};
 $('join').onsubmit=e=>{e.preventDefault();const c=$('joincode').value.toUpperCase().replace(/[^A-Z0-9]/g,'');if(c.length!=8)return show('A code has 8 letters and numbers.');if(able()){room(false,c);tell('Looking for your friend…');join(R)}};
 $('copy').onclick=e=>copy(R.code,e.target);$('leave').onclick=()=>{send({t:'bye'});if(R.duel)over();const w=finder;finder=R=null;begun++;running='';setTimeout(()=>{w?.destroy();if(!R)unlink()},300);try{sessionStorage.removeItem('battler')}catch(e){}for(const i of[1,2,3,4])$('text'+i).value='';show()};
 $('ready').onclick=()=>{if(R.mine)R.mine=null;else{const i=+deckOf('d2');R.mine={name:SETUP.decks[i],cards:SETUP.lists[i]};R.luck=number()}send({t:'ready',deck:R.mine,luck:R.luck});show();both()};
 $('resume').onclick=()=>{const o=kept();if(!o||!able())return;room(o.host,o.code,o);if(!o.code)return lost();tell('Connecting again…');R.host?host(R):join(R)};
 const text=async(host,f)=>{if(!able())return;try{await f()}catch(e){if(typeof e!='string')console.error(e);const t=typeof e=='string'?e:"That didn't work. Start again with a new invitation.";R?tell(t,true):show(t)}};
 const fresh=host=>{const o=R&&!R.code?R:kept();if(!R||R.code||R.host!=host)room(host,'',o?.duel&&!o.duel.over?o:null);R.text=true};
 $('make').onclick=()=>text(true,async()=>{fresh(true);tell('Making the invitation…');$('text1').value=await pack(await offer());tell('Send the first text to your friend, and paste the answer in the second box.')});
 $('text2').oninput=()=>text(true,async()=>{if(!$('text2').value.trim())return;const o=await unpack($('text2').value,'answer');if(!pc||pc.signalingState!='have-local-offer')throw'Make a new invitation first.';await pc.setRemoteDescription(o);tell('Connecting…');slow(pc)});
 $('text3').oninput=()=>text(false,async()=>{if(!$('text3').value.trim())return;const o=await unpack($('text3').value,'offer');fresh(false);tell('Making the answer…');$('text4').value=await pack(await reply(o));tell('Send the answer back to your friend. You are connected as soon as they paste it.')});
 const slow=async p=>{await wait(25000);if(p==pc&&!on()&&R)tell("No connection. Both texts must be from the same try. If they were, your networks don't allow it: another network often helps, such as a phone's hotspot.",true)};
 for(const[b,t]of[['copy1','text1'],['copy4','text4']])$(b).onclick=e=>$(t).value&&copy($(t).value,e.target);
 addEventListener('pagehide',()=>{if(R&&(!R.duel||R.duel.over))send({t:'bye'})});
 return{kept,pump,mine,leave,back,over,lobby,banner,show,live:()=>!!R?.duel&&!R.duel.over}})();
