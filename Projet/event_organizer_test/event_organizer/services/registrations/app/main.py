import os
from datetime import datetime, timedelta, timezone
import httpx
from fastapi import FastAPI, Depends, HTTPException, Header
from sqlalchemy import Column, Integer, String, UniqueConstraint, DateTime, Text, text
from sqlalchemy.exc import IntegrityError
from .common import Base,engine,Session,user_id
app=FastAPI(title='Inscriptions')
EVENTS=os.getenv('EVENTS_URL','http://localhost:8001')
USERS=os.getenv('USERS_URL','http://users:8000')
# Regles des invitations : une invitation en attente expire apres 10 jours (au plus tard au debut
# de l'evenement) ; une invitation refusee bloque un nouvel envoi pendant 30 jours.
INVITE_TTL=timedelta(days=int(os.getenv('INVITE_TTL_DAYS','10')))
DECLINED_RETENTION=timedelta(days=int(os.getenv('DECLINED_RETENTION_DAYS','30')))
EVENT_LOCK_NAMESPACE=7341  # espace des verrous consultatifs PostgreSQL propre a ce service
def utcnow():return datetime.now(timezone.utc)
def internal_headers():return {'X-Internal-Key':os.getenv('INTERNAL_API_KEY','local-dev-internal-key')}
def aware(value):
 # SQLite renvoie des dates sans fuseau : elles sont stockees en UTC.
 return value if value is None or value.tzinfo else value.replace(tzinfo=timezone.utc)
def lock_event(db,event_id):
 # Serialise les inscriptions et invitations d'un meme evenement jusqu'a la fin de la transaction.
 if engine.dialect.name=='postgresql':
  db.execute(text('SELECT pg_advisory_xact_lock(CAST(:ns AS integer), CAST(:id AS integer))'),{'ns':EVENT_LOCK_NAMESPACE,'id':event_id})
def fetch_event(event_id):
 try:
  response=httpx.get(f'{EVENTS}/events/{event_id}',headers=internal_headers(),timeout=5)
  if response.status_code==404:raise HTTPException(404,'Événement introuvable')
  response.raise_for_status();return response.json()
 except HTTPException:raise
 except httpx.HTTPError:raise HTTPException(503,'Service événements indisponible')
def fetch_organizers(event_id):
 try:
  response=httpx.get(f'{EVENTS}/events/{event_id}/organizers',headers=internal_headers(),timeout=5)
  if response.status_code==404:raise HTTPException(404,'Événement introuvable')
  response.raise_for_status();return {str(x) for x in response.json()}
 except HTTPException:raise
 except httpx.HTTPError:raise HTTPException(503,'Service événements indisponible')
def event_start(event):return aware(datetime.fromisoformat(str(event['start_at'])))
class Registration(Base):
 __tablename__='registrations';__table_args__=(UniqueConstraint('event_id','user_id'),)
 id=Column(Integer,primary_key=True);event_id=Column(Integer,nullable=False);user_id=Column(String(50),nullable=False)
class Invitation(Base):
 __tablename__='invitations';__table_args__=(UniqueConstraint('event_id','invitee_id'),)
 id=Column(Integer,primary_key=True);event_id=Column(Integer,nullable=False);inviter_id=Column(String(50),nullable=False);invitee_id=Column(String(50),nullable=False);status=Column(String(20),nullable=False,default='pending')
 created_at=Column(DateTime(timezone=True),nullable=False,default=utcnow);expires_at=Column(DateTime(timezone=True),nullable=False);responded_at=Column(DateTime(timezone=True),nullable=True)
def invitation_state(inv,now,start=None):
 # Le statut "expired" n'est jamais stocke : il est calcule, donc valable sans attendre le nettoyage.
 if inv.status=='pending' and (now>=aware(inv.expires_at) or (start is not None and now>=start)):return 'expired'
 return inv.status
