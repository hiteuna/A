import tempfile,unittest,time,os
from lw_store import Store,password_hash

class AttendanceTests(unittest.TestCase):
 def setUp(self):
  self.folder=tempfile.TemporaryDirectory();self.path=os.path.join(self.folder.name,'test.sqlite');self.s=Store(local=self.path);self.s.initialize();self.s.setup('관리자','admin','test1234','setup','setup');self.admin=self.s.login('admin','test1234');self.s.add_user(self.admin,'직원','staff','staff123','employee');self.staff=self.s.login('staff','staff123');self.s.save_settings(self.admin,{'company':'라이프기획사','gps_accuracy':50,'privacy':'테스트 수집 안내','enabled':True});self.s.save_site(self.admin,{'name':'사무실','lat':37.5,'lng':127.0,'radius':200,'active':True});self.site=self.s.state(self.admin)['sites'][0]['id'];self.s.accept_consent(self.staff,self.site,self.s.consent_status(self.staff,self.site)[0])
 def tearDown(self):self.folder.cleanup()
 def loc(self):return {'lat':37.5,'lng':127.0,'accuracy':5,'capturedAt':time.time()*1000}
 def test_password_boundary_and_permissions(self):
  with self.assertRaises(ValueError):password_hash('1234567')
  self.assertTrue(password_hash('12345678'))
  with self.assertRaises(ValueError):self.s.save_settings(self.staff,{'company':'x','gps_accuracy':20,'privacy':'x','enabled':True})
  state=self.s.state(self.staff);self.assertEqual(len(state['users']),1);self.assertEqual(state['audit'],[])
 def test_gps_duplicate_punch_and_restart(self):
  with self.assertRaises(ValueError):self.s.punch(self.staff,self.site,'in',{**self.loc(),'lat':38},True,'bad')
  with self.assertRaises(ValueError):self.s.punch(self.staff,self.site,'in',self.loc(),False,'no-consent')
  with self.assertRaises(ValueError):self.s.punch(self.staff,self.site,'in',{**self.loc(),'capturedAt':0},True,'stale')
  self.s.punch(self.staff,self.site,'in',self.loc(),True,'start')
  with self.assertRaises(ValueError):self.s.punch(self.staff,self.site,'in',self.loc(),True,'duplicate')
  self.s.punch(self.staff,self.site,'out',self.loc(),True,'end')
  records=Store(local=self.path).state(self.admin)['records'];self.assertEqual(len(records),1);self.assertTrue(records[0]['ended'])
  self.s.correct(self.admin,records[0]['id'],'2026-12-08T09:00:00+09:00','2026-12-08T18:00:00+09:00','관리자 확인')
  state=self.s.state(self.admin);self.assertTrue(any(x['action']=='근태 수정' and x['before_data'] for x in state['audit']));self.assertEqual(self.s.export(self.admin,'2026-12')[0]['총 분'],540)
  with self.assertRaises(ValueError):self.s.export(self.staff,'2026-12')
 def test_revocation_and_password(self):
  self.s.change_password(self.staff,'staff123','changed8')
  with self.assertRaises(ValueError):self.s.state(self.staff)
  token=self.s.login('staff','changed8');member=self.s.state(token)['user'];self.s.active(self.admin,member['id'],False)
  with self.assertRaises(ValueError):self.s.state(token)
 def test_missing_database_fails_closed(self):
  with self.assertRaises(ValueError):Store()
 def test_remember_session_expiry_and_logout(self):
  remembered=self.s.login('staff','staff123',remember=True)
  with self.s.db() as c:
   import hashlib
   expiry=c.execute('SELECT expires FROM lw_sessions WHERE token=?',(hashlib.sha256(remembered.encode()).hexdigest(),)).fetchone()['expires']
  self.assertAlmostEqual(expiry-time.time(),30*86400,delta=5)
  self.assertTrue(Store(local=self.path).state(remembered))
  self.s.logout(remembered)
  with self.assertRaises(ValueError):self.s.state(remembered)
 def test_site_period_diagnostics(self):
  data={'id':self.site,'name':'사무실','lat':37.5,'lng':127.0,'radius':300,'active':True,'to':'2000-01-01'}
  self.s.save_site(self.admin,data);self.s.accept_consent(self.staff,self.site,self.s.consent_status(self.staff,self.site)[0])
  with self.assertRaisesRegex(ValueError,'종료일'):self.s.punch(self.staff,self.site,'in',self.loc(),True,'expired')
  data['to']=None;self.s.save_site(self.admin,data)
  self.s.punch(self.staff,self.site,'in',self.loc(),True,'permanent')
 def test_admin_recovery_checks_key_and_preserves_records(self):
  self.s.punch(self.staff,self.site,'in',self.loc(),True,'recovery-record')
  with self.assertRaises(ValueError):self.s.recover_admin('admin','newpass8','wrong','setup')
  self.assertTrue(self.s.state(self.admin))
  with self.assertRaises(ValueError):self.s.recover_admin('staff','newpass8','setup','setup')
  self.s.recover_admin('admin','newpass8','setup','setup')
  with self.assertRaises(ValueError):self.s.state(self.admin)
  with self.assertRaises(ValueError):self.s.login('admin','test1234')
  fresh=self.s.login('admin','newpass8');state=self.s.state(fresh);self.assertEqual(len(state['records']),1);self.assertTrue(any(a['action']=='관리자 비밀번호 복구' for a in state['audit']))
 def test_consent_persists_and_changes_with_location_or_notice(self):
  self.assertTrue(Store(local=self.path).consent_status(self.staff,self.site)[1])
  self.s.save_site(self.admin,{'name':'행사장','lat':37.5,'lng':127.0,'radius':200,'active':True})
  other=next(s['id'] for s in self.s.state(self.admin)['sites'] if s['id']!=self.site)
  scope,accepted=self.s.consent_status(self.staff,other);self.assertFalse(accepted)
  with self.assertRaisesRegex(ValueError,'동의'):self.s.punch(self.staff,other,'in',self.loc(),True,'no-saved-consent')
  self.s.accept_consent(self.staff,other,scope)
  self.assertFalse(self.s.consent_status(self.staff,self.site)[1])
  self.s.save_settings(self.admin,{'company':'라이프기획사','gps_accuracy':50,'privacy':'변경된 안내','enabled':True})
  self.assertFalse(self.s.consent_status(self.staff,other)[1])
  with self.assertRaisesRegex(ValueError,'변경'):self.s.accept_consent(self.staff,other,scope)
 def test_external_work_requires_details_consent_and_fresh_gps(self):
  external={'place':'행사장','purpose':'행사 운영'};far={**self.loc(),'lat':35.1,'lng':129.0}
  with self.assertRaises(ValueError):self.s.consent_status(self.staff,self.site,{'place':'','purpose':'업무'})
  with self.assertRaises(ValueError):self.s.punch(self.staff,self.site,'in',far,True,'external-no-consent',external)
  scope,_=self.s.consent_status(self.staff,self.site,external);self.s.accept_consent(self.staff,self.site,scope,external)
  with self.assertRaises(ValueError):self.s.punch(self.staff,self.site,'in',{**far,'capturedAt':0},True,'external-stale',external)
  self.s.punch(self.staff,self.site,'in',far,True,'external-in',external)
  self.s.punch(self.staff,self.site,'out',far,True,'external-out',external)
  record=self.s.state(self.admin)['records'][0];self.assertEqual(record['data']['in']['external'],external);self.assertTrue(record['ended']);self.assertEqual(record['data']['outSite'],'외근 · 행사장')
  self.assertFalse(self.s.consent_status(self.staff,self.site)[1])

if __name__=='__main__':unittest.main()

