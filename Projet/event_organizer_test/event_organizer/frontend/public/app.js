const API='/api';let token=localStorage.getItem('token')||'';let currentUser=JSON.parse(localStorage.getItem('user')||'null');let calendar;let cachedEvents=[];const $=id=>document.getElementById(id);function msg(t){$('message').textContent=t}function escapeHTML(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
async function request(path,options={}){
 const url=API+path;
 let r;
 try {r=await fetch(url,{...options,headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{}),...(options.headers||{})}})}
 catch(e){throw Error('Connexion impossible vers '+url+' : '+e.message)}
 if(r.status===204)return null;
 const contentType=r.headers.get('content-type')||'';
 const raw=await r.text();
 if(!contentType.includes('application/json')){
  throw Error('Réponse non JSON ('+r.status+') sur '+url+'. Vérifier la Gateway et les journaux Docker. Début : '+raw.slice(0,90).replace(/\s+/g,' '));
 }
 let data;try{data=JSON.parse(raw)}catch{throw Error('JSON invalide ('+r.status+') sur '+url)}
 if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail||data));
 return data;
}
function show(id){for(const x of ['auth','forgot','reset','agenda','friends','invitations','profile'])$(x).hidden=x!==id;if(id==='agenda')loadEvents();if(id==='friends')loadFriends();if(id==='invitations')loadInvitations();if(id==='profile')loadProfile()}
async function auth(mode){try{const data={email:$('email').value,password:$('password').value,name:$('name').value};if(mode==='register'){await request('/users/register',{method:'POST',body:JSON.stringify(data)});msg('Compte créé. Connectez-vous.');return}const res=await request('/users/login',{method:'POST',body:JSON.stringify(data)});token=res.access_token;currentUser=res.user;localStorage.setItem('token',token);localStorage.setItem('user',JSON.stringify(currentUser));show('agenda');msg('Connexion réussie')}catch(e){msg(e.message)}}
function logout(){token='';currentUser=null;localStorage.removeItem('token');localStorage.removeItem('user');show('auth')}
async function loadEvents(){
 const results=await Promise.allSettled([
  request('/events/events'),request('/events/events/private/mine'),request('/registrations/registrations/me')
 ]);
 const [publicEvents,mine,participations]=results.map(r=>r.status==='fulfilled'&&Array.isArray(r.value)?r.value:[]);
 const joined=await Promise.all(participations.map(async r=>{try{return await request('/events/events/'+r.event_id)}catch{return null}}));
 cachedEvents=[...new Map([...publicEvents,...mine,...joined.filter(Boolean)].map(e=>[e.id,e])).values()];
 const list=$('eventList');list.replaceChildren();
 for(const e of cachedEvents){
  const div=document.createElement('article');div.className='card';
  div.innerHTML=`<span class="tag">${escapeHTML(e.visibility==='private'?'Privé':'Public')}</span><h3>${escapeHTML(e.title)}</h3><p>${escapeHTML(e.category)} · ${escapeHTML(e.location)}</p><p>${new Date(e.start_at).toLocaleString('fr-FR')}</p><p>${escapeHTML(e.description)}</p>`;
  const actions=document.createElement('div');actions.className='actions';
  const button=(label,fn)=>{const b=document.createElement('button');b.textContent=label;b.onclick=fn;actions.append(b)};
  button('Participer',()=>perform('/registrations/registrations/'+e.id,'POST',null,loadEvents));
  button('Se désinscrire',()=>perform('/registrations/registrations/'+e.id,'DELETE',null,loadEvents));
  button('Voir les participants',()=>showParticipants(e.id));
  button('Mes disponibilités',()=>editSlots(e.id));
  button('Voir les créneaux',()=>viewSlots(e.id));
  button('Discussion et propositions',()=>openSocial(e.id));
  if(String(e.organizer_id)===String(currentUser?.id)){
   button('Inviter un ami',()=>inviteFriend(e.id));button('Ajouter un coorganisateur',()=>addCoorganizer(e.id));
   button('Modifier',()=>editEvent(e));button('Supprimer',()=>{if(confirm('Supprimer cet événement ?'))perform('/events/events/'+e.id,'DELETE',null,loadEvents)});
  }
  div.append(actions);list.append(div);
 }
 renderEventCalendar();
 const failed=results.map((r,i)=>r.status==='rejected'?['événements publics','mes événements','participations'][i]:null).filter(Boolean);
 if(failed.length)msg('Calendrier affiché, mais certaines données sont indisponibles : '+failed.join(', '));
}
function renderEventCalendar(){
 const root=$('calendar');if(!root)return;
 if(calendar){calendar.destroy();calendar=null}
 if(window.FullCalendar?.Calendar){
  try{calendar=new FullCalendar.Calendar(root,{initialView:'dayGridMonth',locale:'fr',height:'auto',events:cachedEvents.map(e=>({title:e.title,start:e.start_at,end:e.end_at}))});calendar.render();return}
  catch(err){console.warn('FullCalendar indisponible, calendrier de secours activé',err)}
 }
 // Calendrier autonome : fonctionne même sans accès au CDN FullCalendar.
 root.replaceChildren();let cursor=new Date();cursor.setDate(1);
 const heading=document.createElement('div');heading.className='calendar-toolbar';
 const prev=document.createElement('button');prev.textContent='‹';prev.type='button';
 const next=document.createElement('button');next.textContent='›';next.type='button';
 const title=document.createElement('strong');heading.append(prev,title,next);root.append(heading);
 const grid=document.createElement('div');grid.className='fallback-calendar';root.append(grid);
 function draw(){grid.replaceChildren();title.textContent=cursor.toLocaleDateString('fr-FR',{month:'long',year:'numeric'});
  for(const name of ['Lun','Mar','Mer','Jeu','Ven','Sam','Dim']){const cell=document.createElement('div');cell.className='calendar-weekday';cell.textContent=name;grid.append(cell)}
  const offset=(cursor.getDay()+6)%7;const days=new Date(cursor.getFullYear(),cursor.getMonth()+1,0).getDate();
  for(let i=0;i<offset;i++){const blank=document.createElement('div');blank.className='calendar-day empty';grid.append(blank)}
  for(let day=1;day<=days;day++){const cell=document.createElement('div');cell.className='calendar-day';const num=document.createElement('b');num.textContent=day;cell.append(num);
   for(const e of cachedEvents){const start=new Date(e.start_at),end=new Date(e.end_at);const date=new Date(cursor.getFullYear(),cursor.getMonth(),day);const nextDay=new Date(cursor.getFullYear(),cursor.getMonth(),day+1);
    if(start<nextDay && end>date){const item=document.createElement('div');item.className='calendar-event';item.textContent=e.title;item.title=e.title+' — '+start.toLocaleString('fr-FR');cell.append(item)}
   }grid.append(cell)}
 }
 prev.onclick=()=>{cursor.setMonth(cursor.getMonth()-1);draw()};next.onclick=()=>{cursor.setMonth(cursor.getMonth()+1);draw()};draw();
}
async function perform(path,method,body,after){try{const result=await request(path,{method,...(body?{body:JSON.stringify(body)}:{})});msg('Opération réussie');if(after)after();return result}catch(e){msg(e.message)}}
$('eventForm').onsubmit=async ev=>{ev.preventDefault();const data=Object.fromEntries(new FormData(ev.target));if(new Date(data.end_at)<=new Date(data.start_at)){msg('La fin doit être après le début.');return}data.start_at=new Date(data.start_at).toISOString();data.end_at=new Date(data.end_at).toISOString();data.capacity=data.capacity?Number(data.capacity):null;try{await request('/events/events',{method:'POST',body:JSON.stringify(data)});ev.target.reset();endManuallyEdited=false;eventEnd.min='';msg('Événement créé');loadEvents()}catch(e){msg(e.message)}};
async function editEvent(e){const title=prompt('Nouveau titre',e.title);if(title===null)return;const description=prompt('Description',e.description);if(description===null)return;await perform('/events/events/'+e.id,'PUT',{title,description,category:e.category,location:e.location,start_at:e.start_at,end_at:e.end_at,capacity:e.capacity,visibility:e.visibility},loadEvents)}
async function loadFriends(){try{const data=await request('/users/friends');$('friendList').innerHTML='';for(const f of data){const div=document.createElement('article');div.className='card';div.innerHTML=`<h3>${escapeHTML(f.user.name)}</h3><p>${f.status==='accepted'?'Ami':f.receiver_id===currentUser.id?'Demande reçue':'Demande envoyée'}</p>`;const actions=document.createElement('div');actions.className='actions';const b=document.createElement('button');b.textContent=f.status==='pending'&&f.receiver_id===currentUser.id?'Accepter':'Supprimer / refuser';b.onclick=()=>perform(f.status==='pending'&&f.receiver_id===currentUser.id?'/users/friends/'+f.id+'/accept':'/users/friends/'+f.id,f.status==='pending'&&f.receiver_id===currentUser.id?'POST':'DELETE',null,loadFriends);actions.append(b);div.append(actions);$('friendList').append(div)}}catch(e){msg(e.message)}}
async function searchFriends(){try{const users=await request('/users/users/search?q='+encodeURIComponent($('friendSearch').value));$('searchResults').innerHTML='';for(const u of users){const div=document.createElement('article');div.className='card';div.innerHTML='<h3>'+escapeHTML(u.name)+'</h3>';const b=document.createElement('button');b.textContent='Ajouter en ami';b.onclick=()=>perform('/users/friends/request','POST',{receiver_id:u.id},loadFriends);div.append(b);$('searchResults').append(div)}}catch(e){msg(e.message)}}
async function loadInvitations(){try{const inv=await request('/registrations/invitations/me');$('invitationList').replaceChildren();for(const i of inv){const div=document.createElement('article');div.className='card';const title=document.createElement('h3');title.textContent=i.event_title||'Événement indisponible';const details=document.createElement('p');details.textContent='Proposé par '+(i.inviter_name||'Utilisateur indisponible')+' · '+i.status+(i.event_start_at?' · '+new Date(i.event_start_at).toLocaleString('fr-FR'):'');div.append(title,details);if(i.status==='pending'){for(const [label,accept] of [['Accepter',true],['Refuser',false]]){const b=document.createElement('button');b.textContent=label;b.onclick=async()=>{try{await request('/registrations/invitations/'+i.id+'/respond?accept='+accept,{method:'POST'});await loadInvitations();if(accept)await loadEvents();msg(accept?'Invitation acceptée : événement ajouté au calendrier.':'Invitation refusée.')}catch(e){msg(e.message)}};div.append(b)}}$('invitationList').append(div)}}catch(e){msg(e.message)}}
let eventToInvite=null;
function invitationFeedback(text,failed=false){
 const el=$('inviteFeedback');if(el){el.textContent=text;el.style.color=failed?'#a31b1b':'#17663a';el.hidden=false;}
}
function closeInvitePanel(){ $('friendInvitePanel').hidden=true;eventToInvite=null; }
async function inviteFriend(id){
 try{
  const friends=(await request('/users/friends')).filter(f=>f.status==='accepted' && f.user && Number.isInteger(Number(f.user.id)));
  if(!friends.length){msg('Aucun ami accepté à inviter.');return;}
  eventToInvite=id;
  const item=cachedEvents.find(e=>String(e.id)===String(id));
  $('inviteEventLabel').textContent='Événement : '+(item?.title||'#'+id);
  const container=$('inviteFriendChoices');container.replaceChildren();
  for(const friend of friends){
   const label=document.createElement('label');label.className='friend-choice';
   const checkbox=document.createElement('input');checkbox.type='checkbox';checkbox.value=String(friend.user.id);
   const name=document.createElement('span');name.textContent=friend.user.name;
   label.append(checkbox,name);container.append(label);
  }
  $('inviteFeedback').hidden=true;
  $('friendInvitePanel').hidden=false;
  $('friendInvitePanel').scrollIntoView({behavior:'smooth',block:'center'});
 }catch(e){msg('Impossible de charger les amis : '+e.message)}
}
$('cancelFriendInvites').addEventListener('click',closeInvitePanel);
$('sendFriendInvites').addEventListener('click',async()=>{
 if(eventToInvite===null){invitationFeedback('Sélectionne d’abord un événement.',true);return;}
 const selected=[...$('inviteFriendChoices').querySelectorAll('input:checked')].map(x=>Number(x.value));
 if(!selected.length){invitationFeedback('Coche au moins un ami.',true);return;}
 const button=$('sendFriendInvites');button.disabled=true;
 invitationFeedback('Envoi en cours…');
 let success=0;const errors=[];
 try{
  for(const invitee_id of selected){
   try{
    await request('/registrations/invitations/'+encodeURIComponent(eventToInvite),{method:'POST',body:JSON.stringify({invitee_id})});
    success++;
   }catch(e){errors.push('Ami '+invitee_id+' : '+e.message);}
  }
  const summary=success+' invitation(s) envoyée(s) sur '+selected.length+'.'+(errors.length?' Erreurs : '+errors.join(' ; '):'');
  invitationFeedback(summary,errors.length>0);msg(summary);
  if(success>0){await loadEvents().catch(console.warn);}
  if(success===selected.length){setTimeout(closeInvitePanel,1600);}
 }catch(e){invitationFeedback('Échec de l’envoi : '+e.message,true)}
 finally{button.disabled=false;}
});