class Availability(Base):
 __tablename__='availabilities';__table_args__=(UniqueConstraint('event_id','user_id','slot'),)
 id=Column(Integer,primary_key=True);event_id=Column(Integer,nullable=False);user_id=Column(String(50),nullable=False);slot=Column(String(40),nullable=False)
class Departure(Base):
 __tablename__='event_departures'
 id=Column(Integer,primary_key=True);event_id=Column(Integer,nullable=False,index=True);user_id=Column(String(50),nullable=False);departed_at=Column(DateTime(timezone=True),default=lambda:datetime.now(__import__('datetime').timezone.utc))
@app.get('/health')
def health():return {'status':'ok'}
@app.get('/registrations')
def registrations(event_id:int|None=None,user_id:str|None=None,uid=Depends(user_id)):
 # Authentification obligatoire : chacun ne lit que ses propres inscriptions (utilise par stats).
 if user_id is not None and str(user_id)!=str(uid):raise HTTPException(403,'Accès limité à vos propres inscriptions')
 with Session() as db:
  q=db.query(Registration).filter_by(user_id=str(uid))
  if event_id is not None:q=q.filter_by(event_id=event_id)
  return [{'id':r.id,'event_id':r.event_id,'user_id':r.user_id} for r in q.all()]
@app.get('/events/{event_id}/participants')
def event_participants(event_id:int,uid=Depends(user_id)):
 # Membership and event access are verified before returning identities.
 try:
  event_response=httpx.get(f'{EVENTS}/events/{event_id}',headers=internal_headers(),timeout=5)
  if event_response.status_code==404:raise HTTPException(404,'Événement introuvable')
  event_response.raise_for_status()
  event=event_response.json()
  org_response=httpx.get(f'{EVENTS}/events/{event_id}/organizers',headers=internal_headers(),timeout=5)
  org_response.raise_for_status()
  organizers={str(x) for x in org_response.json()}
 except HTTPException:raise
 except httpx.HTTPError:raise HTTPException(503,'Service événements indisponible')
 with Session() as db:
  members=db.query(Registration).filter_by(event_id=event_id).all()
  member_ids={r.user_id for r in members}
  invited=db.query(Invitation).filter_by(event_id=event_id,invitee_id=str(uid),status='accepted').first()
  if event.get('visibility')=='private' and str(uid) not in organizers|member_ids and not invited:
   raise HTTPException(403,'Accès réservé aux personnes invitées')
  departures=db.query(Departure).filter_by(event_id=event_id).order_by(Departure.id.desc()).limit(30).all()
  ids=member_ids|organizers|{x.user_id for x in departures}
 names={}
 with httpx.Client(timeout=5) as client:
  for person_id in ids:
   try:
    resp=client.get(f'{USERS}/internal/users/{person_id}/summary',headers={'X-Internal-Key':os.getenv('INTERNAL_API_KEY','local-dev-internal-key')})
    names[person_id]=resp.json().get('name','Utilisateur indisponible') if resp.status_code==200 else 'Compte supprimé'
   except httpx.HTTPError:names[person_id]='Utilisateur indisponible'
 return {'participants':[{'user_id':x,'name':names.get(x,'Utilisateur'),'organizer':x in organizers} for x in sorted(member_ids|organizers)],'departures':[{'user_id':x.user_id,'name':names.get(x.user_id,'Utilisateur'),'departed_at':x.departed_at} for x in departures]}

