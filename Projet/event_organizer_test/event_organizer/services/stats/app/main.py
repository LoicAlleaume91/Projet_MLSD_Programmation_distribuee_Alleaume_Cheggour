import os
from collections import Counter
import httpx
from fastapi import FastAPI, Depends, HTTPException, Header
from .common import user_id
app=FastAPI(title='Statistiques')
EVENTS=os.getenv('EVENTS_URL','http://localhost:8001');REG=os.getenv('REGISTRATIONS_URL','http://localhost:8002')
@app.get('/health')
def health():return {'status':'ok'}
@app.get('/stats/me')
def my_stats(uid=Depends(user_id),authorization:str|None=Header(default=None)):
 try:
  with httpx.Client(timeout=5) as c:
   er=c.get(f'{EVENTS}/events');rr=c.get(f'{REG}/registrations',params={'user_id':uid},headers={'Authorization':authorization});er.raise_for_status();rr.raise_for_status()
   events=er.json();regs=rr.json()
 except httpx.HTTPError:raise HTTPException(503,'Services indisponibles')
 by_id={e['id']:e for e in events};participated=[by_id[r['event_id']] for r in regs if r['event_id'] in by_id]
 organized=[e for e in events if str(e['organizer_id'])==str(uid)]
 categories=Counter(e['category'] for e in participated);months=Counter(e['start_at'][:7] for e in participated)
 return {'participations':len(regs),'organized':len(organized),'categories':dict(categories),'months':dict(sorted(months.items())),'events':participated}
