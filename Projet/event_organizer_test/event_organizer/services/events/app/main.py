import os
import secrets
from datetime import datetime, timezone
import httpx
import jwt
from fastapi import FastAPI, Depends, HTTPException, Header, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import Column, Integer, String, DateTime, Text, UniqueConstraint
from .common import Base, engine, Session, user_id, admin_or_owner, SECRET
app=FastAPI(title='Événements')
class Event(Base):
 __tablename__='events'
 id=Column(Integer,primary_key=True);title=Column(String(120),nullable=False);description=Column(Text,default='');category=Column(String(60),nullable=False);start_at=Column(DateTime(timezone=True),nullable=False);end_at=Column(DateTime(timezone=True),nullable=False);location=Column(String(200),nullable=False);capacity=Column(Integer,nullable=True);organizer_id=Column(String(50),nullable=False);visibility=Column(String(20),nullable=False,default='public')
class Coorganizer(Base):
 __tablename__='coorganizers';__table_args__=(UniqueConstraint('event_id','user_id'),)
 id=Column(Integer,primary_key=True);event_id=Column(Integer,nullable=False);user_id=Column(String(50),nullable=False)
Base.metadata.create_all(engine)
class Payload(BaseModel):
 title:str=Field(min_length=1,max_length=120);description:str='';category:str=Field(min_length=1);start_at:datetime;end_at:datetime;location:str=Field(min_length=1);capacity:int|None=Field(default=None,ge=1);visibility:str=Field(default="public",pattern="^(public|private)$")
 @model_validator(mode='after')
 def check(self):
  if self.end_at<=self.start_at:raise ValueError('La fin doit suivre le début')
  return self
def serialize(e):return {k:getattr(e,k) for k in ['id','title','description','category','start_at','end_at','location','capacity','organizer_id','visibility']}
@app.get('/health')
def health():return {'status':'ok'}
@app.get('/events')
def list_events(category:str|None=None,organizer_id:str|None=None):
 with Session() as db:
  q=db.query(Event)
  if category:q=q.filter(Event.category==category)
  if organizer_id:q=q.filter(Event.organizer_id==organizer_id)
  return [serialize(e) for e in q.order_by(Event.start_at).all() if e.visibility=='public']
REGISTRATIONS=os.getenv('REGISTRATIONS_URL','http://registrations:8000')
def internal_key():return os.getenv('INTERNAL_API_KEY','local-dev-internal-key')
def optional_uid(authorization):
 # Jeton facultatif : un evenement public reste lisible sans authentification.
 if not authorization or not authorization.startswith('Bearer '):return None
 try:return jwt.decode(authorization[7:],SECRET,algorithms=['HS256'])['sub']
 except Exception:return None
def can_read(db,e,authorization,x_internal_key):
 # Evenement prive : services internes (cle), organisateurs, inscrits et invitations acceptees.
 if e.visibility!='private' or secrets.compare_digest(x_internal_key or '',internal_key()):return True
 uid=optional_uid(authorization)
 if uid is None:return False
 if str(uid)==str(e.organizer_id) or db.query(Coorganizer).filter_by(event_id=e.id,user_id=str(uid)).first():return True
 try:
  # Route interne de registrations qui ne rappelle jamais events : pas de boucle.
  r=httpx.get(f'{REGISTRATIONS}/internal/events/{e.id}/members/{uid}',headers={'X-Internal-Key':internal_key()},timeout=5)
  r.raise_for_status();return bool(r.json().get('allowed'))
 except (httpx.HTTPError,ValueError):raise HTTPException(503,'Service inscriptions indisponible')
@app.get('/events/{event_id}')
def get_event(event_id:int,authorization:str|None=Header(default=None),x_internal_key:str|None=Header(default=None)):
 with Session() as db:
  e=db.get(Event,event_id)
  # 404 identique pour un evenement inexistant ou prive non autorise : pas de fuite d'existence.
  if not e or not can_read(db,e,authorization,x_internal_key):raise HTTPException(404,'Événement introuvable')
  return serialize(e)