@app.post('/registrations/{event_id}',status_code=201)
def register(event_id:int,uid=Depends(user_id)):
 event=fetch_event(event_id)
 organizers=fetch_organizers(event_id) if event.get('visibility')=='private' else set()
 with Session() as db:
  lock_event(db,event_id)
  if event.get('visibility')=='private' and str(uid) not in organizers:
   # Evenement prive : organisateurs, coorganisateurs et invitations acceptees uniquement.
   inv=db.query(Invitation).filter_by(event_id=event_id,invitee_id=str(uid)).first()
   if inv is None or inv.status!='accepted':
    if inv is not None and invitation_state(inv,utcnow(),event_start(event))=='pending':raise HTTPException(403,'Acceptez d’abord votre invitation')
    raise HTTPException(403,'Accès réservé aux personnes invitées')
  if db.query(Registration).filter_by(event_id=event_id,user_id=str(uid)).first():raise HTTPException(409,'Déjà inscrit')
  if event['capacity'] is not None and db.query(Registration).filter_by(event_id=event_id).count()>=event['capacity']:raise HTTPException(409,'Événement complet')
  r=Registration(event_id=event_id,user_id=str(uid));db.add(r)
  try:db.commit()
  except IntegrityError:db.rollback();raise HTTPException(409,'Déjà inscrit')
  db.refresh(r)
  return {'id':r.id,'event_id':r.event_id,'user_id':r.user_id}
@app.delete('/registrations/{event_id}',status_code=204)
def unregister(event_id:int,uid=Depends(user_id)):
 with Session() as db:
  r=db.query(Registration).filter_by(event_id=event_id,user_id=str(uid)).first()
  if not r:raise HTTPException(404,'Inscription introuvable')
  db.add(Departure(event_id=event_id,user_id=str(uid)))
  db.delete(r);db.commit()

from pydantic import BaseModel
class InvitePayload(BaseModel):
 invitee_id:int
class AvailabilityPayload(BaseModel):
 slots:list[str]
@app.post('/invitations/{event_id}',status_code=201)
def invite(event_id:int,data:InvitePayload,uid=Depends(user_id)):
 event=fetch_event(event_id)
 if str(uid) not in fetch_organizers(event_id):raise HTTPException(403,'Seuls les organisateurs invitent')
 if data.invitee_id==int(uid):raise HTTPException(400,'Impossible de s’inviter soi-même')
 now=utcnow();start=event_start(event);invitee=str(data.invitee_id)
 if start<=now:raise HTTPException(400,'L’événement a déjà commencé')
 with Session() as db:
  lock_event(db,event_id)
  if db.query(Registration).filter_by(event_id=event_id,user_id=invitee).first():raise HTTPException(409,'Cette personne participe déjà à l’événement')
  old=db.query(Invitation).filter_by(event_id=event_id,invitee_id=invitee).first()
  if old is not None:
   state=invitation_state(old,now,start)
   if state=='accepted':raise HTTPException(409,'Invitation déjà acceptée')
   if state=='pending':raise HTTPException(409,'Invitation déjà envoyée, en attente jusqu’au '+aware(old.expires_at).isoformat())
   if state=='declined':
    retry_at=aware(old.responded_at or old.created_at)+DECLINED_RETENTION
    if now<retry_at:raise HTTPException(409,'Invitation refusée récemment, nouvel envoi possible à partir du '+retry_at.isoformat())
   # Invitation expiree ou refusee depuis au moins 30 jours : remplacee dans la meme transaction.
   db.delete(old);db.flush()
  inv=Invitation(event_id=event_id,inviter_id=str(uid),invitee_id=invitee,status='pending',created_at=now,expires_at=min(now+INVITE_TTL,start));db.add(inv)
  try:db.commit()
  except IntegrityError:db.rollback();raise HTTPException(409,'Invitation déjà envoyée')
  db.refresh(inv);return {'id':inv.id,'status':inv.status,'expires_at':inv.expires_at}
