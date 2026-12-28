from test_system import c,web,seed,pw
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server
import threading,os
os.environ.pop('BOT_TOKEN',None)
uid=c.ident();mail=uid+'@example.org'
with c.db() as d:d.execute('insert into users(id,email,pw) values(?,?,?)',(uid,mail,web.hashpw(pw)))
for i in range(5):c.save(uid,seed(i))
sv=make_server('127.0.0.1',0,web.app,threaded=True);threading.Thread(target=sv.serve_forever,daemon=True).start();base='http://localhost:'+str(sv.server_port)
with sync_playwright() as pl:
 b=pl.chromium.launch(args=['--no-sandbox','--disable-dev-shm-usage']);p=b.new_page(viewport={'width':390,'height':844});p.set_default_timeout(18000);err=[];p.on('pageerror',lambda e:err.append(str(e)));p.on('dialog',lambda d:d.accept());cdp=p.context.new_cdp_session(p);cdp.send('WebAuthn.enable');cdp.send('WebAuthn.addVirtualAuthenticator',{'options':{'protocol':'ctap2','transport':'internal','hasResidentKey':True,'hasUserVerification':True,'isUserVerified':True,'automaticPresenceSimulation':True}})
 def go(path):
    assert p.goto(base+path).ok;p.evaluate('document.fonts.ready');p.wait_for_timeout(250)
 go('/login');p.fill('[name=email]',mail);p.fill('[name=password]',pw);p.click('form button:not([type=button])');p.wait_for_selector('.dash');p.wait_for_function('!!navigator.serviceWorker.controller');print('PASS service worker',flush=True)
 go('/security');p.fill('[name=proof]',pw);p.click('[data-pass=create]');p.wait_for_timeout(1800);print('feedback',p.locator('#toast').inner_text(),flush=True);p.wait_for_selector('[data-op=keys]');p.screenshot(path='sec26.png');p.click('.burger');p.click('.exit');p.wait_for_url('**/login');p.fill('[name=email]',mail);p.click('[data-pass=get]');p.wait_for_selector('.dash');print('PASS virtual passkey registration and authentication',flush=True)
 go('/settings');p.select_option('#currency','تومان');p.check('#night');go('/');p.click('#mask');assert p.locator('.masked').count()==1;assert p.locator('#mask').get_attribute('aria-pressed')=='true';assert all(x=='— — —' for x in p.locator('[data-amt]').all_text_contents());p.screenshot(path='mask27.png');p.reload();assert p.locator('#mask').get_attribute('aria-pressed')=='true';p.click('#mask');assert p.locator('[data-unit]').first.inner_text()=='تومان';p.screenshot(path='night26.png');go('/settings');p.uncheck('#night');go('/?page=ledger');p.locator('.person').first.click();p.click('[data-star]');p.wait_for_selector('[data-star][aria-pressed=true]');p.click('[href*="clone="]');p.wait_for_selector('[name=amount]');assert not p.input_value('[name=sayad]');p.fill('[name=amount]','120000');p.wait_for_selector('.letters');assert 'صد و بیست هزار' in p.inner_text('.letters');print('PASS dark mode, unit, masking, marker, clone, amount words',flush=True)
 go('/batch');p.fill('[data-k=num]','100');p.fill('[data-k=amount]','2000');p.fill('[data-k=person]','مهدی');p.fill('[data-k=due]',c.today());p.click('#addRow');p.locator('[data-k=num]').last.fill('101');p.click('#batch button:not([type=button])');p.wait_for_selector('#results');assert len(c.rows(uid,{}))==7;print('PASS batch form',flush=True)
 for w in [320,390,1280]:
    p.set_viewport_size({'width':w,'height':844})
    for path in ['/','/settings','/security','/batch','/alerts','/bin','/?page=ledger']:
        go(path);assert p.evaluate('document.documentElement.scrollWidth<=innerWidth'),(w,path)
    if w==390:p.click('.burger');p.wait_for_timeout(500);p.screenshot(path='nav26.png')
    if w==1280:p.screenshot(path='desk26.png')
    print('PASS width',w,flush=True)
 assert not err,err
 b.close()
