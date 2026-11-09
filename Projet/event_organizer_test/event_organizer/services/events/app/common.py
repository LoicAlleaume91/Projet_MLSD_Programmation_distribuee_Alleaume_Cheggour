import os
import jwt
from fastapi import Header, HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///./local.db')
engine = create_engine(DATABASE_URL, pool_pre_ping=True, connect_args={'check_same_thread': False} if DATABASE_URL.startswith('sqlite') else {})
Session = sessionmaker(bind=engine)
Base = declarative_base()
SECRET = os.getenv('JWT_SECRET','local-dev-secret-change-in-production')
def user_id(authorization: str | None = Header(default=None)):
    try:
        if not authorization or not authorization.startswith('Bearer '): raise ValueError('Missing bearer token')
        return jwt.decode(authorization[7:], SECRET, algorithms=['HS256'])['sub']
    except Exception: raise HTTPException(401, 'Authentification requise')
def admin_or_owner(uid, owner):
    if str(uid)!=str(owner): raise HTTPException(403, 'Action interdite')