@app.get('/invitations/me')
def my_invitations(uid=Depends(user_id)):
 # The registrations service owns invitations; display fields are fetched via REST
 # from the events and users services, not through their database tables.
 with Session() as db:
  now=utcnow()
  invitations=[{'id':i.id,'event_id':i.event_id,'inviter_id':i.inviter_id,'status':invitation_state(i,now),'expires_at':i.expires_at,'responded_at':i.responded_at} for i in db.query(Invitation).filter_by(invitee_id=str(uid)).all()]
 with httpx.Client(timeout=5) as client:
  for invitation in invitations:
   try:
    event_response=client.get(f"{EVENTS}/events/{invitation['event_id']}",headers=internal_headers())
    if event_response.status_code==200:
     event=event_response.json()
     invitation['event_title']=event['title']
     invitation['event_start_at']=event['start_at']
     invitation['event_location']=event['location']
     if invitation['status']=='pending' and event_start(event)<=utcnow():invitation['status']='expired'
    else:invitation['event_title']='Événement indisponible'
   except httpx.HTTPError:invitation['event_title']='Événement indisponible'
   try:
    person_response=client.get(f"{USERS}/internal/users/{invitation['inviter_id']}/summary",headers={'X-Internal-Key':os.getenv('INTERNAL_API_KEY','local-dev-internal-key')})
    invitation['inviter_name']=person_response.json()['name'] if person_response.status_code==200 else 'Utilisateur indisponible'
   except httpx.HTTPError:invitation['inviter_name']='Utilisateur indisponible'
 return invitations

@app.get('/registrations/me')
def my_registrations(uid=Depends(user_id)):
 with Session() as db:
  return [{'event_id':r.event_id} for r in db.query(Registration).filter_by(user_id=str(uid)).all()]

@app.post('/invitations/{invitation_id}/respond')
def respond(invitation_id:int,accept:bool,uid=Depends(user_id)):
 with Session() as db:
  i=db.get(Invitation,invitation_id)
  if not i:raise HTTPException(404,'Invitation introuvable')
  if i.invitee_id!=str(uid):raise HTTPException(403,'Réponse non autorisée')
  event_id=i.event_id
 event=fetch_event(event_id)
 with Session() as db:
  # Meme verrou que register() : l'acceptation et l'inscription sont atomiques et la capacite respectee.
  lock_event(db,event_id)
  i=db.query(Invitation).filter_by(id=invitation_id).with_for_update().first()
  if not i:raise HTTPException(404,'Invitation introuvable')
  if i.status!='pending':raise HTTPException(409,'Invitation déjà traitée')
  now=utcnow()
  if invitation_state(i,now,event_start(event))=='expired':raise HTTPException(410,'Invitation expirée')
  if accept and not db.query(Registration).filter_by(event_id=event_id,user_id=str(uid)).first():
   if event['capacity'] is not None and db.query(Registration).filter_by(event_id=event_id).count()>=event['capacity']:raise HTTPException(409,'Événement complet')
   db.add(Registration(event_id=event_id,user_id=str(uid)))
  i.status='accepted' if accept else 'declined';i.responded_at=now
  try:db.commit()
  except IntegrityError:db.rollback();raise HTTPException(409,'Invitation déjà traitée')
  return {'status':i.status}
@app.put('/availability/{event_id}')
def save_availability(event_id:int,data:AvailabilityPayload,uid=Depends(user_id)):
 if len(data.slots)>30:raise HTTPException(400,'30 créneaux maximum')
 organizers=fetch_organizers(event_id)
 with Session() as db:
  # Organisateurs, coorganisateurs et participants inscrits uniquement.
  if str(uid) not in organizers and not db.query(Registration).filter_by(event_id=event_id,user_id=str(uid)).first():raise HTTPException(403,'Réservé aux organisateurs et participants inscrits')
  db.query(Availability).filter_by(event_id=event_id,user_id=str(uid)).delete()
  for slot in set(data.slots):
   try:datetime.fromisoformat(slot)
   except ValueError:raise HTTPException(422,'Date ISO invalide')
   db.add(Availability(event_id=event_id,user_id=str(uid),slot=slot))
  db.commit();return {'slots':list(set(data.slots))}