@app.post('/events',status_code=201)
def create_event(data:Payload,uid=Depends(user_id)):
 with Session() as db:
  e=Event(**data.model_dump(),organizer_id=str(uid));db.add(e);db.commit();db.refresh(e);return serialize(e)
@app.put('/events/{event_id}')
def update_event(event_id:int,data:Payload,uid=Depends(user_id)):
 with Session() as db:
  e=db.get(Event,event_id)
  if not e:raise HTTPException(404,'Événement introuvable')
  check_organizer(db,e,uid)
  for k,v in data.model_dump().items():setattr(e,k,v)
  db.commit();db.refresh(e);return serialize(e)
@app.delete('/events/{event_id}',status_code=204)
def delete_event(event_id:int,uid=Depends(user_id)):
 with Session() as db:
  e=db.get(Event,event_id)
  if not e:raise HTTPException(404,'Événement introuvable')
  check_organizer(db,e,uid);db.delete(e);db.commit()


def check_organizer(db,event,uid):
 if str(uid)==str(event.organizer_id):return
 if not db.query(Coorganizer).filter_by(event_id=event.id,user_id=str(uid)).first():raise HTTPException(403,'Réservé aux organisateurs')
class AddOrganizer(BaseModel):
 user_id:int
@app.get('/events/{event_id}/organizers')
def list_organizers(event_id:int,authorization:str|None=Header(default=None),x_internal_key:str|None=Header(default=None)):
 with Session() as db:
  e=db.get(Event,event_id)
  if not e or not can_read(db,e,authorization,x_internal_key):raise HTTPException(404,'Événement introuvable')
  return [int(e.organizer_id)]+[int(c.user_id) for c in db.query(Coorganizer).filter_by(event_id=event_id).all()]
@app.post('/events/{event_id}/organizers',status_code=201)
def add_organizer(event_id:int,data:AddOrganizer,uid=Depends(user_id)):
 with Session() as db:
  e=db.get(Event,event_id)
  if not e:raise HTTPException(404,'Événement introuvable')
  if str(uid)!=str(e.organizer_id):raise HTTPException(403,'Seul le créateur peut nommer un organisateur')
  if str(data.user_id)==str(uid):raise HTTPException(400,'Déjà organisateur')
  if db.query(Coorganizer).filter_by(event_id=event_id,user_id=str(data.user_id)).first():raise HTTPException(409,'Déjà coorganisateur')
  c=Coorganizer(event_id=event_id,user_id=str(data.user_id));db.add(c);db.commit();return {'event_id':event_id,'user_id':data.user_id}
@app.get('/events/private/mine')
def private_events(uid=Depends(user_id)):
 with Session() as db:
  coids=[c.event_id for c in db.query(Coorganizer).filter_by(user_id=str(uid)).all()]
  return [serialize(e) for e in db.query(Event).all() if e.organizer_id==str(uid) or e.id in coids]


@app.get('/internal/users/{target_user_id}/owned-events')
def internal_owned_events(target_user_id: int, x_internal_key: str | None = Header(default=None)):
 import secrets
 if not secrets.compare_digest(x_internal_key or '', os.getenv('INTERNAL_API_KEY','local-dev-internal-key')):
  raise HTTPException(403,'Interdit')
 with Session() as db:
  return [{'id': e.id} for e in db.query(Event).filter(Event.organizer_id==str(target_user_id)).all()]

@app.delete('/internal/users/{target_user_id}')
def purge_user_data(target_user_id: int, x_internal_key: str | None = Header(default=None)):
 import secrets
 if not secrets.compare_digest(x_internal_key or '', os.getenv('INTERNAL_API_KEY','local-dev-internal-key')):
  raise HTTPException(403,'Interdit')
 with Session() as db:
  owned=[e.id for e in db.query(Event).filter(Event.organizer_id==str(target_user_id)).all()]
  if owned:
   db.query(Coorganizer).filter(Coorganizer.event_id.in_(owned)).delete(synchronize_session=False)
   db.query(Event).filter(Event.id.in_(owned)).delete(synchronize_session=False)
  db.query(Coorganizer).filter(Coorganizer.user_id==str(target_user_id)).delete(synchronize_session=False)
  db.commit()
 return {"status":"ok"}
