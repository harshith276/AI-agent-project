"""End-to-end API test with a disposable database and synthetic users."""
import os
import tempfile
import unittest
import sqlite3
from unittest.mock import patch
from contextlib import closing
import httpx
from pathlib import Path

# Run in separate process from planner tests (see README).
_tmp = tempfile.TemporaryDirectory()
os.environ['DATABASE_URL'] = 'sqlite:///' + str(Path(_tmp.name) / 'test.db')
from fastapi.testclient import TestClient
from app.main import app
from app.database import engine

class APIIntegrationTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        engine.dispose()
        _tmp.cleanup()

    def configure(self, client, headers, reset=False):
        if not reset:
            for name, watts in [('Water Heater',1500),('Washing Machine',700)]:
                a=client.post('/api/appliances/',headers=headers,json={'name':name,'watts':watts,'is_active':True}).json()
                self.assertEqual(client.put(f'/api/agent/permissions/{a["id"]}',headers=headers,json={'allowed':True,'priority':'low'}).status_code,200)
        else:
            for a in client.get('/api/appliances/',headers=headers).json():
                if not a['is_active']:
                    client.put(f'/api/appliances/{a["id"]}/toggle',headers=headers)
        self.assertEqual(client.put('/api/agent/settings',headers=headers,json={'enabled':True,'target_watts':2000,'mode':'manual','manual_watts':500}).status_code,200)
        return client.post('/api/agent/optimize',headers=headers)

    def test_complete_agent_flow(self):
        with TestClient(app) as client:
            self.assertEqual(client.get('/').status_code, 200)
            self.assertEqual(client.get('/api/agent/state').status_code, 401)
            def register(email):
                payload = {'email': email, 'password': 'Synthetic-test-123'}
                self.assertEqual(client.post('/api/auth/signup', json={**payload, 'confirm_password': payload['password']}).status_code, 200)
                r = client.post('/api/auth/login', json=payload)
                self.assertEqual(r.status_code, 200, r.text)
                return r.json()
            a = register('student@example.com'); b = register('other@example.com')
            ha = {'Authorization': 'Bearer ' + a['access_token']}; hb = {'Authorization': 'Bearer ' + b['access_token']}
            self.assertEqual(client.get('/api/agent/state', headers={'Authorization':'Bearer '+a['refresh_token']}).status_code, 401)
            self.assertEqual(client.post('/api/auth/refresh',json={'refresh_token':a['refresh_token']}).status_code,200)
            self.assertEqual(client.put('/api/user/profile', headers=ha, json={'is_onboarded':True}).status_code,200)
            other = client.post('/api/appliances/', headers=hb, json={'name':'Other device','watts':100,'is_active':True}).json()
            self.assertEqual(client.post('/api/automations/', headers=ha, json={'name':'foreign','threshold_watts':100,'target_appliance_id':other['id']}).status_code,404)
            self.assertEqual(client.post('/api/appliances/', headers=ha,json={'name':'Bad','watts':-1}).status_code,422)
            demo = self.configure(client, ha)
            self.assertEqual(demo.status_code, 200, demo.text)
            self.assertEqual(demo.json()['after_watts'],2000)
            history = client.get('/api/agent/decisions',headers=ha).json()
            self.assertEqual(history[0]['details']['plan']['alternatives'],4)
            self.assertTrue(history[0]['details']['verified'])
            self.assertEqual(history[0]['status'],'target_met')
            devices=client.get('/api/agent/state',headers=ha).json()['devices']
            self.assertFalse(next(d for d in devices if d['name']=='Washing Machine')['active'])
            self.assertEqual(client.get('/api/agent/decisions',headers=hb).json(),[])
            self.assertTrue(client.get('/api/appliances/',headers=hb).json()[0]['is_active'])
            self.assertEqual(client.post('/api/agent/run',headers=ha,json={'watts':900}).json()['after_watts'],900)
            self.assertEqual(client.post('/api/agent/run',headers=ha,json={'watts':2500}).json()['after_watts'],2500)
            self.assertEqual(client.get('/api/agent/decisions',headers=ha).json()[0]['status'],'target_unreachable')
            self.assertEqual(client.post('/api/agent/resume',headers=ha).status_code,200)
            self.assertFalse(client.get('/api/agent/state',headers=ha).json()['fixed_load'])
            for endpoint in ['/api/usage/daily','/api/usage/weekly','/api/usage/analytics','/api/user/profile','/api/automations/']:
                self.assertEqual(client.get(endpoint,headers=ha).status_code,200,endpoint)
            # Reapply fixed load so telemetry proves the correct account receives its own reading.
            self.configure(client, ha, reset=True)
            with client.websocket_connect('/ws/live-status') as ws:
                ws.send_json({'token':a['access_token']})
                self.assertEqual(ws.receive_json()['current_watts'],2000)
            with client.websocket_connect('/ws/live-status') as ws:
                ws.send_json({'token':'invalid'})
                self.assertEqual(ws.receive()['code'],1008)
        engine.dispose()

    def test_onboarding_settings_and_crud(self):
        with TestClient(app) as c:
            email='onboarding@example.com'; password='Synthetic-test-123'
            self.assertEqual(c.post('/api/auth/signup',json={'email':email,'password':password,'confirm_password':password}).status_code,200)
            self.assertEqual(c.post('/api/auth/signup',json={'email':email,'password':password,'confirm_password':password}).status_code,409)
            self.assertEqual(c.post('/api/auth/login',json={'email':email,'password':'wrong'}).status_code,401)
            login=c.post('/api/auth/login',json={'email':email,'password':password}).json(); h={'Authorization':'Bearer '+login['access_token']}
            self.assertFalse(c.get('/api/user/profile',headers=h).json()['is_onboarded'])
            payload={'house_size':'2BHK','people_count':'3','location':'Demo City','budget':2500,'appliances':[{'name':'Lamp','watts':60},{'name':'Fan','watts':75}]}
            self.assertEqual(c.post('/api/user/onboarding',headers=h,json={**payload,'budget':-1}).status_code,422)
            self.assertFalse(c.get('/api/user/profile',headers=h).json()['is_onboarded'])
            self.assertEqual(c.post('/api/user/onboarding',headers=h,json=payload).status_code,200)
            self.assertEqual(c.post('/api/user/onboarding',headers=h,json=payload).status_code,200)
            devices=c.get('/api/appliances/',headers=h).json(); self.assertEqual(len(devices),2);self.assertTrue(all(not d['is_active'] for d in devices))
            lamp=devices[0]['id']; self.assertTrue(c.put(f'/api/appliances/{lamp}/toggle',headers=h).json()['is_active'])
            rule=c.post('/api/automations/',headers=h,json={'name':'Lamp permission','threshold_watts':100000,'target_appliance_id':lamp}).json()
            self.assertFalse(c.put(f'/api/automations/{rule["id"]}/toggle',headers=h).json()['is_active'])
            self.assertTrue(c.put(f'/api/automations/{rule["id"]}/toggle',headers=h).json()['is_active'])
            self.assertEqual(c.delete(f'/api/automations/{rule["id"]}',headers=h).status_code,204)
            rule=c.post('/api/automations/',headers=h,json={'name':'New permission','threshold_watts':100000,'target_appliance_id':lamp}).json()
            self.assertEqual(c.delete(f'/api/appliances/{lamp}',headers=h).status_code,204)
            self.assertEqual(c.get('/api/automations/',headers=h).json(),[])
            self.assertEqual(c.put('/api/user/settings',headers=h,json={'budget':-1}).status_code,422)
            self.assertEqual(c.put('/api/user/settings',headers=h,json={'budget':3500,'monthly_unit_limit':250,'state':'Karnataka'}).json()['budget'],3500)
            self.assertEqual(c.put('/api/user/profile',headers=h,json={'email':'renamed@example.com','display_name':'Demo'}).status_code,200)
            self.assertEqual(c.get('/api/user/profile',headers=h).json()['email'],'renamed@example.com')
            self.assertEqual(c.post('/api/auth/refresh',json={'refresh_token':login['refresh_token']}).status_code,200)
            self.assertEqual(c.get('/api/ai/budget-warning',headers=h).status_code,200)
            with patch('app.api.ai.httpx.AsyncClient.post',side_effect=httpx.ConnectError('offline')):
                response=c.post('/api/ai/chat',headers=h,json={'message':'Help me save energy'})
                self.assertEqual(response.status_code,200);self.assertIn('unavailable',response.json()['response'])
            self.assertEqual(c.post('/api/ai/chat',headers=h,json={'message':''}).status_code,422)
            self.assertEqual(c.post('/api/simulator/set-load',headers=h,json={'watts':800}).json()['watts'],800)
            self.assertEqual(c.post('/api/agent/run',headers=h,json={'watts':-1}).status_code,422)
            self.assertEqual(c.post('/api/agent/run',headers=h,json={'watts':900}).json()['has_permissions'],False)
            self.assertEqual(c.get('/api/agent/decisions',headers=h).json(),[])
        with TestClient(app) as c:
            self.assertEqual(c.get('/api/user/profile',headers=h).json()['budget'],3500)
            self.assertEqual(len(c.get('/api/appliances/',headers=h).json()),1)
        with closing(sqlite3.connect(Path(_tmp.name)/'test.db')) as conn:
            self.assertEqual(conn.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(),[])

    def test_autonomous_cycle_and_decision_persistence(self):
        with TestClient(app) as c:
            payload={'email':'auto@example.com','password':'Synthetic-test-123'}
            c.post('/api/auth/signup',json={**payload,'confirm_password':payload['password']})
            h={'Authorization':'Bearer '+c.post('/api/auth/login',json=payload).json()['access_token']}
            self.assertEqual(self.configure(c,h).json()['after_watts'],2000)
            # Toggle washer back on without calling the manual agent endpoint.
            washer=next(d for d in c.get('/api/appliances/',headers=h).json() if d['name']=='Washing Machine')
            c.put(f'/api/appliances/{washer["id"]}/toggle',headers=h)
            with c.websocket_connect('/ws/live-status') as ws:
                ws.send_json({'token':h['Authorization'].split()[1]}); frame=ws.receive_json()
                self.assertEqual(frame['current_watts'],2000);self.assertGreater(frame['total_kwh'],0)
            self.assertFalse(next(d for d in c.get('/api/appliances/',headers=h).json() if d['id']==washer['id'])['is_active'])
            hist=c.get('/api/agent/decisions',headers=h).json();self.assertGreaterEqual(len(hist),2)
            self.assertEqual(c.post('/api/agent/run',headers=h,json={'watts':900}).json()['after_watts'],900)
            self.assertEqual(c.post('/api/agent/run',headers=h,json={'watts':400}).json()['after_watts'],400)
            self.assertEqual(c.get('/api/agent/decisions',headers=h).json()[0]['status'],'within_limit')
        with TestClient(app) as c:
            self.assertEqual(c.get('/api/agent/decisions',headers=h).json()[0]['status'],'within_limit')

    def test_explicit_permissions_and_settings(self):
        with TestClient(app) as c:
            def account(email):
                p={'email':email,'password':'Synthetic-test-123'}
                c.post('/api/auth/signup',json={**p,'confirm_password':p['password']})
                return {'Authorization':'Bearer '+c.post('/api/auth/login',json=p).json()['access_token']}
            h=account('settings@example.com'); other=account('foreign@example.com')
            self.assertEqual(c.get('/api/appliances/',headers=h).json(),[])
            self.assertEqual(c.get('/api/automations/',headers=h).json(),[])
            self.assertEqual(c.post('/api/agent/demo',headers=h).status_code,404)
            self.assertEqual(c.post('/api/agent/optimize',headers=h).status_code,409)
            def device(name, watts, headers=h):
                return c.post('/api/appliances/',headers=headers,json={'name':name,'watts':watts,'is_active':True}).json()['id']
            high=device('High',1000); low=device('Low',700); essential=device('Essential',300); foreign=device('Foreign',100,other)
            self.assertEqual(c.put(f'/api/agent/permissions/{foreign}',headers=h,json={'allowed':True,'priority':'low'}).status_code,404)
            for i,p in [(high,'high'),(low,'low'),(essential,'essential')]:
                self.assertEqual(c.put(f'/api/agent/permissions/{i}',headers=h,json={'allowed':True,'priority':p}).status_code,200)
            cfg={'enabled':False,'target_watts':2000,'mode':'manual','manual_watts':500}
            self.assertEqual(c.put('/api/agent/settings',headers=h,json=cfg).status_code,200)
            self.assertEqual(c.post('/api/agent/optimize',headers=h).status_code,409)
            self.assertEqual(c.post('/api/agent/run',headers=h,json={'watts':500}).json()['after_watts'],2500)
            self.assertEqual(c.put('/api/agent/settings',headers=h,json={**cfg,'target_watts':0}).status_code,422)
            self.assertEqual(c.put('/api/agent/settings',headers=h,json={**cfg,'enabled':True}).status_code,200)
            self.assertEqual(c.post('/api/agent/optimize',headers=h).json()['after_watts'],1800)
            st=c.get('/api/agent/state',headers=h).json()
            self.assertFalse(st['legacy_mode']); self.assertFalse(next(a for a in st['devices'] if a['id']==essential)['allowed'])
            self.assertTrue(next(a for a in st['devices'] if a['id']==high)['active'])
            self.assertEqual(c.get('/api/automations/',headers=h).json(),[])
            d=c.get('/api/agent/decisions',headers=h).json()[0]
            self.assertTrue(d['created_at'].endswith('+00:00'))
            self.assertEqual(d['details']['plan']['off_ids'],[low])
            self.assertEqual(c.delete(f'/api/appliances/{low}',headers=h).status_code,204)
            self.assertEqual(c.get('/api/agent/state',headers=other).json()['settings']['enabled'],False)
        with TestClient(app) as c:
            st=c.get('/api/agent/state',headers=h).json()
            self.assertEqual(st['settings']['manual_watts'],500)
            self.assertEqual(st['settings']['mode'],'manual')
            self.assertTrue(st['settings']['enabled'])
            self.assertEqual(len(st['devices']),2)
        with closing(sqlite3.connect(Path(_tmp.name)/'test.db')) as conn:
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(),[])

if __name__ == '__main__': unittest.main(verbosity=2)
