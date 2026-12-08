from pathlib import Path
import sys,secrets,io,zipfile,html
from datetime import datetime,date
from zoneinfo import ZoneInfo
import streamlit as st
import streamlit.components.v1 as components
ROOT=Path(__file__).parent
sys.path.insert(0,str(ROOT))
import importlib,lw_store
importlib.reload(lw_store)
from lw_store import Store,SEOUL

st.set_page_config(page_title='LIFE WORK · 라이프기획사',page_icon='🕘',layout='wide',initial_sidebar_state='collapsed')
st.markdown('''<style>@media(max-width:640px){.block-container{padding:1rem!important;padding-bottom:3rem!important}h1{font-size:1.6rem!important}div.stButton>button{width:100%;min-height:52px}input,textarea{font-size:16px!important}div[data-testid="stMetric"]{padding:12px!important}}</style>''',unsafe_allow_html=True)
st.markdown('''<style>.block-container{max-width:1200px;padding-top:2rem}h1{font-size:2rem!important}div.stButton>button{min-height:48px}div[data-testid="stMetric"]{background:var(--secondary-background-color);padding:16px;border-radius:12px}div.stForm{border-radius:14px}</style>''',unsafe_allow_html=True)
bridge=components.declare_component('life_work_gps',path=str(ROOT/'gps_component'))
def storage_command(action,token=''):
 st.session_state['storage_command']={'action':action,'token':token,'id':secrets.token_urlsafe(12)}
def setting(key,default=''):
 try:return st.secrets.get(key,default)
 except Exception:return default
def connection_url():
 url=str(setting('LIFE_DATABASE_URL',setting('DATABASE_URL')))
 if url:return url
 pw=str(setting('DB_PASSWORD'))
 if not pw:return ''
 from psycopg.conninfo import make_conninfo
 return make_conninfo(host=str(setting('DB_HOST')),port=int(setting('DB_PORT',5432)),dbname=str(setting('DB_NAME','postgres')),user=str(setting('DB_USER')),password=pw,sslmode='require')
@st.cache_resource
def prepare_database(url,schema_version):
 Store(url=url).initialize()
 return True
def do(fn,message='저장했습니다.'):
 try:fn();st.session_state['notice']=message;st.rerun()
 except ValueError as e:st.error(str(e))
 except Exception:st.error('저장하지 못했습니다. 중복 아이디 또는 서버 연결 상태를 확인해주세요.')
def show_time(value):
 return datetime.fromisoformat(value).astimezone(SEOUL).strftime('%Y-%m-%d %H:%M') if value else '—'
def workbook(rows):
 columns=['직원','출근(한국시간)','퇴근(한국시간)','근무지','총 분','퇴근 장소','외근 업무']
 def cell(v):
  if isinstance(v,(int,float)):return '<c><v>'+str(v)+'</v></c>'
  clean=''.join(c for c in str(v if v is not None else '') if ord(c)>=32 or c in '\n\t\r')
  return '<c t="inlineStr"><is><t xml:space="preserve">'+html.escape(clean)+'</t></is></c>'
 ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main';rel='http://schemas.openxmlformats.org/package/2006/relationships';office='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
 files={'[Content_Types].xml':'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>','_rels/.rels':f'<Relationships xmlns="{rel}"><Relationship Id="rId1" Type="{office}/officeDocument" Target="xl/workbook.xml"/></Relationships>','xl/workbook.xml':f'<workbook xmlns="{ns}" xmlns:r="{office}"><sheets><sheet name="출퇴근" sheetId="1" r:id="rId1"/></sheets></workbook>','xl/_rels/workbook.xml.rels':f'<Relationships xmlns="{rel}"><Relationship Id="rId1" Type="{office}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>','xl/worksheets/sheet1.xml':f'<worksheet xmlns="{ns}"><sheetData>'+''.join('<row>'+''.join(cell(v) for v in r)+'</row>' for r in [columns]+[[r[k] for k in columns] for r in rows])+'</sheetData></worksheet>'}
 out=io.BytesIO()
 with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
  for k,v in files.items():z.writestr(k,'<?xml version="1.0" encoding="UTF-8"?>'+v)
 return out.getvalue()

