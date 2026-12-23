from datetime import datetime, timedelta, timezone
import os, secrets, hashlib, smtplib, httpx
from email.message import EmailMessage
from sqlalchemy import DateTime
from fastapi import FastAPI, Depends, HTTPException, Header
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import Column, Integer, String, UniqueConstraint, or_
from passlib.context import CryptContext
import jwt
from .common import Base, engine, Session, SECRET, user_id
app=FastAPI(title='Utilisateurs')
class User(Base):
 __tablename__='users'
 id=Column(Integer,primary_key=True);email=Column(String(200),unique=True,nullable=False);name=Column(String(120),nullable=False);password=Column(String(255),nullable=False)
class PasswordReset(Base):
 __tablename__='password_resets'
 id=Column(Integer,primary_key=True)
 user_id=Column(Integer,nullable=False,index=True)
 token_hash=Column(String(64),nullable=False,unique=True,index=True)
 expires_at=Column(DateTime(timezone=True),nullable=False)
 used_at=Column(DateTime(timezone=True),nullable=True)
 created_at=Column(DateTime(timezone=True),nullable=False)
Base.metadata.create_all(engine)
ctx=CryptContext(schemes=['bcrypt'],deprecated='auto')
class Register(BaseModel):
 email:str;name:str=Field(min_length=1,max_length=120);password:str=Field(min_length=8)
class Login(BaseModel):
 email:str;password:str
@app.get('/health')
def health():return {'status':'ok'}
@app.post('/register',status_code=201)
def register(data:Register):
 with Session() as db:
  if db.query(User).filter(User.email==data.email.lower()).first():raise HTTPException(409,'Email déjà utilisé')
  u=User(email=data.email.lower(),name=data.name,password=ctx.hash(data.password));db.add(u);db.commit();db.refresh(u)
  return {'id':u.id,'name':u.name,'email':u.email}
@app.post('/login')
def login(data:Login):
 with Session() as db:
  u=db.query(User).filter(User.email==data.email.lower()).first()
  if not u or not ctx.verify(data.password,u.password):raise HTTPException(401,'Identifiants invalides')
  token=jwt.encode({'sub':str(u.id),'exp':datetime.now(timezone.utc)+timedelta(hours=12)},SECRET,algorithm='HS256')
  return {'access_token':token,'token_type':'bearer','user':{'id':u.id,'name':u.name,'email':u.email}}
class UpdatePseudo(BaseModel):
 name: str = Field(min_length=1, max_length=120)

@app.patch('/me/pseudo')
def update_pseudo(data: UpdatePseudo, uid=Depends(user_id)):
 # Unicode, espaces, chiffres, symboles et emoji autorisés.
 # Seuls les pseudos vides ou composés d'espaces sont refusés.
 name = data.name.strip()
 if not name:
  raise HTTPException(422, 'Le pseudo ne peut pas être vide')
 if any(ord(c) < 32 or ord(c) == 127 for c in name):
  raise HTTPException(422, 'Les caractères de contrôle sont interdits')
 with Session() as db:
  u = db.get(User, int(uid))
  if not u:
   raise HTTPException(404, 'Utilisateur introuvable')
  u.name = name
  db.commit()
  return {'id': u.id, 'name': u.name, 'email': u.email}

@app.get('/me')
def me(uid=Depends(user_id)):
 with Session() as db:
  u=db.get(User,int(uid))
  if not u:raise HTTPException(404,'Utilisateur introuvable')
  return {'id':u.id,'name':u.name,'email':u.email}


# Relations sociales : une demande devient une amitié après acceptation.
class Friendship(Base):
 __tablename__='friendships'
 id=Column(Integer,primary_key=True)
 sender_id=Column(Integer,nullable=False)
 receiver_id=Column(Integer,nullable=False)
 status=Column(String(20),nullable=False,default='pending')
class FriendRequest(BaseModel):
 receiver_id:int

def public_user(u):return {'id':u.id,'name':u.name}
def friendship_data(db,f):
 return {'id':f.id,'sender_id':f.sender_id,'receiver_id':f.receiver_id,'status':f.status}
@app.get('/users/search')
def search_users(q:str='',uid=Depends(user_id)):
 with Session() as db:
  return [public_user(u) for u in db.query(User).filter(User.id!=int(uid),User.name.ilike('%'+q[:80]+'%')).limit(30).all()]