@app.get('/availability/{event_id}')
def availability_summary(event_id:int,uid=Depends(user_id)):
 if str(uid) not in fetch_organizers(event_id):raise HTTPException(403,'Réservé aux organisateurs')
 with Session() as db:
  counts={}
  for a in db.query(Availability).filter_by(event_id=event_id).all():counts[a.slot]=counts.get(a.slot,0)+1
  return [{'slot':k,'available':v} for k,v in sorted(counts.items(),key=lambda t:(-t[1],t[0]))]


@app.delete('/internal/users/{target_user_id}')
def purge_user_data(target_user_id: int, x_internal_key: str | None = Header(default=None)):
 import secrets
 if not secrets.compare_digest(x_internal_key or '', os.getenv('INTERNAL_API_KEY','local-dev-internal-key')):
  raise HTTPException(403,'Interdit')
 with Session() as db:
  # Events belonging to the account are deleted after this cleanup.
  try:
   with httpx.Client(timeout=10) as client:
    response=client.get(f'{EVENTS}/internal/users/{target_user_id}/owned-events',headers={'X-Internal-Key':os.getenv('INTERNAL_API_KEY','local-dev-internal-key')})
    response.raise_for_status()
    owned=[e['id'] for e in response.json()]
  except httpx.HTTPError as exc:
   raise HTTPException(503,'Service événements indisponible') from exc
  if owned:
   db.query(Departure).filter(Departure.event_id.in_(owned)).delete(synchronize_session=False)
   db.query(Registration).filter(Registration.event_id.in_(owned)).delete(synchronize_session=False)
   db.query(Invitation).filter(Invitation.event_id.in_(owned)).delete(synchronize_session=False)
   db.query(Availability).filter(Availability.event_id.in_(owned)).delete(synchronize_session=False)
  db.query(Registration).filter(Registration.user_id==str(target_user_id)).delete(synchronize_session=False)
  db.query(Invitation).filter((Invitation.inviter_id==str(target_user_id)) | (Invitation.invitee_id==str(target_user_id))).delete(synchronize_session=False)
  db.query(Availability).filter(Availability.user_id==str(target_user_id)).delete(synchronize_session=False)
  db.query(EventMessage).filter(EventMessage.author_id==str(target_user_id)).delete(synchronize_session=False)
  db.query(EventProposal).filter(EventProposal.author_id==str(target_user_id)).delete(synchronize_session=False)
  if owned:
   db.query(EventMessage).filter(EventMessage.event_id.in_(owned)).delete(synchronize_session=False)
   db.query(EventProposal).filter(EventProposal.event_id.in_(owned)).delete(synchronize_session=False)
  db.commit()
 return {"status":"ok"}


@app.get('/internal/events/{event_id}/members/{member_id}')
def internal_event_member(event_id:int,member_id:str,x_internal_key:str|None=Header(default=None)):
 # Appelee par events pour un evenement prive. Lecture en base uniquement, aucun appel a events.
 import secrets
 if not secrets.compare_digest(x_internal_key or '', os.getenv('INTERNAL_API_KEY','local-dev-internal-key')):
  raise HTTPException(403,'Interdit')
 with Session() as db:
  allowed=db.query(Registration).filter_by(event_id=event_id,user_id=str(member_id)).first() is not None or db.query(Invitation).filter_by(event_id=event_id,invitee_id=str(member_id),status='accepted').first() is not None
 return {'allowed':allowed}


# Discussions et propositions de modification, conservées dans PostgreSQL.
from sqlalchemy import Text
from pydantic import Field
class EventMessage(Base):
 __tablename__='event_messages'
 id=Column(Integer,primary_key=True);event_id=Column(Integer,nullable=False,index=True);author_id=Column(String(50),nullable=False);body=Column(Text,nullable=False);created_at=Column(DateTime(timezone=True),default=lambda:datetime.now(__import__('datetime').timezone.utc))
class EventProposal(Base):
 __tablename__='event_proposals'
 id=Column(Integer,primary_key=True);event_id=Column(Integer,nullable=False,index=True);author_id=Column(String(50),nullable=False);field=Column(String(30),nullable=False);suggestion=Column(Text,nullable=False);status=Column(String(20),nullable=False,default='pending');created_at=Column(DateTime(timezone=True),default=lambda:datetime.now(__import__('datetime').timezone.utc))