st.title('LIFE WORK')
st.caption('라이프기획사 · 간편 출퇴근 관리')
try:url=connection_url()
except Exception:url=''
if not url:
 st.info('온라인 저장소 연결 준비 중입니다. 출퇴근 기록을 잃지 않도록 영구 저장소가 연결되기 전에는 기록을 받지 않습니다.')
 st.write('출퇴근 전용 저장소를 준비하고 있습니다. 직원은 별도의 설치나 서버 설정을 하지 않아도 됩니다.')
 st.caption('필요한 설정: LIFE_DATABASE_URL 또는 DATABASE_URL. 기존 DB_HOST·DB_PORT·DB_NAME·DB_USER·DB_PASSWORD 형식도 지원합니다. 첫 관리자 등록에는 LIFE_SETUP_KEY를 사용합니다.')
 st.stop()
try:
 prepare_database(url,'lifework-schema-2')
 store=Store(url=url)
except Exception as exc:
 st.error('저장소에 연결하거나 전용 테이블을 준비하지 못했습니다. 연결 정보와 lifework 스키마 생성 권한을 확인해주세요. 임시 저장으로 대체하지 않습니다.')
 code=getattr(exc,'sqlstate',None);message=str(exc).lower()
 if code=='42501':reason='저장소 권한 부족'
 elif code in ('28P01','28000') or 'password authentication failed' in message:reason='저장소 로그인 정보 불일치'
 elif 'tenant or user not found' in message:reason='저장소 계정 또는 프로젝트 식별 정보 불일치'
 elif 'translate host' in message or 'name or service not known' in message or 'could not resolve' in message:reason='저장소 주소 확인 실패'
 elif 'network is unreachable' in message:reason='저장소 네트워크 경로 확인 필요'
 elif 'timeout' in message or 'timed out' in message:reason='저장소 응답 시간 초과 또는 휴면 상태'
 elif 'connection refused' in message:reason='저장소 연결 거부'
 elif code=='3D000':reason='데이터베이스 이름 확인 필요'
 else:reason='연결 또는 초기화 확인 필요 ('+type(exc).__name__+')'
 st.caption('연결 진단: '+reason)
 st.stop()
if store.needs_setup():
 st.subheader('첫 관리자 등록')
 setup_key=str(setting('LIFE_SETUP_KEY'))
 if not setup_key:st.info('관리자가 Settings → Secrets에 LIFE_SETUP_KEY를 설정해야 합니다. 이 키는 직원에게 전달하지 마세요.');st.stop()
 with st.form('setup'):
  name=st.text_input('관리자 이름');email=st.text_input('로그인 아이디');pw=st.text_input('비밀번호 (8자 이상)',type='password');pw_confirm=st.text_input('비밀번호 확인',type='password');key=st.text_input('초기 설정 키',type='password')
  submitted=st.form_submit_button('관리자 등록',type='primary')
 if submitted:
  if pw!=pw_confirm:st.error('비밀번호와 확인 칸이 일치하지 않습니다.')
  else:do(lambda:store.setup(name,email,pw,key,setup_key),'관리자가 등록되었습니다. 로그인해주세요.')
 st.stop()
if 'notice' in st.session_state:st.success(st.session_state.pop('notice'))
command=st.session_state.get('storage_command',{'action':'read','id':'initial','token':''})
saved=bridge(mode='auth',command=command,key='device_login',default=None)
if saved and saved.get('id')==command['id']:
 if command['action']=='read' and not st.session_state.get('storage_loaded'):
  st.session_state['storage_loaded']=True
  if saved.get('token') and not st.session_state.get('auth'):st.session_state['auth']=saved['token']
 elif command['action']!='read':
  st.session_state.pop('storage_command',None);st.session_state['storage_loaded']=True
  if saved.get('error'):st.warning('브라우저가 로그인 저장을 허용하지 않았습니다. 현재 창에서는 이용할 수 있습니다.')
if st.session_state.get('storage_command'):st.info('기기 로그인 설정을 반영하고 있습니다…');st.stop()
token=st.session_state.get('auth','')
try:state=store.state(token) if token else None
except ValueError:
 state=None;st.session_state.pop('auth',None);storage_command('clear');st.rerun()
