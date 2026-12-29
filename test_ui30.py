from test_system import c,web,seed,pw
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server
import threading,os
os.environ.pop('BOT_TOKEN',None)
uid=c.ident();mail=uid+'@example.org'
with c.db() as d:d.execute('insert into users(id,email,pw) values(?,?,?)',(uid,mail,web.hashpw(pw)))
cid=c.save(uid,seed(1,amount='50000000',person='شرکت بهین',project='ساختمان سرو'))
sv=make_server('127.0.0.1',0,web.app,threaded=True);threading.Thread(target=sv.serve_forever,daemon=True).start();base='http://localhost:'+str(sv.server_port)
with sync_playwright() as pl:
 b=pl.chromium.launch(args=['--no-sandbox','--disable-dev-shm-usage']);p=b.new_page(viewport={'width':390,'height':844},has_touch=True,is_mobile=True);p.set_default_timeout(15000);err=[];p.on('pageerror',lambda e:err.append(str(e)));p.on('dialog',lambda d:d.accept());cdp=p.context.new_cdp_session(p)
 def go(path):
    assert p.goto(base+path).ok;p.evaluate('document.fonts.ready');p.wait_for_timeout(220)
 def shot(n):
    p.wait_for_timeout(300);p.screenshot(path='new30'+n+'.png')
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth && [...document.querySelectorAll("dialog[open]")].every(x=>x.scrollWidth<=x.clientWidth+2)'),n
 def swipe(sel,dx,dy,hold=False):
    loc=p.locator(sel).first;loc.scroll_into_view_if_needed();r=loc.bounding_box();x=r['x']+r['width']*.5;y=r['y']+r['height']*.5
    def event(k,points):cdp.send('Input.dispatchTouchEvent',dict(type=k,touchPoints=points))
    event('touchStart',[dict(x=x,y=y)]);p.wait_for_timeout(650 if hold else 40)
    if not hold:event('touchMove',[dict(x=x+dx,y=y+dy)])
    event('touchEnd',[]);p.wait_for_timeout(450)
 go('/login');p.fill('[name=email]',mail);p.fill('[name=password]',pw);p.click('form button:not([type=button])');p.wait_for_selector('.dash');go('/?page=ledger');shot('ledger')
 swipe('tr[data-id]',-110,0);p.wait_for_selector('[data-save=edit]');swipe('.modalhead',0,115);p.wait_for_selector('#popup',state='hidden');swipe('tr[data-id]',105,0);p.wait_for_selector('[data-save=status]');p.click('#popup [data-close]');swipe('tr[data-id]',0,0,True);p.wait_for_selector('#popup [href$="edit"]');shot('ops');assert 'عملیات سریع' in p.inner_text('#modal-title');p.click('#popup [data-close]');print('PASS swipe edit, dismiss, status and hold',flush=True)
 go('/alerts');p.click('.fold30 summary');p.check('[name=enabled]');p.fill('[name=limit]','4');shot('alerts');p.click('[action="/follow"] button');p.wait_for_selector('.notice');assert c.follow_config(uid)['limit']==4
 go('/?page=ledger');p.click('.person');p.click('[href$="/delay"]');p.select_option('[name=op]','3');p.click('#popup footer button');p.wait_for_selector('#popup .bill');assert c.follow_list(uid);print('PASS follow settings and delay',flush=True)
 p.click('[href$="/swap"]');p.fill('[name=reason]','تمدید دو مرحله‌ای');p.fill('[name=num1]','۴۰۰۰۱');p.fill('[name=amount1]','25000000');shot('swap');p.click('[data-more]');p.fill('[name=num2]','40002');assert p.input_value('[name=amount2]')=='25000000';p.click('#popup footer button');p.wait_for_url('**/exchanges/*');shot('receipt');assert len(c.rows(uid,{}))==2;assert not c.follow_list(uid);print('PASS split replacement, balancing and schedule cleanup',flush=True)
 go('/branding');p.fill('[name=company]','گروه بازرگانی بهین');p.select_option('[name=size]','A5');p.check('[name=signature]');shot('brand');p.click('form[action="/branding"] button');p.wait_for_selector('.notice');assert c.option(uid,'brand')['signature'];print('PASS invoice profile',flush=True)
 for width in (320,390,1280):
    p.set_viewport_size({'width':width,'height':850})
    for path in ['/branding','/alerts','/exchanges','/help','/?page=reports']:
        go(path);assert p.evaluate('document.documentElement.scrollWidth<=innerWidth'),(width,path)
    print('PASS layout',width,flush=True)
 assert not err,err
 b.close()
