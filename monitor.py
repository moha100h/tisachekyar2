"""Unprivileged health sampling and offline audit of our own published URLs."""
from core import *
from html.parser import HTMLParser
from urllib.parse import urlsplit,urljoin
from urllib.robotparser import RobotFileParser
import html, logging,shutil,socket,ssl,smtplib,http.client,xml.etree.ElementTree as ET
from email.message import EmailMessage
from contextlib import closing
log=logging.getLogger('monitor')
def load(k):
    try:return json.loads((home/('monitor-'+k)).read_text())
    except (ValueError,OSError):return {}
def write(k,v):
    path=home/('monitor-'+k);tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(v,ensure_ascii=False));tmp.replace(path)
def beat(task,ok=True):
    try:
        v=load(task);v.update(at=int(time.time()),fail=0 if ok else v.get('fail',0)+1)
        if ok:v['success']=stamp()
        write(task,v)
    except OSError:log.warning('Heartbeat unavailable')
class Tags(HTMLParser):
    def __init__(self):
        super().__init__();self.tags=[];self.title='';self.schema=[];self.capture=''
    def handle_starttag(self,tag,attrs):
        d=dict(attrs);self.tags.append((tag,d))
        if tag=='title':self.capture=tag
        if tag=='script' and d.get('type')=='application/ld+json':self.capture='schema';self.schema.append('')
    def handle_data(self,v):
        if self.capture=='title':self.title+=v
        if self.capture=='schema':self.schema[-1]+=v
    def handle_endtag(self,t):
        if t in ('script','title'):self.capture=''

def audit_site():
    from app import app,studio
    cli=app.test_client(use_cookies=False);base=studio.site
    def get(path):return cli.get(path,base_url=base,headers={'DNT':'1','User-Agent':'TisaInternalAudit/1.0'})
    with studio.conn() as c:paths={studio.path(k) for k,p in studio.docs(c).items() if studio.visible(p)}
    errors=[];seen={};targets={};inbound=set();heavy={}
    def flag(p,t):errors.append([p,t])
    try:
        urls=[x.text for x in ET.fromstring(get('/sitemap.xml').data).findall('.//{*}loc')]
        for u in set(urls)^{base+p for p in paths}:flag(u,'مغایرت نقشه سایت')
        if len(set(urls))!=len(urls):flag('/sitemap.xml','نشانی تکراری')
    except Exception:flag('/sitemap.xml','خطای خواندن نقشه')
    robots=get('/robots.txt');rules=RobotFileParser();rules.parse(robots.text.splitlines())
    if robots.status_code!=200 or base+'/sitemap.xml' not in robots.text:flag('/robots.txt','نقشه یا دسترسی robots')
    for p in sorted(paths):
        r=get(p)
        if r.status_code!=200:flag(p,'خطای پاسخ '+str(r.status_code));continue
        doc=Tags();doc.feed(r.text);meta={d.get('name'):d.get('content','') for t,d in doc.tags if t=='meta'}
        if len(r.data)>250000:flag(p,'حجم HTML بالای ۲۵۰ کیلوبایت')
        if sum(t=='h1' for t,d in doc.tags)!=1:flag(p,'تعداد H1 نادرست')
        if [d.get('href') for t,d in doc.tags if t=='link' and d.get('rel')=='canonical']!=[base+p]:flag(p,'نشانی مرجع اشتباه')
        if 'noindex' in (meta.get('robots','')+r.headers.get('X-Robots-Tag','')).lower():flag(p,'عدم نمایه‌سازی')
        for bot in ('Googlebot','Bingbot','OAI-SearchBot'):
            if not rules.can_fetch(bot,base+p):flag(p,'محدودیت '+bot)
        for label,value in [('عنوان',doc.title.strip()),('توضیح',meta.get('description','').strip())]:
            if len(value)<(6 if label=='عنوان' else 35):flag(p,label+' ناقص')
            if (label,value) in seen:flag(p,label+' تکراری با '+seen[label,value])
            seen[label,value]=p
        try:
            valid=False
            for raw in doc.schema:
                graph=json.loads(raw);nodes=graph if isinstance(graph,list) else graph.get('@graph',[graph]);valid=bool(nodes) and all(n.get('@type') for n in nodes)
                if not valid:break
            if not valid:flag(p,'ساختار JSON-LD ناقص')
        except Exception:flag(p,'خطای JSON-LD')
        for t,d in doc.tags:
            if t not in ('a','img','script','link'):continue
            val=d.get('src' if t in ('img','script') else 'href')
            if not val or val.startswith('#'):continue
            u=urlsplit(urljoin(base+p,val));dest=u.path
            if u.netloc!=urlsplit(base).netloc or not dest.startswith('/') or dest.startswith('//'):continue
            if dest!=p and t=='a':inbound.add(dest)
            if dest not in paths:targets.setdefault(dest,p)
        time.sleep(.012)
    for dest,p in targets.items():
        if dest in ('/demo','/demo/'):
            if get(dest).status_code not in (200,302):flag(p,'خطای دسترسی به دمو')
            continue
        if not dest.startswith(('/static/','/media/')):
            adapter=app.url_map.bind(urlsplit(base).netloc,url_scheme='https')
            try:endpoint,args=adapter.match(dest)
            except Exception:flag(p,'پیوند خراب: '+dest);continue
            if endpoint in ('public311','entry311'):flag(p,'مقصد منتشر نشده: '+dest)
            continue
        with get(dest) as r:
            if r.status_code!=200:flag(p,'فایل خراب: '+dest)
            elif (r.content_length or 0)>1500000:flag(p,'فایل سنگین: '+dest)
    for p in paths-inbound-{'/'}:flag(p,'بدون لینک ورودی')
    n=len(paths);bad=len({p for p,_ in errors}&paths);other=len({p for p,_ in errors}-paths)
    return dict(at=stamp(),day=today(),score=max(0,round(100*(n-bad)/max(1,n))-5*other),pages=n,count=len(errors),errors=errors[:250])