// Proposer une fin une heure après le début, sans écraser une fin volontairement choisie.
const eventStart=$('eventForm').elements.namedItem('start_at');
const eventEnd=$('eventForm').elements.namedItem('end_at');
let endManuallyEdited=false;
function localDateTime(date){
 const pad=n=>String(n).padStart(2,'0');
 return date.getFullYear()+'-'+pad(date.getMonth()+1)+'-'+pad(date.getDate())+'T'+pad(date.getHours())+':'+pad(date.getMinutes());
}
eventEnd.addEventListener('input',()=>{endManuallyEdited=true});
eventStart.addEventListener('change',()=>{
 if(!eventStart.value)return;
 const start=new Date(eventStart.value);
 if(Number.isNaN(start.getTime()))return;
 const suggested=localDateTime(new Date(start.getTime()+60*60*1000));
 eventEnd.min=eventStart.value;
 if(!endManuallyEdited || !eventEnd.value || new Date(eventEnd.value)<=start){
  eventEnd.value=suggested;endManuallyEdited=false;
 }
});

async function addCoorganizer(id){const who=prompt('Identifiant utilisateur du coorganisateur');if(who)await perform('/events/events/'+id+'/organizers','POST',{user_id:Number(who)})}
async function editSlots(id){const raw=prompt('Vos créneaux possibles, séparés par des virgules (ex. 2026-11-01T14:00,2026-11-02T15:00)');if(raw!==null)await perform('/registrations/availability/'+id,'PUT',{slots:raw.split(',').map(x=>x.trim()).filter(Boolean)})}
async function viewSlots(id){try{const data=await request('/registrations/availability/'+id);alert(data.length?data.map(x=>x.slot+' : '+x.available+' disponible(s)').join('\n'):'Aucune disponibilité indiquée')}catch(e){msg(e.message)}}
async function loadProfile(){
 // Le profil reste visible même si le service Statistiques est indisponible.
 try {
  const me=await request('/users/me');currentUser=me;
  localStorage.setItem('user',JSON.stringify(me));
  $('identity').replaceChildren();
  const heading=document.createElement('h2');heading.textContent='Mon identité';
  const pseudo=document.createElement('p');pseudo.textContent='Pseudo : '+me.name;
  const email=document.createElement('p');email.textContent='Email : '+me.email;
  $('identity').append(heading,pseudo,email);
  $('newPseudo').value=me.name;
 }catch(e){msg('Impossible de charger votre profil : '+e.message);return}
 $('stats').replaceChildren();
 try {
  const s=await request('/stats/stats/me');
  for(const [name,value] of [['Participations',s.participations],['Événements organisés',s.organized],['Catégories favorites',JSON.stringify(s.categories)],['Activité mensuelle',JSON.stringify(s.months)]]){
   const card=document.createElement('article');card.className='card';
   const h=document.createElement('h3');h.textContent=name;
   const v=document.createElement('p');v.textContent=String(value??'—');
   card.append(h,v);$('stats').append(card);
  }
 }catch(e){const warning=document.createElement('p');warning.textContent='Statistiques temporairement indisponibles : '+e.message;$('stats').append(warning)}
}
show(token?'agenda':'auth');
let resetToken=new URLSearchParams(window.location.search).get('reset_token');
$('forgotForm').onsubmit=async e=>{e.preventDefault();try{const result=await request('/users/password/forgot',{method:'POST',body:JSON.stringify({email:$('forgotEmail').value})});msg(result.message);$('devResetLink').replaceChildren();if(result.dev_reset_link){const a=document.createElement('a');const url=new URL(result.dev_reset_link);a.href=window.location.origin+url.pathname+url.search;a.textContent='Lien de réinitialisation (mode démonstration local)';$('devResetLink').append(a)}}catch(err){msg(err.message)}};
$('resetForm').onsubmit=async e=>{e.preventDefault();try{const result=await request('/users/password/reset',{method:'POST',body:JSON.stringify({token:resetToken,password:$('newPassword').value})});history.replaceState({},'',location.pathname);resetToken=null;show('auth');msg(result.message)}catch(err){msg(err.message)}};
if(resetToken)show('reset');
console.info('Event Organizer — correctif profil et invitations');