except Exception:st.error('서버 연결에 실패했습니다. 잠시 후 새로고침해주세요.');st.stop()
if not state:
 with st.form('login'):
  st.subheader('로그인');email=st.text_input('아이디');pw=st.text_input('비밀번호',type='password');remember=st.checkbox('이 기기에서 로그인 유지 (30일 · 개인 기기 전용)',value=False);submitted=st.form_submit_button('로그인',type='primary')
 if submitted:
  try:
   st.session_state['auth']=store.login(email,pw,remember);storage_command('write' if remember else 'clear',st.session_state['auth'] if remember else '');st.rerun()
  except ValueError as e:st.error(str(e))
  except Exception:st.error('서버 연결을 확인해주세요.')
 st.caption('가입할 때 정한 앱 비밀번호로 로그인하세요. 저장소 비밀번호나 초기 설정 키와는 별개입니다.')
 with st.expander('관리자 비밀번호 다시 설정'):
  st.write('초기 설정 키를 가진 관리자만 사용할 수 있습니다. 출퇴근 기록은 유지하고 기존 로그인 세션을 종료합니다.')
  with st.form('recover_admin'):
   recovery_email=st.text_input('관리자 아이디',key='recover_email');recovery_key=st.text_input('초기 설정 키',type='password',key='recover_key');recovery_pw=st.text_input('새 비밀번호 (8자 이상)',type='password',key='recover_password');recovery_confirm=st.text_input('새 비밀번호 확인',type='password',key='recover_confirm');recover_submit=st.form_submit_button('새 비밀번호로 저장')
  if recover_submit:
   if recovery_pw!=recovery_confirm:st.error('새 비밀번호와 확인 칸이 일치하지 않습니다.')
   else:
    try:
     store.recover_admin(recovery_email,recovery_pw,recovery_key,str(setting('LIFE_SETUP_KEY')));st.session_state.clear();st.session_state['notice']='비밀번호를 다시 설정했습니다. 새 비밀번호로 로그인해주세요.';st.rerun()
    except ValueError as e:st.error(str(e))
    except Exception as exc:
     print('LIFE_WORK_RECOVERY_FAILURE',type(exc).__name__,getattr(exc,'sqlstate',None),flush=True)
     st.error('비밀번호를 저장하지 못했습니다. 잠시 후 다시 시도해주세요.')
 st.caption('로그인 유지를 선택하면 같은 브라우저에서 다시 열어도 유지됩니다. 공용 PC에서는 선택하지 마세요.')
 st.stop()
u=state['user'];is_admin=u['role']=='admin';names={x['id']:x['name'] for x in state['users']};cfg=state['settings']
def site_label(site):
 duplicate=sum(s['name']==site['name'] for s in state['sites'])>1
 return site['name']+(' · '+site['id'][:8] if duplicate else '')
with st.sidebar:
 st.subheader(cfg['company']);st.write(u['name']+' · '+('관리자' if is_admin else '직원'))
 page=st.radio('메뉴',['출퇴근','출퇴근 기록']+(['직원 관리','근무지 관리','출퇴근 설정','수정 이력'] if is_admin else [])+['내 계정'])
 if st.button('로그아웃'):
  store.logout(token);st.session_state.clear();storage_command('clear');st.rerun()
 st.caption('한국 시간 · 서버 저장')
