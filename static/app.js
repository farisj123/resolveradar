/* ResolveRadar © 2026 Faris Ali Javed */
const $=id=>document.getElementById(id);
const api=async(p,o={})=>{const r=await fetch(p,{headers:{'Content-Type':'application/json'},...o});
  const d=await r.json().catch(()=>({}));return{r,d}};
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let me=null,lastTriage=null,chatStep=0,chatData={};

function clock(){$('clock').textContent=new Date().toLocaleString('en-GB',{weekday:'long',day:'numeric',month:'long',hour:'2-digit',minute:'2-digit'})+' · Nottingham, UK'}
clock();setInterval(clock,30000);

async function stats(){const{d}=await api('/api/stats');
 $('stats').innerHTML=[['Open tickets',d.open],['At SLA risk',d.at_risk],['Self-healed',d.kb_deflections],
  ['Registered users',d.users],['Solved',d.solved],['MTTR (h)',d.mttr_hours??'—']]
  .map(([k,v])=>`<div class="stat"><b>${v}</b>${k}</div>`).join('');
 $('risklabel').textContent=d.at_risk?`${d.at_risk} ticket(s) at breach risk`:'Queue under control';}

async function who(){const{r,d}=await api('/api/me');me=r.ok?d:null;
 if(me)$('authbar').innerHTML=`<span class="auth-user" title="${esc(me.name)} (${esc(me.role)})">${esc(me.name)} (${esc(me.role)})</span> <button class="btn ghost" onclick="signout()">Sign out</button>`;
 loadQueue();loadNotes();}
window.signout=async()=>{await api('/api/signout',{method:'POST',body:'{}'});location.href='/'};

/* Separate auth pages */
function authPage(){const p=location.pathname;if(!['/signup','/signin','/forgot'].includes(p))return;
 const box=$('auth');box.classList.remove('hidden');
 if(p==='/signup')box.innerHTML=`<h2>Create your ResolveRadar account</h2>
  <input id="aName" placeholder="Full name"><input id="aEmail" type="email" placeholder="Email">
  <input id="aPw" type="password" placeholder="Password (8+ characters)">
  <button class="btn" onclick="doSignup()">Sign up</button><div class="out" id="aOut"></div>
  <p class="muted">Already registered? <a href="/signin">Sign in</a></p>`;
 if(p==='/signin')box.innerHTML=`<h2>Sign in to ResolveRadar</h2>
  <input id="aEmail" type="email" placeholder="Email"><input id="aPw" type="password" placeholder="Password">
  <button class="btn" onclick="doSignin()">Sign in</button><div class="out" id="aOut"></div>
  <p class="muted"><a href="/forgot">Forgot password?</a> · <a href="/signup">Create account</a></p>`;
 if(p==='/forgot')box.innerHTML=`<h2>Reset your password</h2>
  <input id="aEmail" type="email" placeholder="Registered email">
  <button class="btn" onclick="doForgot()">Email me a reset code</button>
  <input id="aCode" placeholder="6-digit code"><input id="aPw" type="password" placeholder="New password (8+ characters)">
  <button class="btn" onclick="doReset()">Reset password</button><div class="out" id="aOut"></div>`;
 box.scrollIntoView();}
window.doSignup=async()=>{const{r,d}=await api('/api/signup',{method:'POST',body:JSON.stringify(
 {name:$('aName').value,email:$('aEmail').value,password:$('aPw').value})});
 $('aOut').textContent=r.ok?'Account created — welcome to ResolveRadar.':d.error;if(r.ok)setTimeout(()=>location.href='/',700)};
window.doSignin=async()=>{if(!$('aEmail').value||!$('aPw').value){$('aOut').textContent='Please enter your email and password.';return}
 const{r,d}=await api('/api/signin',{method:'POST',body:JSON.stringify({email:$('aEmail').value,password:$('aPw').value})});
 $('aOut').textContent=r.ok?`Welcome back, ${d.name}.`:d.error;if(r.ok)setTimeout(()=>location.href='/',700)};
window.doForgot=async()=>{const email=$('aEmail').value.trim();
 if(!email){$('aOut').textContent='Please enter your registered email.';$('aEmail').focus();return}
 if(!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)){$('aOut').textContent='Please enter a valid email address.';$('aEmail').focus();return}
 const{r,d}=await api('/api/forgot',{method:'POST',body:JSON.stringify({email})});
 $('aOut').textContent=r.ok?d.message+(d.delivery==='not_configured'?' (Email delivery is not configured on this server yet — contact admin.)':''):(d.error||'Could not send a reset code. Please try again.')};
