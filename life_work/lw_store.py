"""Attendance service; cloud requires PostgreSQL, SQLite is test-only."""
import hashlib,hmac,json,math,secrets,sqlite3,time,uuid
from contextlib import contextmanager
from datetime import datetime,timezone,date
from zoneinfo import ZoneInfo

SEOUL=ZoneInfo('Asia/Seoul')
DEFAULT={'company':'라이프기획사','gps_accuracy':None,'privacy':'','enabled':False}
DDL='''
CREATE TABLE IF NOT EXISTS lw_settings(id INTEGER PRIMARY KEY,data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lw_users(id TEXT PRIMARY KEY,name TEXT NOT NULL,email TEXT UNIQUE NOT NULL,password TEXT NOT NULL,role TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS lw_sessions(token TEXT PRIMARY KEY,user_id TEXT NOT NULL,expires DOUBLE PRECISION NOT NULL);
CREATE TABLE IF NOT EXISTS lw_attempts(email TEXT PRIMARY KEY,n INTEGER NOT NULL,until_at DOUBLE PRECISION NOT NULL);
CREATE TABLE IF NOT EXISTS lw_sites(id TEXT PRIMARY KEY,data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lw_consents(user_id TEXT PRIMARY KEY,scope TEXT NOT NULL,accepted_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lw_attendance(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,site_id TEXT NOT NULL,started TEXT NOT NULL,ended TEXT,data TEXT NOT NULL,request_id TEXT UNIQUE NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS lw_one_open ON lw_attendance(user_id) WHERE ended IS NULL;
CREATE INDEX IF NOT EXISTS lw_user_started ON lw_attendance(user_id,started);
CREATE TABLE IF NOT EXISTS lw_audit(id TEXT PRIMARY KEY,actor TEXT NOT NULL,action TEXT NOT NULL,entity TEXT NOT NULL,before_data TEXT,after_data TEXT,created TEXT NOT NULL);
'''
TABLES=('lw_settings','lw_users','lw_sessions','lw_attempts','lw_sites','lw_consents','lw_attendance','lw_audit')
def external_work(value):
 if value is None:return None
 if not isinstance(value,dict):raise ValueError('외근 정보를 확인해주세요.')
 place=required(value.get('place'),'외근 장소');purpose=required(value.get('purpose'),'외근 업무 내용')
 if len(place)>200 or len(purpose)>1000:raise ValueError('외근 장소는 200자, 업무 내용은 1000자 이내로 입력해주세요.')
 return {'place':place,'purpose':purpose}
def consent_scope(site,cfg,external=None):
 data={'site':site['id'],'lat':site['lat'],'lng':site['lng'],'radius':site['radius'],'privacy':cfg['privacy'],'accuracy':cfg['gps_accuracy']}
 if external:data['external_place']=external['place'];data['external_notice']='외근은 사무실 반경 제한 없이 현재 위치·장소·업무 내용을 저장합니다.'
 return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def now():return datetime.now(timezone.utc).isoformat()
def uid():return str(uuid.uuid4())
def required(v,label):
 if not isinstance(v,str) or not v.strip() or len(v)>4000:raise ValueError(label+'을 입력해주세요.')
 return v.strip()
def number(v,lo,hi,label):
 if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError(label+' 값을 확인해주세요.')
 return v
def password_hash(p):
 if not isinstance(p,str) or not 8<=len(p)<=200:raise ValueError('비밀번호는 8~200자로 입력해주세요.')
 salt=secrets.token_hex(16)
 return salt+':'+hashlib.pbkdf2_hmac('sha256',p.encode(),salt.encode(),600000).hex()
def verify(p,encoded):
 try:
  salt,digest=encoded.split(':');return hmac.compare_digest(hashlib.pbkdf2_hmac('sha256',str(p).encode(),salt.encode(),600000).hex(),digest)
 except (ValueError,TypeError):return False
def distance(a,b):
 r=math.pi/180;v=math.sin((a['lat']-b['lat'])*r/2)**2+math.cos(a['lat']*r)*math.cos(b['lat']*r)*math.sin((a['lng']-b['lng'])*r/2)**2
 return 12742000*math.atan2(math.sqrt(v),math.sqrt(max(0,1-v)))
def safe_user(u):return {k:u[k] for k in ('id','name','email','role','active')}
class Conn:
 def __init__(self,raw,pg):self.raw=raw;self.pg=pg
 def execute(self,sql,args=()):
  if self.pg:
   import re
   for t in TABLES:sql=re.sub(r'\b'+t+r'\b','lifework.'+t,sql)
   sql=sql.replace('?','%s')
  return self.raw.execute(sql,args)
 def lock(self):return self.execute('SELECT data FROM lw_settings WHERE id=1'+(' FOR UPDATE' if self.pg else '')).fetchone()
