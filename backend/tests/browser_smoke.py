import os,tempfile,sys,json,sqlite3
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright, expect
with tempfile.TemporaryDirectory() as tmp:
    os.environ['DATABASE_URL']='sqlite:///'+str(Path(tmp)/'browser.db')
    from app.main import app
    with TestClient(app) as client, sync_playwright() as p:
        b=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or None,headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
        page=b.new_page(viewport={'width':1440,'height':1150})
        errors=[]; page.on('pageerror',lambda err:errors.append(str(err)))
        def transport(path,opts):
            # Test-only in-process transport, no browser network or mock backend.
            assert path.startswith('/api/'),path
            r=client.request(opts.get('method','GET'),path,headers=opts.get('headers',{}),content=opts.get('body'))
            return {'status':r.status_code,'body':r.text}
        page.expose_function('testTransport',transport)
        html=client.get('/demo').text
        # Load real HTML unchanged except for a test transport shim before its script.
        shim='''<script>window.fetch=async (path,options={})=>{const r=await window.testTransport(path,options);return new Response(r.body,{status:r.status,headers:{'Content-Type':'application/json'}})};</script>'''
        page.set_content(html.replace('<script>',shim+'<script>',1))
        page.locator('#email').fill('qa-ui@example.com'); page.locator('#password').fill('Synthetic-test-123'); page.locator('#register').click()
        expect(page.locator('#app')).to_be_visible(timeout=10000); print('PASS browser DOM: signup and sign-in, initial state')
        for name,watts in [('Water Heater','1500'),('Washing Machine','700')]:
            page.locator('#deviceName').fill(name); page.locator('#deviceWatts').fill(watts)
            page.locator('#addDevice button').click()
            expect(page.get_by_role('checkbox',name='Allow shutdown of '+name)).to_be_visible()
            page.get_by_role('checkbox',name='Allow shutdown of '+name).check()
            expect(page.locator('#message')).to_have_text('Permission saved.')
        page.locator('#mode').select_option('manual')
        page.locator('#load').fill('500'); page.locator('#target').fill('2000')
        page.locator('#enabled').check(); page.locator('#save').click()
        expect(page.locator('#message')).to_have_text('Settings saved.')
        page.locator('#run').click()
        expect(page.locator('#decision')).to_contain_text('Switch off Washing Machine',timeout=10000)
        expect(page.locator('#decision')).to_contain_text('Goal achieved: Yes')
        expect(page.locator('#decision')).to_contain_text('2,700 W'); expect(page.locator('#decision')).to_contain_text('2,000 W')
        print('PASS browser DOM: configured user devices, correct action and verification')
        page.screenshot(path=str(Path(__file__).resolve().parents[2]/'screenshots'/'agent-lab-tested.png'),full_page=True)
        def load(watts):
            page.locator('#load').fill(watts); page.locator('#save').click()
            expect(page.locator('#message')).to_have_text('Settings saved.')
            page.locator('#run').click()
        load('900'); expect(page.locator('#decision')).to_contain_text('Switch off Water Heater'); print('PASS browser DOM: adaptive load, heater off')
        load('2500'); expect(page.locator('#decision')).to_contain_text('target unreachable'); expect(page.locator('#decision')).to_contain_text('Goal achieved: No')
        print('PASS browser DOM: unreachable goal reported'); page.screenshot(path=str(Path(__file__).resolve().parents[2]/'screenshots'/'agent-lab-unreachable.png'),full_page=True)
        load('400'); expect(page.locator('#decision')).to_contain_text('within limit'); expect(page.locator('#decision')).to_contain_text('No shutdown'); print('PASS browser DOM: within limit no-op recorded')
        page.locator('#history button').last.click(); expect(page.locator('#decision')).to_contain_text('Switch off Washing Machine'); print('PASS browser DOM: previous reasoning inspection')
        page.locator('#mode').select_option('live');page.locator('#enabled').uncheck();page.locator('#save').click()
        expect(page.locator('#metrics')).to_contain_text('Live monitoring');expect(page.locator('#metrics')).to_contain_text('Paused')
        page.locator('#logout').click(); expect(page.locator('#login')).to_be_visible(); print('PASS browser DOM: live mode, pause, sign out')
        assert not errors,errors; print('PASS no uncaught JavaScript exceptions in Agent Lab flow')
        b.close()
    con=sqlite3.connect(Path(tmp)/'browser.db'); assert con.execute('pragma integrity_check').fetchone()[0]=='ok';assert con.execute('pragma foreign_key_check').fetchall()==[]; print('PASS SQLite integrity and foreign-key checks');con.close()