@app.get('/friends')
def friends(uid=Depends(user_id)):
 with Session() as db:
  relations=db.query(Friendship).filter(or_(Friendship.sender_id==int(uid),Friendship.receiver_id==int(uid))).all()
  return [{**friendship_data(db,f),'user':public_user(db.get(User,f.receiver_id if f.sender_id==int(uid) else f.sender_id))} for f in relations]
@app.post('/friends/request',status_code=201)
def send_friend_request(data:FriendRequest,uid=Depends(user_id)):
 if data.receiver_id==int(uid):raise HTTPException(400,'Impossible de devenir son propre ami')
 with Session() as db:
  if not db.get(User,data.receiver_id):raise HTTPException(404,'Utilisateur introuvable')
  old=db.query(Friendship).filter(or_((Friendship.sender_id==int(uid))&(Friendship.receiver_id==data.receiver_id),(Friendship.sender_id==data.receiver_id)&(Friendship.receiver_id==int(uid)))).first()
  if old:raise HTTPException(409,'Demande ou amitié déjà existante')
  f=Friendship(sender_id=int(uid),receiver_id=data.receiver_id,status='pending');db.add(f);db.commit();db.refresh(f);return {'id':f.id,'status':f.status}
@app.post('/friends/{friendship_id}/accept')
def accept_friend(friendship_id:int,uid=Depends(user_id)):
 with Session() as db:
  f=db.get(Friendship,friendship_id)
  if not f:raise HTTPException(404,'Demande introuvable')
  if f.receiver_id!=int(uid) or f.status!='pending':raise HTTPException(403,'Demande non autorisée')
  f.status='accepted';db.commit();return {'status':'accepted'}
@app.delete('/friends/{friendship_id}',status_code=204)
def remove_friend(friendship_id:int,uid=Depends(user_id)):
 with Session() as db:
  f=db.get(Friendship,friendship_id)
  if not f:raise HTTPException(404,'Relation introuvable')
  if int(uid) not in (f.sender_id,f.receiver_id):raise HTTPException(403,'Action interdite')
  db.delete(f);db.commit()
@app.get('/internal/friends/{user_id_a}/{user_id_b}')
def are_friends(user_id_a:int,user_id_b:int,x_internal_key:str|None=Header(default=None)):
 if not secrets.compare_digest(x_internal_key or '',os.getenv('INTERNAL_API_KEY','local-dev-internal-key')):raise HTTPException(403,'Interdit')
 with Session() as db:
  f=db.query(Friendship).filter(Friendship.status=='accepted').filter(or_((Friendship.sender_id==user_id_a)&(Friendship.receiver_id==user_id_b),(Friendship.sender_id==user_id_b)&(Friendship.receiver_id==user_id_a))).first()
  return {'friends':bool(f)}
Base.metadata.create_all(engine)


# Récupération de mot de passe : jeton aléatoire à usage unique, valable 15 minutes.
class ForgotPassword(BaseModel):
 email:str
class ResetPassword(BaseModel):
 token:str=Field(min_length=20,max_length=256)
 password:str=Field(min_length=8,max_length=72)

def send_reset_email(address,link):
 host=os.getenv('SMTP_HOST')
 if not host:return False
 mail=EmailMessage()
 mail['Subject']='Ensemble - réinitialisation de votre mot de passe'
 mail['From']=os.getenv('SMTP_FROM','noreply@example.invalid')
 mail['To']=address
 mail.set_content('Pour réinitialiser votre mot de passe (lien valable 15 minutes) :\n'+link+'\nSi vous n’êtes pas à l’origine de cette demande, ignorez ce message.')
 port=int(os.getenv('SMTP_PORT','587'))
 with smtplib.SMTP(host,port,timeout=10) as server:
  server.starttls()
  if os.getenv('SMTP_USER'):server.login(os.getenv('SMTP_USER'),os.getenv('SMTP_PASSWORD',''))
  server.send_message(mail)
 return True