class Store:
 def __init__(self,url='',local=None):
  if not url and not local:raise ValueError('영구 데이터베이스 연결이 필요합니다. 임시 파일에 근무 기록을 저장하지 않습니다.')
  self.url=url;self.local=local
 @contextmanager
 def db(self):
  if self.url:
   import psycopg
   from psycopg.rows import dict_row
   raw=psycopg.connect(self.url,sslmode='require',row_factory=dict_row,connect_timeout=10,prepare_threshold=None)
  else:raw=sqlite3.connect(self.local,timeout=20);raw.row_factory=sqlite3.Row
  try:
   with raw:
    if not self.url:raw.execute('BEGIN IMMEDIATE')
    yield Conn(raw,bool(self.url))
  finally:raw.close()
 def initialize(self):
  with self.db() as c:
   if self.url:c.raw.execute('CREATE SCHEMA IF NOT EXISTS lifework')
   for statement in DDL.split(';'):
    if statement.strip():c.execute(statement)
   c.execute('INSERT INTO lw_settings VALUES(1,?) ON CONFLICT(id) DO NOTHING',(json.dumps(DEFAULT,ensure_ascii=False),))
   if self.url:
    c.raw.execute('REVOKE ALL ON SCHEMA lifework FROM PUBLIC')
    for t in TABLES:c.raw.execute('REVOKE ALL ON lifework.'+t+' FROM PUBLIC')
 def log(self,c,actor,action,entity,before=None,after=None):
  c.execute('INSERT INTO lw_audit VALUES(?,?,?,?,?,?,?)',(uid(),actor,action,entity,json.dumps(before,ensure_ascii=False) if before is not None else None,json.dumps(after,ensure_ascii=False) if after is not None else None,now()))
 def user(self,c,token,admin=False):
  u=c.execute('SELECT u.* FROM lw_users u JOIN lw_sessions s ON s.user_id=u.id WHERE s.token=? AND s.expires>? AND u.active=1',(hashlib.sha256(str(token).encode()).hexdigest(),time.time())).fetchone()
  if not u:raise ValueError('로그인이 필요합니다.')
  if admin and u['role']!='admin':raise ValueError('관리자 권한이 필요합니다.')
  return dict(u)
 def needs_setup(self):
  with self.db() as c:return not bool(c.execute('SELECT id FROM lw_users LIMIT 1').fetchone())
 def setup(self,name,email,pw,key,expected):
  if not expected or not hmac.compare_digest(str(key),str(expected)):raise ValueError('초기 설정 키를 확인해주세요.')
  digest=password_hash(pw);name=required(name,'이름');email=required(email,'아이디').lower()
  with self.db() as c:
   c.lock()
   if c.execute('SELECT id FROM lw_users LIMIT 1').fetchone():raise ValueError('이미 관리자 등록이 완료되었습니다.')
   rid=uid();c.execute('INSERT INTO lw_users VALUES(?,?,?,?,?,1)',(rid,name,email,digest,'admin'));self.log(c,rid,'관리자 등록',rid,None,{'name':name,'email':email})
 def login(self,email,pw,remember=False):
  email=str(email).strip().lower()[:200];token=None
  with self.db() as c:
   c.lock();c.execute('DELETE FROM lw_sessions WHERE expires<?',(time.time(),));a=c.execute('SELECT * FROM lw_attempts WHERE email=?',(email,)).fetchone()
   if a and a['until_at']>time.time() and a['n']>=8:raise ValueError('로그인 시도가 많습니다. 15분 후 다시 시도해주세요.')
   u=c.execute('SELECT * FROM lw_users WHERE email=?',(email,)).fetchone();encoded=u['password'] if u else 'dummy:'+('0'*64)
   if verify(str(pw)[:201],encoded) and u and u['active']:
    token=secrets.token_urlsafe(32);c.execute('INSERT INTO lw_sessions VALUES(?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),u['id'],time.time()+(30*86400 if remember else 28800)));c.execute('DELETE FROM lw_attempts WHERE email=?',(email,))
   else:
    n=a['n']+1 if a and a['until_at']>time.time() else 1;until=a['until_at'] if a and a['until_at']>time.time() else time.time()+900
    c.execute('INSERT INTO lw_attempts VALUES(?,?,?) ON CONFLICT(email) DO UPDATE SET n=excluded.n,until_at=excluded.until_at',(email,n,until))
  if not token:raise ValueError('아이디 또는 비밀번호를 확인해주세요.')
  return token
 def logout(self,token):
  with self.db() as c:c.execute('DELETE FROM lw_sessions WHERE token=?',(hashlib.sha256(str(token).encode()).hexdigest(),))
 def recover_admin(self,email,new_password,key,expected):
  email=required(email,'관리자 아이디').lower();allowed=False
  with self.db() as c:
   c.lock();limit=c.execute('SELECT * FROM lw_attempts WHERE email=?',('recovery:'+email,)).fetchone()
   if limit and limit['until_at']>time.time() and limit['n']>=8:raise ValueError('복구 시도가 많습니다. 15분 후 다시 시도해주세요.')
   allowed=bool(expected) and hmac.compare_digest(str(key).encode(),str(expected).encode())
   u=c.execute("SELECT * FROM lw_users WHERE email=? AND role='admin' AND active=1",(email,)).fetchone() if allowed else None
   if allowed and u:
    digest=password_hash(new_password);c.execute('UPDATE lw_users SET password=? WHERE id=?',(digest,u['id']));c.execute('DELETE FROM lw_sessions WHERE user_id=?',(u['id'],));c.execute('DELETE FROM lw_attempts WHERE email IN (?,?)',(email,'recovery:'+email));self.log(c,u['id'],'관리자 비밀번호 복구',u['id'],None,{'email':email,'sessions_revoked':True})
   else:
    allowed=False;n=limit['n']+1 if limit and limit['until_at']>time.time() else 1;until=limit['until_at'] if limit and limit['until_at']>time.time() else time.time()+900
    c.execute('INSERT INTO lw_attempts VALUES(?,?,?) ON CONFLICT(email) DO UPDATE SET n=excluded.n,until_at=excluded.until_at',('recovery:'+email,n,until))
  if not allowed:raise ValueError('관리자 아이디와 초기 설정 키를 확인해주세요.')
 def state(self,token):
  with self.db() as c:
   u=self.user(c,token);admin=u['role']=='admin';where='' if admin else ' WHERE user_id=?';args=() if admin else (u['id'],)
   records=[{**dict(r),'data':json.loads(r['data'])} for r in c.execute('SELECT * FROM lw_attendance'+where+' ORDER BY started DESC LIMIT 2000',args).fetchall()]
   return {'user':safe_user(u),'users':[safe_user(r) for r in c.execute('SELECT * FROM lw_users'+('' if admin else ' WHERE id=?'),() if admin else (u['id'],)).fetchall()],'settings':json.loads(c.execute('SELECT data FROM lw_settings WHERE id=1').fetchone()['data']),'sites':[{'id':r['id'],**json.loads(r['data'])} for r in c.execute('SELECT * FROM lw_sites').fetchall()],'records':records,'audit':[dict(r) for r in c.execute('SELECT * FROM lw_audit ORDER BY created DESC LIMIT 200').fetchall()] if admin else []}
 def save_settings(self,token,cfg):
  new={'company':required(cfg['company'],'회사명'),'gps_accuracy':number(cfg['gps_accuracy'],1,1000,'GPS 허용 오차'),'privacy':required(cfg['privacy'],'위치정보 안내'),'enabled':bool(cfg['enabled'])}
  with self.db() as c:
   u=self.user(c,token,True);old=json.loads(c.lock()['data']);c.execute('UPDATE lw_settings SET data=? WHERE id=1',(json.dumps(new,ensure_ascii=False),));self.log(c,u['id'],'출퇴근 설정 변경','settings',old,new)
 def consent_status(self,token,site_id,external=None):
  external=external_work(external)
  with self.db() as c:
   u=self.user(c,token);r=c.execute('SELECT data FROM lw_sites WHERE id=?',(site_id,)).fetchone()
   if not r:raise ValueError('근무지를 선택해주세요.')
   cfg=json.loads(c.execute('SELECT data FROM lw_settings WHERE id=1').fetchone()['data']);scope=consent_scope({'id':site_id,**json.loads(r['data'])},cfg,external)
   saved=c.execute('SELECT scope FROM lw_consents WHERE user_id=?',(u['id'],)).fetchone()
   return scope,bool(saved and saved['scope']==scope)
 def accept_consent(self,token,site_id,expected_scope,external=None):
  external=external_work(external)
  with self.db() as c:
   u=self.user(c,token);cfg=json.loads(c.lock()['data']);r=c.execute('SELECT data FROM lw_sites WHERE id=?',(site_id,)).fetchone()
   if not r:raise ValueError('근무지를 선택해주세요.')
   site={'id':site_id,**json.loads(r['data'])};scope=consent_scope(site,cfg,external)
   if scope!=expected_scope:raise ValueError('위치정보 안내가 변경되었습니다. 새로고침 후 다시 확인해주세요.')
   c.execute('INSERT INTO lw_consents VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET scope=excluded.scope,accepted_at=excluded.accepted_at',(u['id'],scope,now()));self.log(c,u['id'],'위치정보 수집 동의',site_id,None,{'scope':scope,'site':site['name'],'privacy':cfg['privacy'],'external':external})
 def save_site(self,token,data):
  site={'name':required(data['name'],'근무지명'),'lat':number(data['lat'],-90,90,'위도'),'lng':number(data['lng'],-180,180,'경도'),'radius':number(data['radius'],1,10000,'반경'),'from':data.get('from'),'to':data.get('to'),'active':bool(data.get('active',True))}
  for k in ('from','to'):
   if site[k]:date.fromisoformat(site[k])
  if site['from'] and site['to'] and site['from']>site['to']:raise ValueError('사용 기간을 확인해주세요.')
  rid=data.get('id') or uid()
  with self.db() as c:
   u=self.user(c,token,True);c.lock();old=c.execute('SELECT data FROM lw_sites WHERE id=?',(rid,)).fetchone();c.execute('INSERT INTO lw_sites VALUES(?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data',(rid,json.dumps(site,ensure_ascii=False)));self.log(c,u['id'],'근무지 저장',rid,json.loads(old['data']) if old else None,site)
 def add_user(self,token,name,email,pw,role):
  if role not in ('admin','employee'):raise ValueError('권한을 확인해주세요.')
  name=required(name,'이름');email=required(email,'아이디').lower();digest=password_hash(pw);rid=uid()
  with self.db() as c:
   u=self.user(c,token,True);c.lock();c.execute('INSERT INTO lw_users VALUES(?,?,?,?,?,1)',(rid,name,email,digest,role));self.log(c,u['id'],'직원 등록',rid,None,{'name':name,'email':email,'role':role})
 def active(self,token,rid,active):
  with self.db() as c:
   u=self.user(c,token,True);c.lock()
   if rid==u['id']:raise ValueError('본인 계정은 비활성화할 수 없습니다.')
   old=c.execute('SELECT * FROM lw_users WHERE id=?',(rid,)).fetchone()
   if not old:raise ValueError('직원이 없습니다.')
   c.execute('UPDATE lw_users SET active=? WHERE id=?',(int(active),rid));c.execute('DELETE FROM lw_sessions WHERE user_id=?',(rid,));self.log(c,u['id'],'계정 상태 변경',rid,safe_user(old),{'active':active})
 def change_password(self,token,current,new):
  digest=password_hash(new)
  with self.db() as c:
   u=self.user(c,token);c.lock()
   if not verify(current,u['password']):raise ValueError('현재 비밀번호가 다릅니다.')
   c.execute('UPDATE lw_users SET password=? WHERE id=?',(digest,u['id']));c.execute('DELETE FROM lw_sessions WHERE user_id=?',(u['id'],));self.log(c,u['id'],'비밀번호 변경',u['id'])
 def punch(self,token,site_id,kind,loc,consent,request_id,external=None):
  external=external_work(external)
  if not consent:raise ValueError('위치정보 안내를 확인하고 동의해주세요.')
  if kind not in ('in','out'):raise ValueError('출퇴근 구분을 확인해주세요.')
  with self.db() as c:
   u=self.user(c,token);cfg=json.loads(c.lock()['data'])
   if not cfg['enabled'] or cfg['gps_accuracy'] is None:raise ValueError('관리자가 출퇴근 설정을 먼저 완료해야 합니다.')
   r=c.execute('SELECT data FROM lw_sites WHERE id=?',(site_id,)).fetchone()
   if not r:raise ValueError('근무지를 선택해주세요.')
   site=json.loads(r['data']);today=datetime.now(SEOUL).date().isoformat()
   saved=c.execute('SELECT scope FROM lw_consents WHERE user_id=?',(u['id'],)).fetchone()
   if not saved or saved['scope']!=consent_scope({'id':site_id,**site},cfg,external):raise ValueError('이 근무지의 위치정보 수집 안내를 확인하고 동의해주세요.')
   if not site['active']:raise ValueError('사용 중지된 근무지입니다. 관리자에게 근무지 사용을 켜 달라고 요청해주세요.')
   if site['from'] and today<site['from']:raise ValueError('근무지 사용 시작일은 '+site['from']+'입니다. 관리자에게 사용 기간을 확인해주세요.')
   if site['to'] and today>site['to']:raise ValueError('근무지 사용 종료일('+site['to']+')이 지났습니다. 관리자에게 사용 기간을 확인해주세요.')
   gps={'lat':number(loc.get('lat'),-90,90,'위도'),'lng':number(loc.get('lng'),-180,180,'경도'),'accuracy':number(loc.get('accuracy'),0,cfg['gps_accuracy'],'GPS 오차'),'captured_at':number(loc.get('capturedAt'),time.time()*1000-60000,time.time()*1000+5000,'위치 확인 시각'),'consent_at':now()}
   gps['external']=external
   if not external and distance(gps,site)+gps['accuracy']>site['radius']:raise ValueError('근무지 반경 밖이거나 GPS 오차가 큽니다. 외근이면 외근을 선택하고 장소와 업무를 입력해주세요.')
   required(request_id,'요청 식별자');opened=c.execute('SELECT * FROM lw_attendance WHERE user_id=? AND ended IS NULL',(u['id'],)).fetchone();at=now()
   if kind=='in':
    if opened:raise ValueError('이미 출근한 상태입니다.')
    rid=uid();data={'in':gps,'siteName':('외근 · '+external['place']) if external else site['name'],'privacy':cfg['privacy']};c.execute('INSERT INTO lw_attendance VALUES(?,?,?,?,NULL,?,?)',(rid,u['id'],site_id,at,json.dumps(data,ensure_ascii=False),request_id));self.log(c,u['id'],'외근 출근' if external else '출근',rid,None,{'started':at,'site':site['name'],'external':external})
   else:
    if not opened:raise ValueError('출근 기록이 없습니다.')
    data=json.loads(opened['data']);data['out']=gps;data['outSite']=('외근 · '+external['place']) if external else site['name'];c.execute('UPDATE lw_attendance SET ended=?,data=? WHERE id=? AND ended IS NULL',(at,json.dumps(data,ensure_ascii=False),opened['id']));self.log(c,u['id'],'외근 퇴근' if external else '퇴근',opened['id'],{'ended':None},{'ended':at,'site':site['name'],'external':external})
 def correct(self,token,rid,started,ended,reason):
  reason=required(reason,'수정 사유');start=datetime.fromisoformat(started);end=datetime.fromisoformat(ended) if ended else None
  if not start.tzinfo or end and not end.tzinfo:raise ValueError('시간대가 필요합니다.')
  if end and (end<start or (end-start).total_seconds()>7*86400):raise ValueError('출퇴근 시간을 확인해주세요.')
  with self.db() as c:
   u=self.user(c,token,True);c.lock();old=c.execute('SELECT * FROM lw_attendance WHERE id=?',(rid,)).fetchone()
   if not old:raise ValueError('기록이 없습니다.')
   data=json.loads(old['data']);data['corrected']=True;c.execute('UPDATE lw_attendance SET started=?,ended=?,data=? WHERE id=?',(start.astimezone(timezone.utc).isoformat(),end.astimezone(timezone.utc).isoformat() if end else None,json.dumps(data,ensure_ascii=False),rid));self.log(c,u['id'],'근태 수정',rid,dict(old),{'started':started,'ended':ended,'reason':reason})
 def export(self,token,month):
  with self.db() as c:
   u=self.user(c,token,True);rows=[]
   for r in c.execute('SELECT a.*,u.name FROM lw_attendance a JOIN lw_users u ON u.id=a.user_id ORDER BY started').fetchall():
    start=datetime.fromisoformat(r['started']).astimezone(SEOUL)
    if start.strftime('%Y-%m')!=month:continue
    end=datetime.fromisoformat(r['ended']).astimezone(SEOUL) if r['ended'] else None
    data=json.loads(r['data']);external=data.get('in',{}).get('external') or {};out_external=data.get('out',{}).get('external') or {}
    rows.append({'직원':r['name'],'출근(한국시간)':start.strftime('%Y-%m-%d %H:%M'),'퇴근(한국시간)':end.strftime('%Y-%m-%d %H:%M') if end else '근무 중','근무지':data['siteName'],'총 분':int((end-start).total_seconds()/60) if end else None,'퇴근 장소':data.get('outSite',''),'외근 업무':' / '.join(x for x in [external.get('purpose'),out_external.get('purpose')] if x)})
   self.log(c,u['id'],'엑셀 다운로드',month,None,{'rows':len(rows)});return rows