window.doReset=async()=>{if(!$('aEmail').value.trim()||!$('aCode').value.trim()||!$('aPw').value){
  $('aOut').textContent='Please enter your email, reset code and new password.';return}
 const{r,d}=await api('/api/reset',{method:'POST',body:JSON.stringify(
 {email:$('aEmail').value,code:$('aCode').value,password:$('aPw').value})});
 $('aOut').textContent=r.ok?'Password reset. Please sign in.':d.error;if(r.ok)setTimeout(()=>location.href='/signin',800)};

/* Voice triage */
$('micBtn').onclick=()=>{const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
 if(!SR){$('triageOut').textContent='Voice recognition is not supported in this browser — please type instead. (Chrome/Edge support it.)';return}
 const rec=new SR();rec.lang='en-GB';rec.interimResults=false;
 $('micBtn').textContent='🔴 Listening…';
 rec.onresult=e=>{$('triageText').value=e.results[0][0].transcript;$('micBtn').textContent='🎙 Speak';analyse('voice')};
 rec.onerror=()=>{$('micBtn').textContent='🎙 Speak';$('triageOut').textContent='Microphone blocked or no speech heard. Please allow mic access or type.'};
 rec.start();};

async function analyse(source='web'){const text=$('triageText').value.trim();
 const{r,d}=await api('/api/triage',{method:'POST',body:JSON.stringify({text})});
 if(!r.ok){$('triageOut').textContent=d.error;return}
 lastTriage={...d,source};const c=d.classification;
 $('triageOut').innerHTML=`<b>${esc(c.category)}</b> · ${c.confidence}% confidence · <b>${c.priority}</b> · ${esc(c.assigned_team)} · sentiment ${esc(c.sentiment)} · SLA ${c.sla_hours}h\n${esc(d.reply)}`+
 (d.article?`\n<button class="btn ghost" onclick="deflect(${d.article.id})">✅ That article fixed it — no ticket</button>`:'');}
$('triageBtn').onclick=()=>analyse('web');
window.deflect=async id=>{await api('/api/kb/deflected',{method:'POST',body:JSON.stringify({id})});
 $('triageOut').textContent='🩹 Self-healed. No ticket needed — deflection counted.';stats();};

$('ticketBtn').onclick=async()=>{
 if(!me){$('triageOut').innerHTML='Please <a href="/signin">sign in</a> first so updates reach your registered email.';return}
 const text=$('triageText').value.trim();const title=text.split(/[.!?\n]/)[0].slice(0,90)||'IT issue';
 const{r,d}=await api('/api/tickets',{method:'POST',body:JSON.stringify(
  {title,description:text,source:lastTriage?.source||'web'})});
 if(r.status===409){$('triageOut').innerHTML=`⚠️ Similar open ticket #${d.duplicate_id}: ${esc(d.duplicate_title)}
   <button class="btn ghost" onclick="ticketDifferent()">This is a different issue</button>`;return}
 $('triageOut').textContent=r.ok?`✅ Ticket #${d.id} created · ${d.classification.priority} · ${d.classification.assigned_team} · SLA deadline ${new Date(d.sla_deadline).toLocaleString('en-GB')} · email: ${d.email_delivery}`:d.error;
 stats();loadQueue();loadNotes();};
window.ticketDifferent=async()=>{const text=$('triageText').value.trim();
 const{r,d}=await api('/api/tickets',{method:'POST',body:JSON.stringify(
  {title:text.split(/[.!?\n]/)[0].slice(0,90),description:text,confirm_different:true})});
 $('triageOut').textContent=r.ok?`✅ Ticket #${d.id} created.` : d.error;stats();loadQueue();};

/* Guided chat intake */
const chatQs=['What is not working?','Who is affected — just you, your team, or everyone?','How urgent is it — can you still work?'];
function chatAdd(t,me2){$('chatlog').innerHTML+=`<div class="msg ${me2?'me':'bot'}">${esc(t)}</div>`;
 $('chatlog').scrollTop=99999}
$('chatBtn').onclick=async()=>{const v=$('chatInput').value.trim();if(!v)return;
 chatAdd(v,true);$('chatInput').value='';
 if(chatStep===0){chatData.problem=v;chatStep=1;chatAdd(chatQs[1])}
 else if(chatStep===1){chatData.impact=v;chatStep=2;chatAdd(chatQs[2])}
 else{const text=`${chatData.problem}. Affected: ${chatData.impact}. Urgency: ${v}`;
  $('triageText').value=text;chatStep=0;chatAdd('Thanks — I have analysed it below. Review, then create the ticket.');analyse('chat')}};
$('chatInput').addEventListener('keydown',e=>{if(e.key==='Enter')$('chatBtn').click()});