@app.post('/password/forgot')
def forgot_password(data:ForgotPassword):
 # Même réponse pour un compte existant ou inconnu (anti-énumération).
 result={'message':'Si ce compte existe, les instructions de réinitialisation ont été envoyées.'}
 with Session() as db:
  u=db.query(User).filter(User.email==data.email.strip().lower()).first()
  if not u:return result
  now=datetime.now(timezone.utc)
  # Limitation à une demande par minute pour ce compte.
  recent=db.query(PasswordReset).filter(PasswordReset.user_id==u.id).order_by(PasswordReset.created_at.desc()).first()
  if recent and recent.created_at.replace(tzinfo=timezone.utc)>now-timedelta(minutes=1):return result
  raw=secrets.token_urlsafe(32)
  reset=PasswordReset(user_id=u.id,token_hash=hashlib.sha256(raw.encode()).hexdigest(),created_at=now,expires_at=now+timedelta(minutes=15))
  db.add(reset);db.commit()
  base=os.getenv('PUBLIC_APP_URL','http://localhost:8080').rstrip('/')
  link=base+'/?reset_token='+raw
  if os.getenv('RESET_DEV_MODE','false').lower()=='true':
   # Uniquement pour démonstration locale. Ne jamais activer sur un serveur public.
   result['dev_reset_link']=link
  else:
   try:send_reset_email(u.email,link)
   except Exception:
    # Ne pas divulguer l'existence du compte, même en cas d'erreur SMTP.
    pass
 return result

@app.post('/password/reset')
def reset_password(data:ResetPassword):
 digest=hashlib.sha256(data.token.encode()).hexdigest()
 now=datetime.now(timezone.utc)
 with Session() as db:
  reset=db.query(PasswordReset).filter(PasswordReset.token_hash==digest).with_for_update().first()
  if not reset or reset.used_at is not None or reset.expires_at.replace(tzinfo=timezone.utc)<=now:
   raise HTTPException(400,'Lien invalide, expiré ou déjà utilisé')
  u=db.get(User,reset.user_id)
  if not u:raise HTTPException(400,'Lien invalide')
  u.password=ctx.hash(data.password)
  for entry in db.query(PasswordReset).filter(PasswordReset.user_id==u.id,PasswordReset.used_at.is_(None)).all():
   entry.used_at=now
  db.commit()
 return {'message':'Mot de passe modifié. Vous pouvez vous connecter.'}


# Suppression du compte : confirmation par mot de passe, nettoyage des services,
# puis suppression du compte et des relations sociales.
class DeleteAccount(BaseModel):
 password: str
 confirmation: str

@app.delete('/me')
def delete_my_account(data: DeleteAccount, uid=Depends(user_id)):
 if data.confirmation != 'SUPPRIMER':
  raise HTTPException(400, 'Confirmation SUPPRIMER requise')
 with Session() as db:
  u=db.get(User,int(uid))
  if not u: raise HTTPException(404,'Compte introuvable')
  if not ctx.verify(data.password,u.password):
   raise HTTPException(403,'Mot de passe incorrect')
  # Ne jamais effacer le compte tant que les autres services n'ont pas confirmé.
  headers={'X-Internal-Key':os.getenv('INTERNAL_API_KEY','local-dev-internal-key')}
  try:
   with httpx.Client(timeout=15) as client:
    for service in ('registrations','events'):
     response=client.delete(f'http://{service}:8000/internal/users/{uid}',headers=headers)
     response.raise_for_status()
  except (httpx.HTTPError, ValueError) as exc:
   raise HTTPException(503,'Suppression incomplète : un service est indisponible. Réessayez.') from exc
  db.query(Friendship).filter(or_(Friendship.sender_id==int(uid),Friendship.receiver_id==int(uid))).delete(synchronize_session=False)
  db.query(PasswordReset).filter(PasswordReset.user_id==int(uid)).delete(synchronize_session=False)
  db.delete(u)
  db.commit()
 return {'message':'Compte supprimé'}


@app.get('/internal/users/{lookup_user_id}/summary')
def internal_user_summary(lookup_user_id: int, x_internal_key: str | None = Header(default=None)):
 if not secrets.compare_digest(x_internal_key or '', os.getenv('INTERNAL_API_KEY','local-dev-internal-key')):
  raise HTTPException(403,'Interdit')
 with Session() as db:
  person=db.get(User,lookup_user_id)
  if not person:raise HTTPException(404,'Utilisateur introuvable')
  return {'id':person.id,'name':person.name}
