import os, re, time, json, base64, hashlib, hmac, secrets, ssl, smtplib, logging
from email.message import EmailMessage
from email.utils import formataddr, make_msgid, formatdate
from cryptography.fernet import Fernet
from flask import session, abort, redirect, render_template
from werkzeug.security import check_password_hash
from jinja2 import Environment, FileSystemLoader, select_autoescape
import core, studio

log=logging.getLogger('tisa.mail')
url='/studio?view=mail'

def vault():
    return Fernet(base64.urlsafe_b64encode(hmac.digest(os.environ['TISA_SECRET'].encode(),b'tisa-smtp-v1','sha256')))

def original():
    return {k:os.getenv('SMTP_'+k.upper(),'587' if k=='port' else '') for k in ('host','port','user','pass','from')}

def config(c,slot='live'):
    r=c.execute('select * from mail421 where slot=?',(slot,)).fetchone()
    if not r:return (original() if slot=='live' else {}),'',0,0,''
    data=json.loads(vault().decrypt(r['cipher']))
    if data[:2]!=[slot,r['rev']]:raise ValueError('mail configuration mismatch')
    return data[2],r['rev'],r['sent'],r['tries'],r['proof']

def active():
    with studio.conn() as c:return config(c)[0]

def store(c,slot,cfg):
    rev=secrets.token_hex(16)
    cipher=vault().encrypt(json.dumps([slot,rev,cfg]).encode())
    c.execute('insert or replace into mail421 values(?,?,?,0,0,?)',(slot,rev,cipher,''))
    return rev

def deliver(msg,cfg=None):
    if cfg is None:cfg=active()
    if not msg.get('Date'):msg['Date']=formatdate(usegmt=True)
    if not msg.get('Auto-Submitted'):msg['Auto-Submitted']='auto-generated'
    msg['From']=formataddr(('چک‌یار تیسا',cfg['from']))
    msg['Message-ID']=make_msgid(domain=cfg['from'].split('@')[-1])
    port=int(cfg['port']);ctx=ssl.create_default_context();host=cfg['host']
    if not host or not cfg['from']:raise ValueError('mail not configured')
    accepted=False
    try:
        with (smtplib.SMTP_SSL(host,port,timeout=10,context=ctx) if port==465 else smtplib.SMTP(host,port,timeout=10)) as s:
            if port!=465:s.starttls(context=ctx)
            if cfg['user']:s.login(cfg['user'],cfg['pass'])
            s.send_message(msg);accepted=True
    except OSError:
        if not accepted:raise

def admin(c,login,f,post,rate,emailof):
    live,lrev,*_=config(c);draft,rev,sent,tries,proof=config(c,'draft');v=lrev+':'+rev
    now=int(time.time());pending=bool(proof and 0<=now-sent<600 and tries<5)
    if not post:
        return dict(sender=live['from'],host=live['host'],port=live['port'],custom=bool(lrev),draft=draft.get('from'),server=draft.get('host'),port2=draft.get('port'),pending=pending,rev=v,note=session.pop('mail_note',''),fallback=original()['from'])
    def back(text):
        session['mail_note']=text;return redirect(url)
    rate('smtp-admin:'+login,18,600)
    if v!=f.get('rev'):return back('تنظیمات تغییر کرده است. دوباره بررسی کنید.')
    op=f.get('op');row=c.execute("select pw from staff where role='admin' and login=?",(login,)).fetchone()
    if not row or not check_password_hash(row[0],f.get('adminpw','')[:160]):return back('رمز مدیر درست نیست.')
    def audit():c.execute('insert into log values(?,?,?)',(now,login,'SMTP: '+op))
    if op=='stage':
        host=f.get('host','').strip().lower();port=f.get('port');user=f.get('user','').strip();pwd=f.get('password','')
        if len(host)>253 or not re.fullmatch(r'(?:[a-z0-9][a-z0-9-]{0,61}[a-z0-9]?\.)+[a-z]{2,63}',host) or port not in ('465','587'):return back('نام میزبان یا پورت معتبر نیست.')
        try:sender=emailof(f.get('sender',''))
        except ValueError:return back('نشانی فرستنده معتبر نیست.')
        if host=='smtp.gmail.com':pwd=pwd.replace(' ','')
        if not (user and pwd and len(user)<=254 and len(pwd)<=512 and (user+pwd).isprintable() and (user+pwd).isascii()):return back('نام کاربری و رمز SMTP را با نویسه‌های انگلیسی وارد کنید.')
        store(c,'draft',{'from':sender,'host':host,'port':port,'user':user,'pass':pwd});audit();return back('پیش‌نویس ذخیره شد. برای تأیید، کد آزمایشی بفرستید.')
    if op=='discard':
        c.execute("delete from mail421 where slot='draft'");audit();return back('پیش‌نویس حذف شد.')
    if op=='restore' and lrev and original()['from'] and original()['host']:
        store(c,'draft',original());audit();return back('تنظیمات نصب برای آزمایش آماده شد. کد را به ایمیل قبلی بفرستید.')
    if op=='probe' and draft:
        rate('smtp-probe:'+login,5,900)
        if now-sent<120:return back('بین دو ارسال، دو دقیقه فاصله بگذارید.')
        code=f'{secrets.randbelow(1000000):06d}';digest=studio.sign('mail:'+rev+code)
        c.execute("update mail421 set sent=?,tries=0,proof='' where slot='draft'",(now,));audit();c.commit()
        msg=EmailMessage();msg['To']=draft['from'];msg['Subject']='تأیید فرستنده | چک‌یار تیسا'
        msg.set_content('کد تأیید فرستنده: '+code+' • اعتبار ۱۰ دقیقه. این کد را به کسی ندهید.')
        msg.add_alternative(render_template('security_email.html',purpose='تأیید فرستندهٔ سامانه',code=code,expiry='۱۰'),subtype='html')
        try:deliver(msg,draft)
        except smtplib.SMTPAuthenticationError:return back('ورود به SMTP رد شد. نام کاربری و رمز برنامه را بررسی کنید.')
        except ssl.SSLError:return back('اتصال امن برقرار نشد. میزبان، پورت و گواهی سرویس را بررسی کنید.')
        except Exception:return back('ارسال انجام نشد. دسترسی سرور به پورت و مجوز فرستنده را بررسی کنید.')
        if not c.execute("update mail421 set proof=? where slot='draft' and rev=? and sent=?",(digest,rev,now)).rowcount:return back('پیش‌نویس تغییر کرده است؛ کد قبلی معتبر نیست.')
        return back('کد به نشانی فرستنده ارسال شد. پوشهٔ هرزنامه را هم بررسی کنید.')
    if op=='publish':
        if not pending:return back('ابتدا کد آزمایشی تازه بگیرید.')
        if not hmac.compare_digest(proof,studio.sign('mail:'+rev+f.get('code','').translate(core.DIGITS).strip())):
            c.execute("update mail421 set tries=tries+1 where slot='draft'");return back('کد اشتباه است. پس از پنج تلاش، کد تازه بگیرید.')
        if draft==original():c.execute('delete from mail421')
        else:
            store(c,'live',draft);c.execute("delete from mail421 where slot='draft'")
        audit();return back('فرستندهٔ جدید برای همهٔ ایمیل‌های سامانه فعال شد.')
    abort(400)

