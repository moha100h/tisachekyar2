from test_system import c,web,seed,pw
from test_30 import photo
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server
import threading,os,logging
logging.getLogger('werkzeug').setLevel(logging.ERROR)
os.environ.pop('BOT_TOKEN',None)
uid=c.ident();mail=uid+'@example.org'
with c.db() as d:d.execute('insert into users(id,email,pw) values(?,?,?)',(uid,mail,web.hashpw(pw)))
sv=make_server('127.0.0.1',0,web.app,threaded=True);threading.Thread(target=sv.serve_forever,daemon=True).start();base='http://localhost:'+str(sv.server_port)
def day(i):return c.jal(c.now()+c.jd.timedelta(days=i))
with sync_playwright() as pl:
 b=pl.chromium.launch(args=['--no-sandbox','--disable-dev-shm-usage']);p=b.new_page(viewport={'width':1280,'height':800},has_touch=True);p.set_default_timeout(16000);err=[];p.on('pageerror',lambda e:err.append(str(e)));p.on('dialog',lambda d:d.accept())
 def shot(name):
    p.evaluate('document.fonts.ready');p.wait_for_timeout(300);p.screenshot(path='view33'+name+'.png');assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1 && [...document.querySelectorAll("dialog[open]")].every(x=>x.scrollWidth<=x.clientWidth+2)'),(name,err)
 p.goto(base+'/login');shot('login');p.set_viewport_size({'width':390,'height':844});shot('phone');p.fill('[name=email]',mail);p.fill('[name=password]',pw);p.click('#reveal33');assert p.get_attribute('[name=password]','type')=='text';p.click('#reveal33');p.click('form button:not([type=button])');p.wait_for_selector('.dash');print('PASS login')
 cid=c.save(uid,seed(22,issued=day(-5),due=day(9)));url='/check/'+cid+'/'
 def go(path):
    assert p.goto(base+path).ok,path
 def pick(sel):
    p.click(sel+' + button');p.wait_for_selector('#jal33[open]')
 def setdate(y,m):
    p.select_option('#jal33 [aria-label=سال]',str(y));p.select_option('#jal33 [aria-label=ماه]',str(m));j=c.jd.date(y,m,1);assert p.locator('.jdays span').count()==j.weekday();assert p.locator('.jdays button').count()==(31 if m<7 else 30 if m<12 or j.isleap() else 29)
 for width in [390,320,768,1280]:
    p.set_viewport_size({'width':width,'height':840});go('/?page=ledger');p.locator('[href="/check/new"]:visible').first.click();pick('[name=due]');setdate(1403,12);shot('date'+str(width));p.click('[data-day="1403/12/30"]');assert p.input_value('[name=due]')=='۱۴۰۳/۱۲/۳۰';pick('[name=due]');setdate(1404,12);p.click('[aria-label="ماه بعد"]');assert p.input_value('#jal33 [aria-label=سال]')=='1405';p.keyboard.press('Escape');assert p.is_visible('#popup[open]');print('PASS add modal leap rollover',width)
 for path,sel in [('edit','issued'),('status','changed'),('renew','due'),('delay','custom'),('swap','due1')]:
    go(url+path);pick('[name='+sel+']');p.click('.jfoot button:first-child');assert p.input_value('[name='+sel+']').startswith(c.fa(c.today()))
    if sel=='custom':assert p.input_value('[name=op]')=='custom'
    if sel=='due1':p.click('[data-more]');pick('[name=issued2]');setdate(1200,1);setdate(1600,12)
    print('PASS',path)
 go('/batch');pick('[data-k=due]');p.click('.jfoot button:first-child');print('PASS batch');go('/?page=reports');pick('[name=start]');p.click('.jfoot button:first-child');p.wait_for_timeout(850);pick('[name=end]');p.click('.jfoot button:first-child');p.wait_for_timeout(850);assert not err,err;print('PASS filters',p.url);b.close()
