from test_system import c,web,seed,pw
from werkzeug.serving import make_server
from threading import Thread
import logging,os
logging.getLogger('werkzeug').setLevel(logging.ERROR)
os.environ.pop('BOT_TOKEN',None)
u=c.ident();email=u+'@example.org'
with c.db() as d:
 d.execute('insert into users(id,email,pw) values(?,?,?)',(u,email,web.hashpw(pw)))
 d.execute('insert into onboarding values(?)',(u,))
for i in range(6):c.save(u,seed(i))
sv=make_server('127.0.0.1',0,web.app,threaded=True);Thread(target=sv.serve_forever,daemon=True).start()
base='http://127.0.0.1:'+str(sv.server_port)
from playwright.sync_api import sync_playwright
with sync_playwright() as pl:
 b=pl.chromium.launch(args=['--no-sandbox','--disable-dev-shm-usage']);p=b.new_page(viewport={'width':390,'height':850});p.set_default_timeout(20000);errors=[];p.on('pageerror',lambda e:errors.append(str(e)));p.goto(base+'/login');p.fill('[name=email]',email);p.fill('[name=password]',pw);p.click('form button[type=submit], form button:not([type])');p.click('#skip');p.wait_for_selector('#tour',state='hidden')
 for path in ['/','/?page=ledger','/?page=people','/?page=projects','/?page=reports','/settings','/alerts','/branding','/security','/batch','/bin','/help','/exchanges','/exchanges?tab=renew','/exchanges?tab=archive']:
    assert p.goto(base+path).ok;p.evaluate('document.fonts.ready')
    for width in [320,390,768,1024,1280]:
        p.set_viewport_size({'width':width,'height':850});p.wait_for_timeout(100)
        if not p.evaluate('document.documentElement.scrollWidth<=innerWidth+1'):
            print('OVERFLOW',path,width,p.evaluate('document.documentElement.scrollWidth'),flush=True);errors.append((path,width))
    print('checked',path,flush=True)
 b.close();assert not errors,errors;print('PASS 75 layout checks')