views=Environment(loader=FileSystemLoader(studio.root/'templates'),autoescape=select_autoescape())

def enqueue(c,uid,method):
    c.execute('insert or ignore into greetings values(?,?,0,?)',(uid,method,int(time.time())))

def process():
    now=int(time.time())
    with core.db() as c:
        item=c.execute('select uid,method,tries,email from greetings join users on users.id=greetings.uid where due<=? order by due limit 1',(now,)).fetchone()
        if not item:return False
        uid,method,tries,email=item
        if not c.execute('update greetings set due=?,tries=tries+1 where uid=? and due<=? and tries=?',(now+600,uid,now,tries)).rowcount:return False
    try:
        address=studio.site+'/login';google=method=='google'
        msg=EmailMessage();msg['To']=email;msg['Subject']='به چک‌یار تیسا خوش آمدید'
        msg.set_content('حساب شما با '+('گوگل' if google else 'ایمیل')+' ساخته شد. اولین چک را در دفترتان ثبت کنید و یادآوری سررسید را تنظیم کنید.\n'+address+'\nکد تأیید خود را در اختیار دیگران نگذارید.')
        msg.add_alternative(views.get_template('welcome.html').render(google=google,address=address),subtype='html');deliver(msg)
    except Exception as err:
        log.warning('Welcome delivery attempt %d: %s',tries+1,type(err).__name__)
        if tries<2:
            with core.db() as c:c.execute('update greetings set due=? where uid=?',(now+(120,900)[tries],uid))
            return True
    with core.db() as c:c.execute('delete from greetings where uid=?',(uid,))
    return True

def notify(uid,msg):
    payload=vault().encrypt(json.dumps([uid,msg['To'].__str__(),msg['Subject'].__str__(),msg.get_body(('plain',)).get_content(),msg.get_body(('html',)).get_content()]).encode())
    with core.db() as c:
        c.execute('insert into notices422(uid,payload,due) values(?,?,?)',(uid,payload,int(time.time())))

def send_notice():
    now=int(time.time())
    with core.db() as c:
        item=c.execute('select n.id,n.uid,n.payload,n.tries,u.email from notices422 n join users u on n.uid=u.id where n.due<=? order by n.due limit 1',(now,)).fetchone()
        if not item:return False
        key,uid,blob,tries,email=item
        if not c.execute('update notices422 set tries=tries+1,due=? where id=? and tries=? and due<=?',(now+600,key,tries,now)).rowcount:return False
    try:
        owner,recipient,title,text,html=json.loads(vault().decrypt(blob))
        if (owner,recipient)==(uid,email):
            msg=EmailMessage();msg['To']=email;msg['Subject']=title
            msg.set_content(text);msg.add_alternative(html,subtype='html');deliver(msg)
    except Exception as err:
        log.warning('Device notice attempt %d: %s',tries+1,type(err).__name__)
        if tries<2:
            with core.db() as c:c.execute('update notices422 set due=? where id=?',(now+(60,300)[tries],key))
            return True
        core.audit(uid,'ارسال هشدار ورود ناموفق بود')
    with core.db() as c:c.execute('delete from notices422 where id=?',(key,))
    return True

def loop():
    while True:
        try:
            sent=send_notice()
            if process() or sent:continue
        except Exception as err:log.warning('Welcome queue: %s',type(err).__name__)
        time.sleep(3)