if page=='출퇴근':
 mine=[r for r in state['records'] if r['user_id']==u['id']];opened=next((r for r in mine if not r['ended']),None)
 a,b=st.columns(2);a.metric('내 상태','근무 중' if opened else '근무 시작 전');b.metric('현재 근무 중',str(sum(1 for r in state['records'] if not r['ended']))+'명' if is_admin else ('출근 '+show_time(opened['started']) if opened else '—'))
 st.subheader('퇴근하기' if opened else '출근하기');st.write(datetime.now(SEOUL).strftime('%Y년 %m월 %d일 %H:%M'))
 today=datetime.now(SEOUL).date().isoformat()
 sites=[s for s in state['sites'] if s['active'] and (not s.get('from') or s['from']<=today) and (not s.get('to') or today<=s['to'])]
 if not cfg['enabled']:st.info('관리자가 근무지와 위치정보 안내·GPS 기준을 먼저 설정해주세요.')
 if not sites:st.info('오늘 사용할 수 있는 근무지가 없습니다. 관리자에게 근무지 사용 여부와 시작·종료일을 확인해주세요.');st.stop()
 previous_external=opened['data'].get('in',{}).get('external') if opened else None
 mode=st.radio('근무 방식',['사무실·등록 근무지','외근'],index=1 if previous_external else 0,horizontal=True)
 site=st.selectbox('소속 근무지' if mode=='외근' else '오늘의 근무지',sites,format_func=site_label)
 external=None
 if mode=='외근':
  st.info('외근은 사무실 반경 300m 밖에서도 기록할 수 있습니다. 출퇴근 시점의 현재 위치를 확인합니다.')
  place=st.text_input('외근 장소',value=previous_external['place'] if previous_external else '',placeholder='예: 행사장 이름 또는 방문 업체',max_chars=200)
  purpose=st.text_input('외근 업무 내용',value=previous_external['purpose'] if previous_external else '',placeholder='예: 행사 운영, 거래처 방문',max_chars=1000)
  if not place.strip() or not purpose.strip():st.caption('외근 장소와 업무 내용을 입력하면 출퇴근 버튼이 나타납니다.');st.stop()
  external={'place':place.strip(),'purpose':purpose.strip()}
 with st.expander('위치정보 수집 안내',expanded=True):st.write(cfg['privacy'] or '관리자 안내 미등록');st.caption('출퇴근 시점에만 위도·경도·오차와 시각을 저장합니다. 상시 추적하지 않습니다.')
 if external:st.caption('외근 위치정보 안내: 사무실 반경 제한 없이 현재 위치·외근 장소·업무 내용을 서버에 저장하고 관리자에게 표시합니다. 상시 추적하지 않습니다.')
 scope,consent=store.consent_status(token,site['id'],external)
 if consent:st.caption('이 근무지의 위치정보 수집에 동의한 상태입니다. 같은 근무지에서는 다시 동의하지 않아도 됩니다.')
 else:
  st.info('처음 이용하거나 근무지·위치정보 안내가 변경되면 동의가 필요합니다.')
  if st.button('위치정보 수집에 동의하고 계속하기'):do(lambda:store.accept_consent(token,site['id'],scope,external),'이 근무지에 대한 동의를 저장했습니다.')
 kind='out' if opened else 'in';context=(site['id'],kind,consent,scope,external['purpose'] if external else '')
 if st.session_state.get('punch_context')!=context:st.session_state['punch_context']=context;st.session_state['punch_nonce']=secrets.token_urlsafe(24)
 nonce=st.session_state.setdefault('punch_nonce',secrets.token_urlsafe(24))
 gps=bridge
 value=gps(nonce=nonce,kind=kind,label='퇴근하기' if opened else '출근하기',enabled=bool(consent and cfg['enabled']),key='gps_'+nonce,default=None)
 if value and value.get('nonce')==nonce and value.get('kind')==kind and value.get('attempt') and value.get('attempt')!=st.session_state.get('handled_attempt'):
  st.session_state['handled_attempt']=value['attempt']
  if value.get('error'):st.error(value['error'])
  else:
   try:
    store.punch(token,site['id'],kind,value,consent,nonce,external);st.session_state.pop('punch_nonce',None);st.session_state['notice']='퇴근을 기록했습니다.' if opened else '출근을 기록했습니다.';st.rerun()
   except ValueError as e:st.error(str(e))
   except Exception:st.error('기록하지 못했습니다. 새로고침 후 현재 상태를 확인해주세요.')
 st.caption('PC와 휴대폰 모두 위치 접근을 허용해주세요. PC는 위치 오차가 커 인증에 실패할 수 있습니다.')
 with st.expander('휴대폰 홈 화면에 추가하기'):
  st.write('아이폰: Safari에서 이 사이트를 열고 공유 → 홈 화면에 추가를 선택하세요.')
  st.write('안드로이드: Chrome에서 이 사이트를 열고 메뉴(⋮) → 홈 화면에 추가를 선택하세요.')
  st.caption('홈 화면 아이콘으로 바로 접속할 수 있습니다. 인터넷 연결이 필요합니다. 개인 휴대폰에서는 로그인 유지를 체크하세요.')
 if is_admin:
  st.subheader('팀 최근 기록');st.dataframe([{'직원':names.get(r['user_id'],'직원'),'근무지':r['data']['siteName'],'출근':show_time(r['started']),'퇴근':show_time(r['ended'])} for r in state['records'][:20]],hide_index=True,use_container_width=True)