Base.metadata.create_all(engine)
class MessagePayload(BaseModel):
 body:str=Field(min_length=1,max_length=2000)
class ProposalPayload(BaseModel):
 field:str=Field(pattern='^(title|description|category|location|start_at|end_at)$')
 suggestion:str=Field(min_length=1,max_length=1000)
class DecisionPayload(BaseModel):
 accept:bool

def event_access(event_id,uid):
 try:
  response=httpx.get(f'{EVENTS}/events/{event_id}/organizers',headers=internal_headers(),timeout=5)
  if response.status_code==404:raise HTTPException(404,'Événement introuvable')
  response.raise_for_status()
  organizers=[str(x) for x in response.json()]
 except HTTPException:raise
 except httpx.HTTPError:raise HTTPException(503,'Service événements indisponible')
 if str(uid) in organizers:return True
 with Session() as db:
  if db.query(Registration).filter_by(event_id=event_id,user_id=str(uid)).first():return False
  if db.query(Invitation).filter_by(event_id=event_id,invitee_id=str(uid),status='accepted').first():return False
 raise HTTPException(403,'Réservé aux participants et invités ayant accepté')

@app.get('/social/{event_id}/messages')
def get_messages(event_id:int,uid=Depends(user_id)):
 event_access(event_id,uid)
 with Session() as db:
  return [{'id':m.id,'author_id':m.author_id,'body':m.body,'created_at':m.created_at} for m in db.query(EventMessage).filter_by(event_id=event_id).order_by(EventMessage.id.desc()).limit(100).all()][::-1]
@app.post('/social/{event_id}/messages',status_code=201)
def post_message(event_id:int,data:MessagePayload,uid=Depends(user_id)):
 event_access(event_id,uid)
 with Session() as db:
  m=EventMessage(event_id=event_id,author_id=str(uid),body=data.body.strip())
  if not m.body:raise HTTPException(422,'Message vide')
  db.add(m);db.commit();db.refresh(m)
  return {'id':m.id,'author_id':m.author_id,'body':m.body,'created_at':m.created_at}
@app.get('/social/{event_id}/proposals')
def get_proposals(event_id:int,uid=Depends(user_id)):
 event_access(event_id,uid)
 with Session() as db:
  return [{'id':x.id,'author_id':x.author_id,'field':x.field,'suggestion':x.suggestion,'status':x.status} for x in db.query(EventProposal).filter_by(event_id=event_id).order_by(EventProposal.id.desc()).limit(100).all()]
@app.post('/social/{event_id}/proposals',status_code=201)
def post_proposal(event_id:int,data:ProposalPayload,uid=Depends(user_id)):
 event_access(event_id,uid)
 with Session() as db:
  x=EventProposal(event_id=event_id,author_id=str(uid),field=data.field,suggestion=data.suggestion.strip())
  if not x.suggestion:raise HTTPException(422,'Proposition vide')
  db.add(x);db.commit();db.refresh(x);return {'id':x.id,'status':x.status}
@app.post('/social/{event_id}/proposals/{proposal_id}/decision')
def decide_proposal(event_id:int,proposal_id:int,data:DecisionPayload,uid=Depends(user_id)):
 is_organizer=event_access(event_id,uid)
 if not is_organizer:raise HTTPException(403,'Réservé aux organisateurs')
 with Session() as db:
  x=db.get(EventProposal,proposal_id)
  if not x or x.event_id!=event_id:raise HTTPException(404,'Proposition introuvable')
  if x.status!='pending':raise HTTPException(409,'Déjà traitée')
  # L'acceptation valide la suggestion ; elle ne modifie pas automatiquement l'événement.
  x.status='accepted' if data.accept else 'rejected';db.commit();return {'status':x.status}
