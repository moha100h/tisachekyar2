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
 b=pl.chromium.launch(args=['--no-sandbox','--disable-dev-shm-usage']);p=b.new_page(viewport={'width':390,'height':844},has_touch=True,is_mobile=True);p.set_default_timeout(13000);err=[];p.on('pageerror',lambda e:err.append(str(e)));p.on('dialog',lambda d:d.accept())
 def shot(n):
    p.evaluate('document.fonts.ready');p.wait_for_timeout(360);p.screenshot(path='x32'+n+str(width)+'.png')
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth && [...document.querySelectorAll("dialog[open]")].every(x=>x.scrollWidth<=x.clientWidth+2)'),(n,width)
 p.goto(base+'/login');p.fill('[name=email]',mail);p.fill('[name=password]',pw);p.click('form button:not([type=button])');p.wait_for_selector('.dash');
 for i in range(3):c.save(uid,seed(20+i,person=['مریم رضایی','شرکت بهین','علی کریمی'][i],amount='310000000',due=day(i+3)))
 for i,width in enumerate([390,1280,320,768]):
    p.set_viewport_size({'width':width,'height':860})
    num='00382'+str(i);cid=c.save(uid,seed(i,num=num,amount='45000000',person='بازرگانی آفتاب',issued=day(-8),due=day(-2),status=c.statuses[2 if i%2==0 else 0]),image=photo());row='[data-check="'+cid+'"]'
    p.goto(base+'/');
    if width<=1180:p.click('.burger')
    p.click('#drawer a[href="/exchanges"]');p.wait_for_selector(row);shot('hub');p.fill('.find32 input[type=search]',c.fa(num));p.click('.find32 button');p.wait_for_selector(row);assert p.locator('.check32').count()==1
    p.click(row+' [href$="/renew"]');p.fill('[name=due]',c.fa(day(10)));p.fill('[name=reason]','درخواست مشتری');shot('renew');p.click('#popup footer button');p.wait_for_selector('#popup .bill');assert c.get(uid,cid)['due']==day(10);assert c.get(uid,cid)['pic']==c.digest(photo());shot('detail');p.click('#popup [data-close]');p.click('.tabs32 a[href$=renew]');p.wait_for_selector('.hub32 .device');assert c.fa(num) in p.inner_text('.hub32');print('PASS renewal',width,flush=True)
    p.click('.tabs32 a[href$=active]');p.click(row+' [href$="/swap"]');p.fill('[name=reason]','تبدیل به دو چک');p.fill('[name=num1]',num+'1');p.fill('[name=amount1]','۱۵۰۰۰۰۰۰');p.click('[data-more]');p.fill('[name=num2]',num+'2');p.set_input_files('[name=img1]',dict(name='check.png',mimeType='image/png',buffer=photo()));shot('swap');p.click('#popup footer button');p.wait_for_url('**/exchanges/*');shot('receipt');assert not c.get(uid,cid);assert len(c.rows(uid,{}))==5+2*i
    p.goto(base+'/exchanges?tab=renew');assert p.locator('a.device[href="/exchanges/'+cid+'"]').count()==1
    p.click('.tabs32 a[href$=archive]');p.wait_for_selector('a.device[href="/exchanges/'+cid+'"]');assert not err,err;print('PASS exchange + history',width,flush=True)
 b.close()