elif page=='출퇴근 기록':
 month=st.date_input('조회 월',value=datetime.now(SEOUL).date()).strftime('%Y-%m');rows=[r for r in state['records'] if datetime.fromisoformat(r['started']).astimezone(SEOUL).strftime('%Y-%m')==month]
 st.dataframe([{'직원':names.get(r['user_id'],'직원'),'출근 장소':r['data']['siteName'],'퇴근 장소':r['data'].get('outSite','—'),'외근 업무':r['data'].get('in',{}).get('external',{}).get('purpose','') if r['data'].get('in',{}).get('external') else '', '출근':show_time(r['started']),'퇴근':show_time(r['ended']),'수정 여부':'수정' if r['data'].get('corrected') else '원본'} for r in rows],hide_index=True,use_container_width=True)
 if is_admin and rows:
  with st.expander('외근 위치와 업무 확인'):
   for r in rows:
    for label,point in [('출근',r['data'].get('in',{})),('퇴근',r['data'].get('out',{}))]:
     ext=point.get('external')
     if ext:
      st.write(names.get(r['user_id'],'직원')+' · '+label+' · '+ext['place']+' · '+ext['purpose'])
      st.caption('위도 '+str(point['lat'])+' / 경도 '+str(point['lng'])+' / 오차 '+str(point['accuracy'])+'m')
 if is_admin:
  if st.button('엑셀 파일 준비'):
   try:st.session_state['excel']=(month,workbook(store.export(token,month)))
   except Exception:st.error('내보내기에 실패했습니다.')
  if st.session_state.get('excel',('',))[0]==month:st.download_button('엑셀 다운로드',st.session_state['excel'][1],file_name='life-work-'+month+'.xlsx',mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
  if rows:
   with st.expander('기록 수정'):
    selected=st.selectbox('수정할 기록',rows,format_func=lambda r:names.get(r['user_id'],'직원')+' · '+show_time(r['started']))
    with st.form('correct'):
     started=st.text_input('출근 (한국 시간: YYYY-MM-DD HH:MM)',value=show_time(selected['started']));ended=st.text_input('퇴근 (비우면 근무 중)',value=show_time(selected['ended']) if selected['ended'] else '');reason=st.text_input('수정 사유');submit=st.form_submit_button('수정 저장')
    if submit:
     def save():
      s=datetime.strptime(started,'%Y-%m-%d %H:%M').replace(tzinfo=SEOUL).isoformat();e=datetime.strptime(ended,'%Y-%m-%d %H:%M').replace(tzinfo=SEOUL).isoformat() if ended.strip() else None;store.correct(token,selected['id'],s,e,reason)
     do(save,'수정 이력을 저장했습니다.')
 st.caption('최근 2,000건 표시. 관리자 엑셀은 해당 월 전체 기록을 조회합니다.')
elif page=='직원 관리':
 st.dataframe([{k:x[k] for k in ('name','email','role','active')} for x in state['users']],hide_index=True,use_container_width=True)
 with st.form('new_user'):
  st.subheader('직원 계정 등록');name=st.text_input('이름');email=st.text_input('아이디');pw=st.text_input('초기 비밀번호 (8자 이상)',type='password');role=st.selectbox('권한',['employee','admin'],format_func=lambda r:'직원' if r=='employee' else '관리자');submit=st.form_submit_button('계정 만들기')
 if submit:do(lambda:store.add_user(token,name,email,pw,role),'직원을 등록했습니다.')
 others=[x for x in state['users'] if x['id']!=u['id']]
 if others:
  member=st.selectbox('계정 상태 변경',others,format_func=lambda x:x['name']+' · '+x['email']);active=st.checkbox('사용 허용',value=bool(member['active']),key='active_'+member['id'])
  if st.button('계정 상태 저장'):do(lambda:store.active(token,member['id'],active))
elif page=='근무지 관리':
 choices=[{'id':'','name':'새 근무지'}]+state['sites'];selected=st.selectbox('근무지',choices,format_func=site_label)
 with st.form('site_'+selected['id']):
  name=st.text_input('사무실 또는 행사장 이름',value=selected['name'] if selected['id'] else '');a,b=st.columns(2);lat=a.number_input('위도',min_value=-90.0,max_value=90.0,value=selected.get('lat'),format='%.7f');lng=b.number_input('경도',min_value=-180.0,max_value=180.0,value=selected.get('lng'),format='%.7f');radius=st.number_input('허용 반경 (m)',min_value=1,max_value=10000,value=int(selected['radius']) if selected.get('radius') else None);start=st.date_input('사용 시작일 (선택)',value=date.fromisoformat(selected['from']) if selected.get('from') else None);end=st.date_input('사용 종료일 (선택)',value=date.fromisoformat(selected['to']) if selected.get('to') else None);active=st.checkbox('근무지 사용',value=selected.get('active',True));submit=st.form_submit_button('근무지 저장')
 if submit:do(lambda:store.save_site(token,{'id':selected['id'],'name':name,'lat':lat,'lng':lng,'radius':radius,'from':start.isoformat() if start else None,'to':end.isoformat() if end else None,'active':active}))
 st.caption('지도에서 확인한 좌표를 입력하세요. GPS 반경은 회사가 결정하며 기본값을 임의 지정하지 않습니다.')
elif page=='출퇴근 설정':
 with st.form('settings'):
  company=st.text_input('회사명',cfg['company']);accuracy=st.number_input('허용 GPS 오차 (m)',min_value=1,max_value=1000,value=int(cfg['gps_accuracy']) if cfg['gps_accuracy'] else None);privacy=st.text_area('직원에게 표시할 위치정보 수집 안내',value=cfg['privacy'],height=180,placeholder='수집 목적, 항목, 보유 기간, 문의처, 동의 거부 시 대안을 검토해 입력하세요.');enabled=st.checkbox('위 안내와 GPS 기준을 확인하고 출퇴근을 활성화합니다.',value=cfg['enabled']);submit=st.form_submit_button('설정 저장')
 if submit:do(lambda:store.save_settings(token,{'company':company,'gps_accuracy':accuracy,'privacy':privacy,'enabled':enabled}))
 st.caption('자동 파기는 미구현입니다. 보유 기간과 삭제·백업 절차는 회사에서 확정해 운영해야 합니다.')
elif page=='수정 이력':
 st.caption('최근 200건. 서버 운영자의 직접 DB 변경까지 막는 불변 원장은 아닙니다.')
 for a in state['audit']:
  with st.expander(show_time(a['created'])+' · '+names.get(a['actor'],'관리자')+' · '+a['action']):
   st.write('대상: '+a['entity']);st.write('변경 전');st.json(json_value:=__import__('json').loads(a['before_data']) if a['before_data'] else {});st.write('변경 후');st.json(__import__('json').loads(a['after_data']) if a['after_data'] else {})
else:
 st.subheader(u['name']);st.write(u['email']);st.caption('홈 화면 바로가기로 접속할 수 있습니다. Streamlit 버전은 독립 PWA 설치·오프라인 근무를 제공하지 않습니다.')
 with st.form('password'):
  current=st.text_input('현재 비밀번호',type='password');new=st.text_input('새 비밀번호 (8자 이상)',type='password');submit=st.form_submit_button('비밀번호 변경 후 로그아웃')
 if submit:do(lambda:store.change_password(token,current,new),'비밀번호가 변경되었습니다. 다시 로그인해주세요.')
st.divider();st.caption('출퇴근 확인용 MVP · 자동 급여/수당/휴가 계산 없음 · GPS 위변조를 완전히 방지하지 못합니다.')