async function deleteAccount(){
 if(!token){msg('Connectez-vous pour supprimer votre compte.');return}
 if(!confirm('Supprimer définitivement votre compte et les événements que vous organisez ?'))return;
 const confirmation=prompt('Pour confirmer, saisissez exactement SUPPRIMER :');
 if(confirmation!=='SUPPRIMER'){msg('Suppression annulée.');return}
 const password=prompt('Saisissez votre mot de passe pour confirmer :');
 if(password===null)return;
 try{
  await request('/users/me',{method:'DELETE',body:JSON.stringify({password,confirmation})});
  logout();msg('Votre compte a été supprimé.');
 }catch(e){msg('Suppression non effectuée : '+e.message)}
}

// Modification du pseudo depuis le profil.
$('pseudoForm').onsubmit=async e=>{
 e.preventDefault();
 const name=$('newPseudo').value.trim();
 if(!name){msg('Le pseudo ne peut pas être vide.');return}
 try{
  const updated=await request('/users/me/pseudo',{method:'PATCH',body:JSON.stringify({name})});
  currentUser=updated;localStorage.setItem('user',JSON.stringify(updated));
  msg('Pseudo modifié avec succès.');await loadProfile();
 }catch(err){msg(err.message)}
};


async function openSocial(eventId){
 const panel=$('socialPanel');panel.hidden=false;panel.dataset.eventId=eventId;
 $('socialTitle').textContent='Discussion — événement n°'+eventId;
 await refreshSocial();panel.scrollIntoView({behavior:'smooth'});
}
async function refreshSocial(){
 const id=$('socialPanel').dataset.eventId;
 try{
  const [messages,proposals]=await Promise.all([request('/registrations/social/'+id+'/messages'),request('/registrations/social/'+id+'/proposals')]);
  $('socialMessages').replaceChildren();
  for(const m of messages){const p=document.createElement('p');p.textContent='Utilisateur #'+m.author_id+' : '+m.body;$('socialMessages').append(p)}
  $('socialProposals').replaceChildren();
  const event=cachedEvents.find(e=>String(e.id)===String(id));
  for(const proposal of proposals){
   const row=document.createElement('article');row.className='card';
   const text=document.createElement('p');text.textContent='#'+proposal.author_id+' propose '+proposal.field+' : '+proposal.suggestion+' ('+proposal.status+')';row.append(text);
   if(proposal.status==='pending' && String(event?.organizer_id)===String(currentUser?.id)){
    for(const [label,accept] of [['Accepter',true],['Refuser',false]]){
     const btn=document.createElement('button');btn.textContent=label;btn.onclick=()=>perform('/registrations/social/'+id+'/proposals/'+proposal.id+'/decision','POST',{accept},refreshSocial);row.append(btn);
    }
   }
   $('socialProposals').append(row);
  }
 }catch(e){msg(e.message)}
}
$('socialMessageForm').onsubmit=async e=>{e.preventDefault();const id=$('socialPanel').dataset.eventId;const body=$('socialMessage').value;const r=await perform('/registrations/social/'+id+'/messages','POST',{body},refreshSocial);if(r)$('socialMessage').value=''};
$('socialProposalForm').onsubmit=async e=>{e.preventDefault();const id=$('socialPanel').dataset.eventId;const field=$('socialField').value;const suggestion=$('socialSuggestion').value;const r=await perform('/registrations/social/'+id+'/proposals','POST',{field,suggestion},refreshSocial);if(r)$('socialSuggestion').value=''};
$('closeSocial').onclick=()=>{$('socialPanel').hidden=true};

async function showParticipants(eventId){
 try{
  const data=await request('/registrations/events/'+eventId+'/participants');
  const participants=data.participants.map(p=>'• '+p.name+(p.organizer?' (organisateur)':'')).join('\n')||'Aucun participant';
  const departures=data.departures.map(p=>'• '+p.name+' a quitté le '+new Date(p.departed_at).toLocaleString('fr-FR')).join('\n')||'Aucun départ enregistré';
  alert('Participants ('+data.participants.length+')\n'+participants+'\n\nHistorique des départs\n'+departures);
 }catch(e){msg(e.message)}
}