/* Radar queue */
async function loadQueue(){if(!me)return;const{r,d}=await api('/api/tickets');if(!r.ok)return;
 $('major').innerHTML=d.major_incident_clusters.length?
  `<div class="alert">🚨 Possible major incident: similar open tickets ${d.major_incident_clusters.map(g=>'#'+g.join(', #')).join(' · ')}</div>`:'';
 $('queue').innerHTML=d.tickets.length?d.tickets.map(t=>`<div class="ticket">
  <b>#${t.id} ${esc(t.title)}</b> <span class="tag">${t.priority}</span><span class="tag">${esc(t.status)}</span>
  <span class="tag">${esc(t.category)}</span><span class="tag">${esc(t.team)}</span><span class="tag">via ${esc(t.source)}</span>
  <p class="muted">${esc(t.description)}<br>Owner ${esc(t.owner)} · SLA deadline ${new Date(t.sla_deadline).toLocaleString('en-GB')}</p>
  <div class="row"><span>Risk ${t.risk}%</span><div class="riskbar" style="flex:1"><i style="width:${t.risk}%;background:${t.risk>=70?'#ef4444':t.risk>=40?'#f59e0b':'#2dd4bf'}"></i></div></div>
  ${(me.role!=='user'||['Solved','Closed'].includes(t.status))?
   `<div class="row" style="margin-top:8px">${['Triaging','In Progress','Waiting','Solved'].map(s=>
     me.role==='user'&&s!=='Solved'?'':me.role==='user'?'':`<button class="btn ghost" onclick="setStatus(${t.id},'${s}')">${s}</button>`).join('')}
    ${['Solved','Closed'].includes(t.status)?`<button class="btn ghost" onclick="setStatus(${t.id},'New')">Reopen</button>`:''}</div>`:''}
 </div>`).join(''):'<p class="muted">No tickets yet — try voice triage above.</p>';}
window.setStatus=async(id,status)=>{const create_kb=status==='Solved'&&confirm('Create a knowledge-base article from this solved ticket (self-heal)?');
 const{r,d}=await api(`/api/tickets/${id}/status`,{method:'POST',body:JSON.stringify({status,create_kb})});
 alert(r.ok?`Ticket #${id} → ${status}${d.kb_created?' · KB article created':''}`:d.error);
 stats();loadQueue();loadNotes();};
$('refreshBtn').onclick=()=>{stats();loadQueue()};

/* KB */
async function loadKb(q=''){const{d}=await api('/api/kb?q='+encodeURIComponent(q.trim()));
 if(!d.articles.length){$('kbList').innerHTML='<p class="muted">No matching fixes found. Try different words, or create a ticket above.</p>';return}
 $('kbList').innerHTML=d.articles.map(a=>`<div class="kb"><h3>${esc(a.title)}</h3><p>${esc(a.body)}</p>
 <p class="muted">👍 ${a.helpful} · 🩹 self-healed ${a.deflections}</p>
 <button class="btn ghost" onclick="helpful(${a.id})">Helpful</button>
 <button class="btn ghost" onclick="deflect(${a.id})">This fixed it</button></div>`).join('');}
window.helpful=async id=>{await api('/api/kb/helpful',{method:'POST',body:JSON.stringify({id})});loadKb()};
$('kbBtn').onclick=()=>loadKb($('kbSearch').value);
$('kbSearch').addEventListener('keydown',e=>{if(e.key==='Enter')loadKb($('kbSearch').value)});
let kbTimer;$('kbSearch').addEventListener('input',e=>{clearTimeout(kbTimer);
 kbTimer=setTimeout(()=>loadKb(e.target.value),300)});

/* Notifications + push */
async function loadNotes(){if(!me)return;const{d}=await api('/api/notifications');
 $('notifications').innerHTML=d.notifications.map(n=>`<div class="ticket"><b>${esc(n.title)}</b><br>${esc(n.body)}
 <br><span class="muted">${new Date(n.created_at).toLocaleString('en-GB')}</span></div>`).join('')||'<p class="muted">No notifications yet.</p>';}
$('pushBtn').onclick=async()=>{
 if(!me){alert('Sign in first.');return}
 if(!('serviceWorker'in navigator)||!('PushManager'in window)){alert('Web push not supported here. On iPhone, Add to Home Screen first.');return}
 const perm=await Notification.requestPermission();
 if(perm!=='granted'){alert('Notifications permission not granted.');return}
 const reg=await navigator.serviceWorker.register('/sw.js');
 alert('Notifications enabled on this device. Server push sending needs VAPID keys configured — in-app + email updates still work.');};

stats();who();loadKb();authPage();
/* Keep headline stats current without a manual refresh. */
setInterval(()=>{if(!document.hidden)stats()},15000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)stats()});