def storage():
    database=pics=backups=0;seen=set()
    for p in home.iterdir():
        if p.name.endswith(('.db','.sqlite','-wal')):
            database+=p.stat().st_size
            if re.fullmatch('[0-9a-f]{32}.db',p.name):
                with closing(sqlite3.connect(p.as_uri()+'?mode=ro',uri=True,timeout=1)) as c:
                    if c.execute("select 1 from sqlite_master where name='pics'").fetchone():pics+=c.execute('select coalesce(sum(length(original)+coalesce(length(preview),0)),0) from pics').fetchone()[0]
        if p.suffix=='.zip' or p.name.startswith('pool-'):
            for f in ([p] if p.suffix=='.zip' else p.iterdir()):
                try:stat=f.stat()
                except FileNotFoundError:continue
                if stat.st_ino not in seen:backups+=stat.st_size;seen.add(stat.st_ino)
    return {'دیتابیس‌ها':database,'تصاویر داخل دیتابیس':pics,'پشتیبان‌های دفتر':backups}

def sample():
    def cpu():
        vals=list(map(int,Path('/proc/stat').read_text().splitlines()[0].split()[1:9]));return sum(vals),sum(vals[3:5])
    a,b=cpu();time.sleep(.25);x,y=cpu();ram={l.split(':')[0]:int(l.split()[1]) for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith(('MemTotal:','MemAvailable:'))};disk=shutil.disk_usage(home)
    metrics={'پردازنده':round(100*(1-(y-b)/max(x-a,1))),'رم':round(100*(1-ram['MemAvailable']/ram['MemTotal'])),'دیسک':round(100*disk.used/disk.total)}
    host=urlsplit(env('BASE_URL','')).hostname;issues=[];ms=days=None
    if metrics['دیسک']>=85 or disk.free<512*1024**2:issues.append('فضای ذخیره‌سازی کم است')
    fault=''
    try:
        start=time.monotonic()
        with closing(http.client.HTTPConnection('127.0.0.1',8724,timeout=6)) as conn:
            conn.request('GET','/login',headers={'Host':host or 'localhost','X-Forwarded-Proto':urlsplit(env('BASE_URL','')).scheme or 'http','User-Agent':'TisaMonitor/4.1.2','DNT':'1'})
            r=conn.getresponse();body=r.read(512000)
            if r.status!=200:fault=f'کد پاسخ HTTP {r.status}'
            elif 'ورود به حساب'.encode() not in body:fault='محتوای صفحهٔ ورود شناخته نشد'
            else:ms=round(1000*(time.monotonic()-start))
    except TimeoutError:fault='پاسخ پس از ۶ ثانیه نرسید'
    except ConnectionRefusedError:fault='اتصال به سرویس وب رد شد'
    except (OSError,http.client.HTTPException) as exc:fault='خطای ارتباط محلی: '+type(exc).__name__
    except Exception:
        log.exception('Internal probe error');fault='خطای داخلی ابزار پایش؛ قطعی سایت تأیید نشده است'
    prev=load('sample');fails=0
    if fault:
        fails=1+(prev.get('webFailures',0) if 0<=time.time()-prev.get('ts',0)<180 else 0)
        log.warning('Local probe /login #%d: %s',fails,fault)
        if fails>=3:issues.append('پایش محلی صفحهٔ ورود • '+fault+' • '+str(fails)+' بار متوالی')
    if host and not re.fullmatch('[0-9.]+',host):
        try:
            with socket.create_connection(('127.0.0.1',443),timeout=4) as conn, ssl.create_default_context().wrap_socket(conn,server_hostname=host) as tls:
                days=int((ssl.cert_time_to_seconds(tls.getpeercert()['notAfter'])-time.time())//86400)
            if days<=14:issues.append('کمتر از ۱۵ روز تا پایان SSL')
        except Exception:issues.append('اعتبار SSL مبدأ بررسی نشد')
    return dict(webFailures=fails,webError=fault,metrics=metrics,ms=ms,days=days,issues=issues,at=stamp(),ts=time.time())

def dashboard():
    d=load('sample');d['jobs']=[];d['seo']=load('audit');d['volumes']=load('storage');alerts=d.setdefault('issues',[])
    if time.time()-d.get('ts',0)>240:alerts.append('داده‌های پایش تازه نیست')
    for task,label in [('backup','پشتیبان‌گیری'),('alerts','اعلان‌ها'),('bot','ربات'),('seo','ممیزی شبانه')]:
        r=load(task);status='عادی'
        if task=='bot' and not env('BOT_TOKEN'):status='غیرفعال'
        elif r.get('fail',0)>=2:status='شکست مکرر';alerts.append(label+' • '+status)
        elif time.time()-r.get('at',0)>(92000 if task=='seo' else 240):status='بدون گزارش';alerts.append(label+' • '+status)
        elif r.get('fail'):status='خطای اجرا'
        d['jobs'].append((label,status,r.get('success','—')))
    return d

def notify(items):
    dst=env('MONITOR_EMAIL') or env('SMTP_FROM');last=load('last')
    if not dst or not items or time.time()-last.get('at',0)<21600:return
    msg=EmailMessage();msg['To']=dst;msg['From']=env('SMTP_FROM');msg['Subject']='هشدار پایش چک‌یار تیسا';msg.set_content(stamp()+'\n'+'\n'.join(items)+'\nنتیجهٔ بررسی داخلی سرور است. در مدیریت، بخش پایش را بررسی کنید.')
    alerts=''.join('<li>'+html.escape(i)+'</li>' for i in items)
    msg.add_alternative(f"""<div dir="rtl" lang="fa" style="font:15px/2 Tahoma,sans-serif;background:#f3f4f6;padding:20px"><div style="margin:auto;max-width:520px;background:white;border-radius:16px;overflow:hidden"><div style="background:#202124;color:#f2cc77;padding:16px 24px">چک‌یار تیسا  |  پایش سرور</div><div style="padding:18px 24px"><small>{stamp()} • تهران</small><h3>نیاز به بررسی مدیر</h3><ul>{alerts}</ul><p>این گزارش از داخل سرور تهیه شده و به‌تنهایی نشان‌دهندهٔ قطعی عمومی سایت نیست. از پنل مدیریت، بخش پایش را بررسی کنید.</p></div></div></div>""",subtype='html')
    ctx=ssl.create_default_context();port=int(env('SMTP_PORT','587'))
    with (smtplib.SMTP_SSL(env('SMTP_HOST'),port,timeout=15,context=ctx) if port==465 else smtplib.SMTP(env('SMTP_HOST'),port,timeout=15)) as server:
        if port!=465:server.starttls(context=ctx)
        if env('SMTP_USER'):server.login(env('SMTP_USER'),env('SMTP_PASS'))
        server.send_message(msg)
    write('last',dict(at=time.time()))

def loop():
    next_storage=next_audit=0;begin=time.time()
    while True:
        try:
            write('sample',sample());at=time.time();old=load('audit')
            if at>=next_audit and (not old or (now().hour>=2 and old.get('day')!=today())):
                next_audit=at+1800
                try:write('audit',audit_site());beat('seo')
                except Exception:beat('seo',False);log.exception('SEO audit failed')
            if at>=next_storage:
                next_storage=at+1800;write('storage',storage())
            if at-begin>240:notify(dashboard()['issues'])
        except Exception as exc:log.warning('Monitoring: %s',type(exc).__name__)
        time.sleep(60)
