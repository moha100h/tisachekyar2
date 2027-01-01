from core import *
import secrets, smtplib, ssl
from email.message import EmailMessage
from email_validator import validate_email, EmailNotValidError
from flask import (
    Flask,
    render_template,
    request,
    session,
    redirect,
    g,
    abort,
    flash,
    send_file,
)
from werkzeug.security import (
    generate_password_hash as hashpw,
    check_password_hash as checkpw,
)
from authlib.integrations.flask_client import OAuth

import showcase
app = Flask(__name__)
showcase.mount(app)
app.secret_key = secret
base = env("BASE_URL", "").rstrip("/")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=base.startswith("https:"),
    PERMANENT_SESSION_LIFETIME=43200,
    SESSION_REFRESH_EACH_REQUEST=True,
    MAX_CONTENT_LENGTH=512 * 1024**2,
)
if base:
    from urllib.parse import urlsplit

    app.config["TRUSTED_HOSTS"] = [urlsplit(base).hostname]
app.jinja_env.globals.update(**helpers, tehran_day=lambda:now().date().isoformat(), bot=bool(env("BOT_TOKEN")))


def token():
    return secrets.token_urlsafe(30)


from fido2.server import Fido2Server
from fido2.webauthn import PublicKeyCredentialRpEntity,PublicKeyCredentialUserEntity,AttestedCredentialData,UserVerificationRequirement
from flask import jsonify
from urllib.parse import urlsplit


def prefs(uid):
    with db() as c:return one(c,'select * from prefs where uid=?',uid) or dict(otp=0,idle=15)


def otp_send(u,scope):
    rate('otp26'+u['id'],6,900)
    code=f'{secrets.randbelow(1000000):06d}'
    with db() as c:c.execute('insert or replace into codes values(?,?,?,?,0)',(u['email'],scope,sign((scope+u['id']+code).encode()),int(time.time())+300))
    try:sendmail(u['email'],code,'security')
    except Exception:raise ValueError('ارسال کد ممکن نشد. تنظیمات ایمیل را بررسی کنید.')


def otp_check(u,scope):
    ok=False
    with db() as c:
        c.execute('begin immediate')
        x=one(c,'select * from codes where email=? and purpose=?',u['email'],scope)
        if x and x['tries']<5 and x['expires']>time.time():
            ok=hmac.compare_digest(x['token'],sign((scope+u['id']+norm(request.form.get('otp',''))).encode()))
            c.execute(('delete from codes' if ok else 'update codes set tries=tries+1')+' where email=? and purpose=?',(u['email'],scope))
    if not ok:raise ValueError('کد نادرست یا منقضی است.')


def login(u,verified=False,via_google=False):
    uid=u['id']
    if not verified and prefs(uid)['otp']:
        session.clear();session.update(csrf=token(),challenge=[uid,u['ver']],google_second=via_google)
        otp_send(u,'second');return redirect('/second')
    sid=token();dev=request.user_agent.string[:140];now_s=int(time.time())
    with db() as c:
        c.execute('delete from sessions where seen<?',(now_s-43200,))
        c.execute('insert into sessions values(?,?,?,?,?)',(sid,uid,dev,now_s,u['ver']))
    known=request.cookies.get('tisaDevice','')
    marker=sign(('known:'+uid+dev).encode())
    session.clear();session.permanent=True
    session.update(uid=uid,v=u['ver'],csrf=token(),sid=sid)
    audit(uid,'ورود' if known==marker else 'ورود از مرورگر جدید',dev)
    if via_google:
        studio.stat('ورود موفق گوگل');audit(uid,'ورود با گوگل')
    result=redirect('/')
    if known!=marker:
        result.set_cookie('tisaDevice',marker,max_age=7776000,httponly=True,secure=base.startswith('https:'),samesite='Lax')
        try:
            if env('SMTP_HOST') or mailing.active()['host']:sendmail(u['email'],stamp(),'device',queue_uid=uid)
        except Exception:audit(uid,'ارسال هشدار ورود ناموفق بود')
    return result


@app.route('/second',methods=['GET','POST'])
def second():
    if not session.get('challenge'):return redirect('/login')
    uid,ver=session['challenge'];u=user(uid)
    if not u or u['ver']!=ver:return redirect('/login')
    if request.method=='POST':
        try:otp_check(u,'second')
        except ValueError as e:flash(str(e));return redirect('/second')
        return login(u,True,session.pop("google_second",False))
    return render_template('second.html')


def check_session():
    uid=session['uid'];sid=session.get('sid');ts=int(time.time())
    with db() as c:
        u=one(c,"""select users.*,sessions.seen as last_seen,coalesce(prefs.idle,15) as idle_minutes
            from users join sessions on sessions.uid=users.id and sessions.ver=users.ver
            left join prefs on prefs.uid=users.id
            where users.id=? and sessions.sid=? and users.ver=?""",uid,sid,session.get('v'))
        if not u:return False
        if ts-u['last_seen']>=u['idle_minutes']*60:
            c.execute('delete from sessions where sid=? and uid=? and seen=?',(sid,uid,u['last_seen']))
            return False
        if ts>u['last_seen']:
            c.execute('update sessions set seen=? where sid=? and uid=? and seen<?',(ts,sid,uid,ts))
        g.u=u
        return True


@app.post('/alive')
def alive():
    return {'ok':True}


def require_identity():
    u=g.u;rate('reauth'+u['id'],10,600)
    if u['pw'] and checkpw(u['pw'],request.form.get('proof','')):return
    if request.form.get('otp'):return otp_check(u,'confirm')
    raise ValueError('رمز فعلی یا کد ایمیلی تأیید هویت لازم است.')


@app.route('/security',methods=['GET','POST'])
def security():
    uid=g.u['id'];f=request.form;cfg=prefs(uid)
    if request.method=='POST':
        op=f.get('op');label={'grant':'مجوز بازگردانی ربات','save':'تغییر امنیت حساب','keys':'حذف کلیدهای ورود','all':'خروج از همه دستگاه‌ها','end':'قطع نشست','code':'ارسال کد تأیید'}.get(op)
        if not label:abort(400)
        if op=='code':otp_send(g.u,'confirm')
        if op=='code' and ajax():return {'ok':True}
        if op=='code':flash('کد پنج‌دقیقه‌ای به ایمیل شما ارسال شد.');return redirect('/security')
        if op in ('save','keys','grant'):
            if op=='save' and 'otp_on' in f and not cfg['otp']:otp_check(g.u,'confirm')
            else:require_identity()
        with db() as c:
            if op=='save':
                delay=f.get('idle');
                if delay not in ('5','10','15','30','60'):abort(400)
                c.execute('insert or replace into prefs values(?,?,?)',(uid,int('otp_on' in f),int(delay)))
            if op=='keys':c.execute('delete from passkeys where uid=?',(uid,))
            if op=='grant' and g.u['chat']:c.execute('insert or replace into grants values(?,?,?)',(uid,g.u['chat'],int(time.time())+180))
            if op=='all':c.execute('update users set ver=ver+1 where id=?',(uid,))
            if op=='end':c.execute('delete from sessions where uid=? and sid=?',(uid,f.get('target')))
        audit(uid,label);flash(label+' انجام شد.')
        if op=='all':session.clear();session['signedout']=True;return redirect('/login')
        return redirect('/security')
    with db() as c:
        devices=c.execute('select * from sessions where uid=? and ver=? and seen>? order by seen desc',(uid,g.u['ver'],int(time.time())-cfg['idle']*60)).fetchall()
        events=c.execute('select * from events where uid=? order by rowid desc limit 10',(uid,)).fetchall()
        count=one(c,'select count(*) from passkeys where uid=?',uid)[0]
    return render_template('security.html',page='security',devices=devices,events=events,cfg=cfg,count=count)


from ipaddress import ip_address

@app.template_global()
def key_issue():
    site=urlsplit(base or request.host_url)
    host=site.hostname or ''
    try: ip_address(host)
    except ValueError: pass
    else: return 'با نشانی IP، حتی با HTTPS، نمی‌توان کلید ورود ساخت یا از آن استفاده کرد.'
    if host=='localhost' and site.scheme in ('http','https'): return ''
    if not base or site.scheme!='https' or '.' not in host:
        return 'نشانی اصلی سامانه باید روی یک دامنه با HTTPS معتبر تنظیم شود.'
    return ''

@app.post('/credential/<op>')
def credential(op):
    if op not in ('create','get','finish'):abort(404)
    origin=base or request.host_url.rstrip('/')
    issue=key_issue()
    if issue: raise ValueError(issue)
    server=Fido2Server(PublicKeyCredentialRpEntity(id=urlsplit(origin).hostname,name='Tisa Checkyar'),verify_origin=lambda x:x==origin)
    rate('passkey:'+str(request.headers.get('X-Real-IP',request.remote_addr)),40,600)
    if op!='finish':
        if op=='create':
            if not g.u:abort(403)
            require_identity();u=g.u
        else:
            if g.u:abort(403)
            with db() as c:u=one(c,'select * from users where email=?',emailof(request.form.get('email','')))
        if not u:raise ValueError('کلید ورود پیدا نشد.')
        with db() as c:creds=[AttestedCredentialData(r[0]) for r in c.execute('select cred from passkeys where uid=?',(u['id'],))]
        options=dict(credentials=creds,user_verification=UserVerificationRequirement.REQUIRED)
        if op=='create':
            opts,state=server.register_begin(PublicKeyCredentialUserEntity(id=u['id'].encode(),name=u['email'],display_name=u['email']),**options)
        else:
            if not creds:raise ValueError('کلید ورود ثبت نشده است.')
            opts,state=server.authenticate_begin(**options)
        k=token();session['webauthn']=[k,op,u['id'],u['ver'],state]
        with db() as c:
            c.execute('delete from challenges where until<?',(int(time.time()),));c.execute('insert into challenges values(?,?)',(k,int(time.time())+120))
        return jsonify(dict(opts))
    if 'webauthn' not in session:abort(403)
    k,kind,uid,ver,state=session.pop('webauthn');u=user(uid)
    with db() as c:
        if not c.execute('delete from challenges where k=? and until>?',(k,int(time.time()))).rowcount or ver!=u['ver']:abort(403)
        creds=[AttestedCredentialData(r[0]) for r in c.execute('select cred from passkeys where uid=?',(uid,))]
    try:
        state['user_verification']=UserVerificationRequirement.REQUIRED
        data=json.loads(request.form['data'])
        if kind=='create':
            if not g.u or uid!=g.u['id']:abort(403)
            new=server.register_complete(state,data).credential_data
            with db() as c:c.execute('insert into passkeys values(?,?)',(uid,bytes(new)))
            audit(uid,'ثبت کلید ورود');return {'next':'/security'}
        server.authenticate_complete(state,creds,data)
    except (ValueError,KeyError,TypeError,sqlite3.Error):raise ValueError('کلید معتبر نیست.')
    return login(u)
@app.before_request
def before():
    if showcase.active():return showcase.enter(rate)
    # Preserve routing errors, especially invalid Host, instead of redirecting to the same login URL.
    if request.routing_exception is not None:
        return None
    if request.endpoint in {'public311','entry311','media311','social311','bot311','robots311','map311','key320','guide320','pulse311','studio311'}:
        g.u=None
        return
    if request.endpoint=='index' and session.pop('signedout',False):return redirect('/login')
    if request.endpoint=='index' and not session.get('uid') and not request.args.get('page') and not any(x in request.args for x in ('q','person','status','project','kind','start','end','recipient')):
        return landing311()
    if request.endpoint=='static' and request.method in ('GET','HEAD') and not request.headers.get('Range'):
        name=request.view_args['filename']
        if re.fullmatch(r'[a-zA-Z0-9_-]+\.(js|css|svg)',name):
            encoding=request.accept_encodings.best_match(['br','gzip','identity'])
            if encoding in ('br','gzip') and (root/'static'/name).is_file():
                from flask import Response
                blob,etag=static322(name,encoding)
                out=Response(blob,mimetype={'js':'text/javascript','css':'text/css','svg':'image/svg+xml'}[name.split('.')[-1]])
                out.headers['Content-Encoding']=encoding;out.set_etag(etag)
                return out.make_conditional(request)
    if request.endpoint in ("static","sw"):
        return
    session.setdefault("csrf", token())
    g.u=None
    if 'uid' in session and not check_session():
        session.clear()
        return redirect("/login")
    if not g.u and request.endpoint not in ["auth", "oauth", "callback","credential","second","cap_refresh"]:
        return redirect("/login")
    if request.method == "POST":
        if request.endpoint in ('auth','second','credential','cap_refresh'):
            request.max_content_length=128*1024
        elif request.path != "/restore":
            request.max_content_length = 74 * 1024**2 if request.endpoint in ("edit","swap","batch") else 13 * 1024**2
        if not hmac.compare_digest(
            session["csrf"].encode(), request.form.get("csrf", "").encode()
        ):
            abort(400)
    if g.u:
        uid=g.u['id']
        if request.endpoint=='download':rate('zipdownload:'+uid,8,60)
        if request.endpoint=='change':rate('password:'+uid,8,600)
        if request.endpoint=='exchanges' and 'pdf' in request.args:
            rate('bill:'+uid,12,60)
        if request.endpoint in ('bill','excel','make','recover'):
            cap={'bill':12,'excel':10,'make':4,'recover':3}[request.endpoint]
            rate(request.endpoint+':'+uid,cap,60)
        if request.endpoint=='index' and request.args.get('q'):
            rate('search:'+uid,120,60)


problems={
 400:('درخواست معتبر نیست','صفحه را دوباره باز کنید. اگر فرم مدت زیادی باز بوده، اطلاعات آن را بررسی و دوباره ارسال کنید.'),
 401:('ورود دوباره لازم است','برای ادامه، وارد حساب خود شوید.'),
 403:('دسترسی به این بخش ندارید','این قابلیت ممکن است فقط در حساب شخصی یا با مجوز مدیر فعال باشد.'),
 404:('صفحه پیدا نشد','نشانی را بررسی کنید. ممکن است صفحه جابه‌جا شده باشد یا این مورد دیگر در دفتر شما نباشد.'),
 405:('این روش درخواست مجاز نیست','به صفحه اصلی برگردید و عملیات را از دکمه مربوط به آن انجام دهید.'),
 409:('اطلاعات تغییر کرده است','پیش از تلاش دوباره، آخرین وضعیت را در دفتر بررسی کنید.'),
 410:('این نشانی دیگر فعال نیست','برای یافتن مسیر جدید، راهنمای سامانه را ببینید.'),
 413:('حجم فایل بیش از حد مجاز است','فایل کوچک‌تری مطابق محدودیت درج‌شده در فرم انتخاب کنید.'),
 422:('اطلاعات قابل ثبت نیست','ورودی‌ها را بررسی کنید و دوباره تلاش کنید.'),
 429:('تعداد درخواست‌ها زیاد است','کمی صبر کنید و دوباره تلاش کنید.'),
 500:('خطایی در سامانه رخ داد','اگر در حال ثبت چک بودید، قبل از تکرار عملیات، دفتر را بررسی کنید.'),
 502:('پاسخی از سرویس دریافت نشد','چند لحظه دیگر دوباره تلاش کنید.'),
 503:('سرویس موقتاً در دسترس نیست','چند دقیقه دیگر دوباره امتحان کنید.'),
 504:('دریافت پاسخ طول کشید','قبل از تکرار عملیات، نتیجه را در دفتر بررسی کنید.')}

@app.after_request
def headers(r):
    if request.endpoint in ('entry311','public311','robots311','map311','guide320') or getattr(g,'pub',False):studio.robot_hit(r.status_code)
    r.headers.update(
        {
            "Cache-Control": "private, no-store",
            "X-Frame-Options":"DENY",
            "Permissions-Policy":"geolocation=(), microphone=(), camera=(self), payment=(), usb=()",
            "Cross-Origin-Resource-Policy":"same-origin",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
        }
    )
    if request.endpoint=='auth':
        r.headers['Content-Security-Policy']=r.headers['Content-Security-Policy'].replace('blob:;', 'blob: data:;')
    if base.startswith('https://') and not re.fullmatch(r'[0-9.:]+',urlsplit(base).hostname or ''):
        r.headers['Strict-Transport-Security']='max-age=2592000'
    if request.endpoint == 'static' and r.status_code in (200,304):
        r.vary.add('Accept-Encoding')
        r.headers['Cache-Control'] = 'public, max-age=604800' if request.path.endswith('.ttf') else 'public, max-age=0, must-revalidate'
    if r.mimetype == "application/pdf":
        r.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
    if r.status_code in problems and not (request.endpoint=='studio311' and r.status_code in (403,422,400,409) and b'/static/studio.css' in r.get_data()):
        code=r.status_code
        title,advice=problems[code]
        if code==429 and r.headers.get('Retry-After','').isdigit():advice='پس از '+fa(r.headers['Retry-After'])+' ثانیه دوباره تلاش کنید.'
        if not r.is_json and (r.mimetype=='text/html' or code in (413,429)):
            if ajax() or request.endpoint=='pulse311' or request.accept_mimetypes.best=='application/json':
                r.set_data(jsonify(error=title+'؛ '+advice,code=code).get_data());r.mimetype='application/json'
            else:
                r.set_data(render_template('missing.html',code=code,title=title,advice=advice,demo=showcase.active(),admin=request.path.startswith('/studio')));r.mimetype='text/html'
        r.headers['X-Robots-Tag']='noindex, nofollow, noarchive'
    if not getattr(g,'pub',False) or r.status_code!=200:
        if request.endpoint not in ('static','media311','social311','robots311','map311','key320','guide320'):r.headers['X-Robots-Tag']='noindex, nofollow, noarchive'
    if getattr(g,'entered_demo',False):
        r.set_cookie('tisaTrial',studio.sign('trial:'+request.cookies.get('tisaOrigin','')),httponly=True,samesite='Lax',secure=base.startswith('https:') or request.is_secure,max_age=1800)
    if getattr(g,'completed_signup',False):
        for cookie in ('tisaOrigin','tisaTrial'):r.delete_cookie(cookie)
    if (getattr(g,'pub',False) or request.endpoint in ('map311','guide320','robots311')) and r.status_code==200:
        r.vary.add('Cookie')
        r.vary.add('Accept-Encoding')
        if request.endpoint!='index' and not request.cookies:r.headers['Cache-Control']='public, max-age=0, must-revalidate'
        encoding=request.accept_encodings.best_match(['br','gzip','identity'])
        if encoding=='br' and len(r.get_data())>1500:
            import brotli
            r.set_data(compress320(r.get_data()));r.headers['Content-Encoding']='br'
        elif encoding=='gzip' and len(r.get_data())>1500:
            import gzip
            r.set_data(gzip400(r.get_data()));r.headers['Content-Encoding']='gzip'
        r.add_etag();r.make_conditional(request)
    if request.endpoint in ('social311','media311') and r.status_code in (200,304):r.headers['Cache-Control']='public, max-age=86400';r.headers['Cross-Origin-Resource-Policy']='cross-origin'
    if request.endpoint=='static' and r.status_code in (200,304) and request.args.get('v') in ('313','314','315','320','321','322','323','400','410','411','412','413','414','420','421','422') and request.path.endswith(('.js','.css')):
        r.headers['Cache-Control']='public, max-age=31536000, immutable'
    if request.endpoint=='static' and r.status_code in (200,304) and request.path.endswith(('.woff2','.webp')):r.headers['Cache-Control']='public,max-age=604800'
    return r


@app.errorhandler(ValueError)
def fail(e):
    if request.endpoint in ('manage420','callback') and g.u:flash(str(e));return redirect('/settings')
    if request.endpoint=="pledges":flash(str(e));return redirect("/pledges")
    if ajax():
        return {"error": str(e)}, 422
    flash(str(e))
    return redirect(
        "/settings"
        if request.path in ["/settings", "/restore", "/password", "/pair", "/unlink", "/daily"]
        else "/login"
        if not g.u
        else "/"
    )


@app.errorhandler(413)
def large(e):
    return "حجم فایل بیش از حد مجاز است.", 413


def rate(key,n,period):
    wait=quota(key,n,period)
    if wait:
        message=f'درخواست زیاد است؛ {fa(wait)} ثانیه دیگر دوباره تلاش کنید.'
        body=jsonify(error=message) if ajax() else app.response_class(message,mimetype='text/plain')
        body.status_code=429
        body.headers['Retry-After']=str(wait)
        abort(body)


def sendmail(email, code, mode="signup", *, queue_uid=None):
    msg = EmailMessage()
    msg["To"] = email

    purpose = "بازیابی رمز عبور" if mode == "forgot" else "تأیید حساب کاربری"
    if mode=="security": purpose="تأیید هویت"
    msg["Subject"] = purpose + " | چک‌یار تیسا"
    if mode=='identity':
        msg.replace_header('Subject',code+' | چک‌یار تیسا')
        msg.set_content(code+'؛ '+stamp()+' به وقت تهران. اگر شما نبودید، از نشانی همیشگی وارد بخش امنیت شوید و نشست‌ها را بررسی کنید.')
        msg.add_alternative(render_template('identity_email.html',event=code,when=fa(stamp())),subtype='html')
    elif mode=='device':
        from flask import has_request_context
        ua=request.user_agent.string.lower() if has_request_context() else ''
        device=next((name for tag,name in [('iphone','iPhone'),('ipad','iPad'),('android','Android'),('windows','Windows'),('macintosh','macOS'),('linux','Linux')] if tag in ua),'نامشخص')
        browser=next((name for tag,name in [('edg','Edge'),('opr/','Opera'),('fxios','Firefox'),('firefox','Firefox'),('crios','Chrome'),('chrome','Chrome'),('safari','Safari')] if tag in ua),'نامشخص')
        msg.replace_header('Subject','ورود از مرورگر جدید | چک‌یار تیسا')
        when=fa(code)
        msg.set_content(f'چک‌یار تیسا | ورود از مرورگر جدید در {when} به وقت تهران. دستگاه و مرورگر احتمالی: {device} / {browser}. اگر شما نبودید، از نشانی همیشگی وارد بخش امنیت شوید، نشست‌های ناشناس را ببندید و رمزتان را تغییر دهید.')
        msg.add_alternative(render_template('device_email.html',when=when,device=device,browser=browser),subtype='html')
    else:
        expiry="۵" if mode=="security" else "۱۰"
        msg.set_content(f"چک‌یار تیسا • {purpose}\nکد یک‌بارمصرف: {code}\nاعتبار: {expiry} دقیقه. کد را در اختیار کسی نگذارید. اگر درخواست نداده‌اید، پیام را نادیده بگیرید.")
        msg.add_alternative(render_template('security_email.html', purpose=purpose, code=code,expiry=expiry), subtype='html')
    if mode=='device' and queue_uid:
        try:return mailing.notify(queue_uid,msg)
        except Exception:app.logger.warning('Device queue unavailable; using direct delivery')
    mailing.deliver(msg)


def password(f):
    pw = f.get("password", "")
    if not 12 <= len(pw) <= 256 or pw != f.get("confirm"):
        raise ValueError("دو رمز یکسان و بین ۱۲ تا ۲۵۶ نویسه وارد کنید.")
    return hashpw(pw)


def emailof(v):
    try:
        return validate_email(
            v.strip(), check_deliverability=False, allow_smtputf8=False
        ).normalized.lower()
    except EmailNotValidError:
        raise ValueError("ایمیل معتبر وارد کنید.")


def existing_account():
    session.pop('pending',None)
    flash('این ایمیل قبلاً ثبت شده است. وارد شوید یا رمز عبور را بازیابی کنید.')
    return redirect('/login')


# Local challenge, bound to the CSRF session and exact form. No answer in cookies.
from functools import lru_cache as memo422
@memo422(maxsize=270)
def glyph422(n,size,color):
    from PIL import ImageDraw,ImageFont
    layer=Image.new('RGBA',(90,90))
    font=ImageFont.truetype(str(root/'static/Vazirmatn-Bold.ttf'),size)
    ImageDraw.Draw(layer).text((45,45),n,font=font,anchor='mm',fill=color)
    return layer

def cap_png(digits):
    from PIL import ImageDraw,ImageFont
    import base64,math
    rand=secrets.SystemRandom();im=Image.new('RGB',(300,96),'#f6f3ec');d=ImageDraw.Draw(im)
    for _ in range(7):
        y=rand.randrange(96);wave=rand.uniform(18,55)
        d.line([(x,y+14*math.sin(x/wave)) for x in range(300)],fill=rand.choice(['#ddd2bb','#d3d8df','#e3d7bf']),width=2)
    for i,n in enumerate(digits):
        layer=glyph422(n,rand.randint(61,69),rand.choice(['#20252e','#604418','#173d43']))
        layer=layer.rotate(rand.randint(-16,16),resample=Image.Resampling.BICUBIC)
        im.paste(layer,(i*54-3+rand.randint(-4,4),rand.randint(3,10)),layer)
    d.line([(x,rand.uniform(-1,1)+49+15*math.sin(x/44)) for x in range(300)],fill='#aa8b55',width=2)
    buf=io.BytesIO();im.quantize(64,method=Image.Quantize.FASTOCTREE).save(buf,'PNG',compress_level=3);return 'data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()

def cap_key(mode,nonce):
    return sign(f"captcha-v1:{session['csrf']}:{mode}:{nonce}".encode())

def cap_issue(mode):
    rate('cap-image:'+request.headers.get('X-Real-IP',request.remote_addr or ''),40,300)
    nonce=str(int(time.time()))+'-'+secrets.token_hex(16)
    answer=f'{secrets.randbelow(100000):05d}'
    proof=sign((cap_key(mode,nonce)+':'+answer).encode())
    packet=nonce+'.'+proof
    return dict(ticket=packet+'.'+cap_key(mode,packet),picture=cap_png(answer))

app.jinja_env.globals['cap_issue']=cap_issue

@app.post('/auth/challenge')
def cap_refresh():
    mode=request.form.get('mode')
    if mode not in ('login','signup','forgot') or g.u:abort(400)
    return jsonify(cap_issue(mode))

def cap_error(mode,f):
    ticket=f.get('ticket','')
    invalid='کد امنیتی معتبر نیست. کد تصویر جدید را وارد کنید.'
    if not re.fullmatch(r'[0-9]{10}-[a-f0-9]{32}\.[a-f0-9]{64}\.[a-f0-9]{64}',ticket):return invalid
    nonce,proof,mac=ticket.split('.')
    if not hmac.compare_digest(mac,cap_key(mode,nonce+'.'+proof)):return invalid
    if not 0<=int(time.time())-int(nonce[:10])<300:return 'زمان کد تمام شد. کد تصویر جدید را بنویسید.'
    if quota('cap-used:'+mac,1,310):return invalid
    answer=norm(f.get('captcha',''))
    if not re.fullmatch('[0-9]{5}',answer) or not hmac.compare_digest(proof,sign((cap_key(mode,nonce)+':'+answer).encode())):
        return 'کد امنیتی درست نبود. کد تصویر جدید را وارد کنید.'


@app.route("/<any(login,signup,forgot,verify):mode>", methods=["GET", "POST"])
def auth(mode):
    if mode not in ["login", "signup", "forgot", "verify"]:
        abort(404)
    session.pop("signedout",None)
    if g.u:
        return redirect("/")
    if mode == "verify" and "pending" not in session:
        return redirect("/signup")
    if request.method == "GET":
        return render_template("auth.html", mode=mode, wait=max(0, session.get('mail_until',0)-int(time.time())))
    f = request.form
    rate("ip" + request.headers.get("X-Real-IP", request.remote_addr or ""), 40, 600)
    if mode!='verify':
        error=cap_error(mode,f)
        if error:
            flash(error)
            return render_template('auth.html',mode=mode,old_email=f.get('email','')[:254],wait=0)
    if mode == "verify":
        email, purpose = session["pending"]
        # Compute the password hash outside the write transaction, only for a matching code.
        submitted=sign((email+purpose+norm(f.get('code',''))).encode())
        with db() as c:
            x=one(c,'select token from codes where email=? and purpose=? and expires>? and tries<5',email,purpose,time.time())
        pw=password(f) if x and hmac.compare_digest(x[0],submitted) else None
        valid = False
        with db() as c:
            c.execute("begin immediate")
            x = one(
                c, "select * from codes where email=? and purpose=?", email, purpose
            )
            if x and x["expires"] > time.time() and x["tries"] < 5:
                if pw and hmac.compare_digest(x["token"],submitted):
                    if purpose == "signup":
                        new_id = ident()
                        c.execute(
                            "insert or ignore into users(id,email,pw) values(?,?,?)",
                            (new_id, email, pw),
                        )
                    else:
                        c.execute(
                            "update users set pw=?,ver=ver+1,pair=null where email=?",
                            (pw, email),
                        )
                    valid = c.execute("select changes()").fetchone()[0]
                    if valid and purpose == "signup":
                        c.execute("insert into onboarding values(?)", (new_id,))
                        mailing.enqueue(c,new_id,"email")
                    c.execute("delete from codes where email=?", (email,))
                else:
                    c.execute(
                        "update codes set tries=tries+1 where email=? and purpose=?",
                        (email, purpose),
                    )
        if not valid and purpose == 'signup':
            with db() as c:
                if one(c,'select 1 from users where email=?',email):
                    return existing_account()
        if not valid:
            flash("کد اشتباه یا منقضی است؛ در صورت نیاز کد تازه بگیرید.")
            return redirect("/verify")
        if purpose=="signup":studio.stat("تأیید ایمیل");studio.track("member",new_id)
        session.clear()
        flash("رمز ثبت شد. اکنون وارد شوید.")
        return redirect("/login")
    email = emailof(f.get("email", ""))
    with db() as c:
        u = one(c, "select * from users where email=?", email)
    if mode == "login":
        rate("login" + email, 12, 600)
        if u and u["pw"] and checkpw(u["pw"], f.get("password", "")):
            return login(u)
        raise ValueError("ایمیل یا رمز عبور درست نیست.")
    if mode == 'signup' and u:
        return existing_account()
    gap=quota('mail-gap:'+mode+':'+email,1,120)
    if gap:
        session.update(pending=[email,mode],mail_until=int(time.time())+gap)
        flash('برای ارسال مجدد تا پایان شمارش صبر کنید.')
        return render_template('auth.html',mode='verify',wait=gap),429,{'Retry-After':str(gap)}
    rate("otp" + email, 4, 900)
    rate('mail-ip:'+request.headers.get('X-Real-IP',request.remote_addr or ''),12,900)
    session['mail_until']=int(time.time())+120
    session["pending"] = [email, mode]
    if bool(u) == (mode == "forgot"):
        code = f"{secrets.randbelow(1000000):06d}"
        with db() as c:
            c.execute("delete from codes where expires<=?",(int(time.time()),))
            c.execute(
                "insert or replace into codes values(?,?,?,?,0)",
                (
                    email,
                    mode,
                    sign((email + mode + code).encode()),
                    int(time.time()) + 600,
                ),
            )
        try:
            sendmail(email, code, mode)
        except Exception:
            raise ValueError("ارسال ایمیل انجام نشد؛ تنظیمات SMTP را بررسی کنید.")
    if mode=="signup":studio.stat("شروع ثبت‌نام")
    return redirect("/verify")


# Google OIDC: encrypted staged/live configuration, shared between workers.
from cryptography.fernet import Fernet, InvalidToken
import base64
from functools import lru_cache
vault420=Fernet(base64.urlsafe_b64encode(hmac.digest(secret,b'tisa/google/credentials/v1','sha256')))
console420='/studio?view=google'

def domain420():
    return bool(re.fullmatch(r'https://(?:[a-zA-Z0-9-]+\.)+[A-Za-z]{2,63}',base))

def config420(c,slot='live'):
    row=c.execute('select * from oidc where slot=?',(slot,)).fetchone()
    if row:
        try:
            payload=json.loads(vault420.decrypt(row['sealed']))
            if payload[0]!=slot:raise InvalidToken()
            return payload[1],payload[2],row['rev'],row['tested'],row['enabled']
        except (InvalidToken,ValueError):return '','','locked',0,0
    if slot=='live' and env('GOOGLE_ID') and env('GOOGLE_SECRET'):
        a,b=env('GOOGLE_ID'),env('GOOGLE_SECRET')
        return a,b,sign((a+':'+b).encode()),0,1
    return '','','',0,0

def save420(c,slot,a,b,tested=0,enabled=0):
    blob=vault420.encrypt(json.dumps([slot,a,b]).encode())
    c.execute('insert or replace into oidc values(?,?,?,?,?)',(slot,blob,token(),tested,enabled))

def google_ready():
    if not domain420() or showcase.active():return False
    try:
        with studio.conn() as c:return bool(config420(c)[4])
    except sqlite3.Error:return False

def admin420(c,login,f,post):
    from werkzeug.security import check_password_hash
    active=config420(c);draft=config420(c,'draft');t=int(time.time())
    def back(msg):
        session['google_note']=msg
        return redirect(console420)
    if post:
        rate('google-admin:'+login,12,600)
        op=f.get('op')
        if not domain420():return back('ابتدا دامنه و HTTPS را در سرور تنظیم کنید.')
        if f.get('rev')!=active[2]+':'+draft[2]:return back('تنظیمات تغییر کرده است. دوباره بررسی کنید.')
        if op=='probe' and draft[0]:
            c.commit()
            return begin420(draft,'probe',session['studio'])
        if op not in ('stage','publish','pause','discard'):abort(400)
        row=c.execute("select pw from staff where role='admin' and login=?",(login,)).fetchone()
        if not row or not check_password_hash(row[0],f.get('adminpw','')[:160]):return back('رمز مدیر درست نیست.')
        if op=='stage':
            a=f.get('client','').strip();b=f.get('secret','').strip()
            if not re.fullmatch(r'[0-9]+-[a-zA-Z0-9_-]{5,160}\.apps\.googleusercontent\.com',a) or not re.fullmatch(r'[A-Za-z0-9_.~-]{16,256}',b):return back('قالب شناسه یا کلید درست نیست. مقادیر Web application را دوباره وارد کنید.')
            save420(c,'draft',a,b);msg='پیش‌نویس ذخیره شد. اکنون با گوگل آزمایش کنید.'
        elif op=='discard':
            c.execute("delete from oidc where slot='draft'");msg='پیش‌نویس حذف شد.'
        elif op=='publish':
            if not draft[0] or not 0<=t-draft[3]<1800:return back('ابتدا آزمایش را با موفقیت انجام دهید. اعتبار نتیجه ۳۰ دقیقه است.')
            save420(c,'live',draft[0],draft[1],draft[3],1)
            c.execute("delete from oidc where slot='draft'");msg='ورود با گوگل فعال شد.'
        else:
            if not active[0]:return back('تنظیم فعالی وجود ندارد.')
            save420(c,'live',active[0],active[1]);save420(c,'draft',active[0],active[1]);msg='ورود متوقف شد. برای فعال‌سازی دوباره، اتصال را آزمایش کنید.'
        c.execute('insert into log values(?,?,?)',(t,login,'OAuth: '+op));return back(msg)
    with db() as d:
        total,linked,only=d.execute('select count(*),count(sub),count(case when sub is not null and pw is null then 1 end) from users').fetchone()
    totals=dict(c.execute('select name,sum(n) from totals group by name'))
    def mask(x):return x[:6]+'…'+x.split('.')[0][-4:] if x else '—'
    return dict(valid=domain420(),url=base,active=bool(active[4]),aid=mask(active[0]),did=mask(draft[0]),draft=bool(draft[0]),locked='locked' in (active[2],draft[2]),rev=active[2]+':'+draft[2],passed=t-draft[3]<1800,when=studio.date(draft[3]) if draft[3] else '',note=session.pop('google_note',''),counts=[('حساب متصل',linked),('بدون رمز مستقل',only),('عضویت گوگل',totals.get('عضویت گوگل',0)),('عضویت ایمیلی',totals.get('تأیید ایمیل',0)),('ورود موفق گوگل',totals.get('ورود موفق گوگل',0)),('خطای اتصال',totals.get('خطای اتصال گوگل',0))],percent=round(100*linked/total,1) if total else 0)

app.config['GOOGLE_ADMIN']=admin420

@lru_cache(maxsize=4)
def provider420(a,b,bucket):
    return OAuth(app).register('google',client_id=a,client_secret=b,
        authorize_url='https://accounts.google.com/o/oauth2/v2/auth',access_token_url='https://oauth2.googleapis.com/token',
        jwks_uri='https://www.googleapis.com/oauth2/v3/certs',issuer='https://accounts.google.com',id_token_signing_alg_values_supported=['RS256'],
        client_kwargs={'scope':'openid email','code_challenge_method':'S256','default_timeout':8,'token_endpoint_auth_method':'client_secret_post'})

def provider(cfg):return provider420(cfg[0],cfg[1],int(time.time())//3600)

def stop420(kind,msg):
    if kind=='probe':session['google_note']=msg;return redirect(console420)
    flash(msg);return redirect('/settings#google' if g.u else '/login')

def begin420(cfg,kind,owner=''):
    if not domain420() or not cfg[0] or (kind!='probe' and not cfg[4]):return stop420(kind,'ورود با گوگل در دسترس نیست.')
    for k in list(session):
        if k.startswith('_state_google_'):session.pop(k)
    state=token();session['gflow']=[kind,owner,cfg[2],state,int(time.time())]
    try:return provider(cfg).authorize_redirect(base+'/google/callback',state=state,prompt='select_account')
    except Exception:
        session.pop('gflow',None);return stop420(kind,'شروع ارتباط ممکن نشد. اتصال و تنظیمات گوگل را بررسی کنید.')

@app.get('/google/start')
def oauth():
    if g.u:return redirect('/settings#google')
    rate('google-start:'+studio.ip(),30,300)
    with studio.conn() as c:cfg=config420(c)
    return begin420(cfg,'login')

def notice420(u,msg):
    audit(u['id'],msg)
    try:sendmail(u['email'],msg,'identity')
    except Exception:audit(u['id'],'ارسال هشدار امنیتی ناموفق بود')

@app.post('/google/manage')
def manage420():
    f=request.form;u=g.u;op=f.get('google_op');uid=u['id']
    if op not in ('link','unlink','create'):abort(400)
    rate('manage-google:'+uid,8,600)
    if op=='link':
        if u['sub'] or not u['pw']:abort(409)
        if not checkpw(u['pw'],f.get('proof','')):raise ValueError('رمز فعلی تیسا درست نیست.')
        if prefs(uid)['otp']:otp_check(u,'confirm')
        with studio.conn() as c:cfg=config420(c)
        return begin420(cfg,'link',session['sid'])
    if not u['sub']:abort(409)
    if op=='create':
        if u['pw']:abort(409)
        pw=password(f);otp_check(u,'confirm');msg='رمز مستقل برای حساب شما ساخته شد'
    else:
        if not u['pw'] or not checkpw(u['pw'],f.get('proof','')):raise ValueError('برای قطع اتصال، رمز فعلی معتبر لازم است.')
        if prefs(uid)['otp']:otp_check(u,'confirm')
        msg='اتصال حساب گوگل قطع شد'
    with db() as d:
        field='pw=?' if op=='create' else 'sub=null'
        args=([pw] if op=='create' else [])+[uid,u['ver'],u['sub']]
        if not d.execute('update users set '+field+',ver=ver+1,pair=null where id=? and ver=? and sub=?',args).rowcount:abort(409)
        d.execute('delete from codes where email=?',(u['email'],));d.execute('delete from sessions where uid=?',(uid,))
    notice420(u,msg);session.clear();flash(msg+'؛ دوباره وارد شوید.');return redirect('/login')

@app.get('/google/callback')
def callback():
    flow=session.pop('gflow',None)
    if not flow:return stop420('login','درخواست ورود پیدا نشد. از همین مرورگر دوباره اقدام کنید.')
    kind,owner,rev,state,t=flow
    if request.args.get('state')!=state or not 0<=time.time()-t<300 or quota('gstate:'+state,1,330):return stop420(kind,'مهلت یا اعتبار درخواست پایان یافته است.')
    if kind=='link' and (not g.u or session.get('sid')!=owner):abort(403)
    if kind=='login' and g.u:abort(409)
    slot='draft' if kind=='probe' else 'live'
    with studio.conn() as c:cfg=config420(c,slot)
    if cfg[2]!=rev or not domain420():return stop420(kind,'تنظیمات تغییر کرده است. دوباره تلاش کنید.')
    if request.args.get('error')=='access_denied':return stop420(kind,'انتخاب حساب گوگل لغو شد.')
    try:
        if not request.args.get('code'):raise ValueError()
        info=provider(cfg).authorize_access_token()['userinfo']
        email=emailof(info['email']);sub=info['sub']
        if info.get('email_verified') is not True or not isinstance(sub,str) or not 0<len(sub)<=255:raise ValueError()
    except Exception as exc:
        if kind!='probe':studio.stat('خطای اتصال گوگل')
        return stop420(kind,'شناسه یا کلید گوگل پذیرفته نشد.' if kind=='probe' and getattr(exc,'error','')=='invalid_client' else 'تأیید گوگل انجام نشد. دوباره تلاش کنید یا با ایمیل وارد شوید.')
    with studio.conn() as c:
        if config420(c,slot)[2]!=rev:abort(409)
        if kind=='probe':
            if session.get('studio')!=owner or not c.execute("select 1 from sessions join staff using(login) where id=? and expires>? and role='admin'",(studio.sign(owner),studio.utc())).fetchone():abort(403)
            if not c.execute("update oidc set tested=? where slot='draft' and rev=?",(studio.utc(),rev)).rowcount:abort(409)
            return stop420(kind,'آزمایش واقعی موفق بود؛ حساب کاربری ساخته نشد. برای انتشار، فعال‌سازی را تأیید کنید.')
    created=False
    with db() as c:
        c.execute('begin immediate');u=one(c,'select * from users where sub=?',sub)
        if kind=='link':
            if u or email!=g.u['email']:raise ValueError('حساب گوگل باید آزاد و متعلق به همین ایمیل باشد.')
            if not c.execute('update users set sub=? where id=? and ver=? and sub is null and exists(select 1 from sessions where uid=users.id and sid=? and ver=users.ver)',(sub,g.u['id'],g.u['ver'],owner)).rowcount:abort(409)
        elif not u:
            if one(c,'select id from users where email=?',email):raise ValueError('این ایمیل حساب دارد. ابتدا با رمز وارد شوید و در تنظیمات، گوگل را متصل کنید.')
            c.execute('insert into users(id,email,sub) values(?,?,?)',(ident(),email,sub))
            u=one(c,'select * from users where sub=?',sub);c.execute('insert into onboarding values(?)',(u['id'],));mailing.enqueue(c,u['id'],'google');created=True
        elif email!=u['email']:raise ValueError('ایمیل گوگل با ایمیل ثبت‌شده متفاوت است. از روش ورود دیگر استفاده کنید.')
    if kind=='link':
        notice420(g.u,'حساب گوگل متصل شد');flash('حساب گوگل متصل شد.');return redirect('/settings#google')
    if created:
        audit(u['id'],'حساب گوگل متصل شد');studio.stat('عضویت گوگل');studio.track('member',u['id'])
    return login(u,via_google=True)

app.jinja_env.globals['google_ready']=google_ready

@app.post("/logout")
def logout():
    with db() as c:
        c.execute("delete from sessions where sid=?", (session.get("sid"),))
    audit(g.u["id"],"خروج از دستگاه")
    session.clear()
    return redirect("/login")


def ajax():
    return request.headers.get("X-Tisa") == "1"


labels = dict(
    zip(statuses, ["در انتظار وصول", "وصول‌شده", "برگشت‌خورده", "باطل‌شده", "واگذارشده"])
)
months = "فروردین اردیبهشت خرداد تیر مرداد شهریور مهر آبان آذر دی بهمن اسفند".split()


def pretty(d, year=False):
    y, m, n = d.split("/")
    return fa(str(int(n)) + " " + months[int(m) - 1] + (" " + y if year else ""))


app.jinja_env.globals.update(
    labels=labels,
    pretty=pretty,
    ident=ident,
    weekday=lambda: [
        "دوشنبه",
        "سه‌شنبه",
        "چهارشنبه",
        "پنجشنبه",
        "جمعه",
        "شنبه",
        "یکشنبه",
    ][now().weekday()],
)


@app.get("/")
def index():
    uid = g.u["id"]
    page = request.args.get("page", "ledger" if request.args else "home")
    f = {
        k: v
        for k, v in request.args.items()
        if k
        in "kind status q time num sayad person project bank recipient start end id sort star".split()
        and v
    }
    if page == "home":
        with db() as c:
            show_tour = bool(one(c, "select 1 from onboarding where uid=?", uid))
        with db(uid) as c:
            c.execute("begin")
            start,end = today(),jal(now()+jd.timedelta(days=7))
            stats = totals_query(c,"select kind,status,count(*),exact_sum(amount) from checks group by kind,status")
            late = one(c,"select count(*) from checks where status=? and due<?",statuses[0],start)[0]
            soon = one(c,"select count(*) from checks where status=? and due between ? and ?",statuses[0],start,end)[0]
            recent = c.execute(
                "select id,kind,person,project,num,sayad,status,due,amount from checks order by rowid desc limit 6"
            ).fetchall()
            near = c.execute(
                "select id,person,due,amount from checks where status=? and due between ? and ? order by due,rowid desc limit 6",
                (statuses[0], start,end),
            ).fetchall()
        return render_template(
            "index.html",
            page=page,
            show_tour=show_tour, recent=recent,
            near=near,
            total=sum(x[2] for x in stats), late=late, soon=soon,
            counts=[sum(x[2] for x in stats if x[1]==v) for v in statuses],
            amounts=[sum(int(x[3]) for x in stats if x[0]==v) for v in kinds],
        )
    if page in ["people", "projects"]:
        key = "person" if page == "people" else "project"
        groups = directory(uid,key)
        return render_template("directory.html", page=page, groups=groups, key=key)
    if page not in ("ledger", "reports"):
        abort(404)
    g.filters313=[]
    rs,count,totals,n,pages = rows(uid,f,request.args.get("n",1,type=int),filter_names=g.filters313)
    return render_template(
        "ledger.html",
        page=page,
        rs=rs,
        f=f,
        totals=totals, count=count, n=n, pages=pages,
    )


@app.route("/check/<cid>/status", methods=["GET", "POST"])
def quick(cid):
    r = dict(find(cid))
    if request.method == "POST":
        f = request.form
        if (
            f.get("status") == r["status"]
            and f.get("recipient", "").strip() == r["recipient"]
        ):
            raise ValueError("وضعیت جدید یا گیرنده دیگری را انتخاب کنید.")
        for k in ["status", "recipient", "reason", "changed", "rev"]:
            r[k] = f.get(k, "")
        for period in r["alerts"].split(","):
            r["a" + period] = "1"
        save(g.u["id"], r, cid)
        audit(g.u["id"],"تغییر وضعیت",cid)
        return {"id": cid} if ajax() else redirect("/check/" + cid)
    return render_template("status.html", r=r)


@app.get("/check/<cid>/remove")
def remove(cid):
    return render_template("remove.html", r=find(cid))


def find(cid):
    r = get(g.u["id"], cid)
    if not r:
        abort(404)
    return r


@app.route("/check/new", defaults={"cid": None}, methods=["GET", "POST"])
@app.route("/check/<cid>/edit", methods=["GET", "POST"])
def edit(cid):
    r = dict(find(cid)) if cid else {}
    if not cid and request.args.get('clone'):
        r=dict(find(request.args['clone']))
        r.update(id='',num='',sayad='',pic=None,rev='',recipient='',status=statuses[0])
    if request.method == "POST":
        file = request.files.get("image")
        uid=g.u['id'];warn=[];pic=file.read() if file else None
        prepared=photo(pic) if file else None
        extras=[photo(x.read()) for x in request.files.getlist('extra') if x]
        with db(uid) as con:
            con.execute('begin immediate')
            saved=save(uid,request.form,cid,pic,prepared_extra=extras,drop=request.form.getlist('drop'),conn=con,warnings=warn,prepared=prepared)
            verify_review(uid,warn,request.form.get('ack'),dict(data={k:v for k,v in request.form.items() if k!='ack'},pic=digest(pic or b''),extras=list(map(digest,extras))))
            if cid:clean(con)
        if not cid and not showcase.active():studio.stat('اولین ثبت تکی وب',uid);studio.track('first',uid)
        audit(g.u['id'],'ویرایش چک' if cid else 'ثبت چک',saved)
        return {"id": saved} if ajax() else redirect("/check/" + saved)
    with db(g.u["id"]) as c:
        suggestions = {
            key: [
                x[0]
                for x in c.execute(
                    "select distinct "
                    + key
                    + " from checks where "
                    + key
                    + "!='' order by 1"
                )
            ]
            for key in ["person", "project", "bank"]
        }
    return render_template("edit.html", r=r, cid=cid, suggestions=suggestions)


@app.get("/check/<cid>")
def detail(cid):
    r=find(cid)
    with db(g.u['id']) as c:
        parent=parent_of(c,cid);follow=one(c,'select * from follow where cid=?',cid)
        parts=c.execute('select * from parts where cid=? order by rowid',(cid,)).fetchall()
    return render_template('detail.html',parts=parts,r=r,trails=change_trails(g.u['id'],[r]),parent=parent,follow=follow,when=follow_time(follow))


@app.post("/delete/<cid>")
def delete(cid):
    if not to_trash(g.u['id'],cid,request.form.get('rev')):abort(409)
    audit(g.u['id'],'انتقال به زباله‌دان',cid)
    return {"ok": True} if ajax() else redirect("/")


@app.get("/photo/<cid>")
def image(cid):
    dl = "download" in request.args
    with db(g.u["id"]) as c:
        r = one(
            c,
            "select "
            + ("original" if dl else "coalesce(preview,original)")
            + " from pics join checks on hash=pic where id=?",
            cid,
        )
        if request.args.get('extra'):
            r=one(c,'select '+('original' if dl else 'coalesce(preview,original)')+' from pics p join files f on f.hash=p.hash join checks on id=f.cid where f.cid=? and f.hash=?',cid,request.args['extra'])
    if not r:
        abort(404)
    ext = Image.open(io.BytesIO(r[0])).format.lower() if dl else "webp"
    return send_file(
        io.BytesIO(r[0]),
        mimetype="image/" + ext,
        download_name="check." + ext,
        as_attachment=dl,
    )


@app.route('/invoice/pdf',methods=['GET','POST'])
def bill():
    uid=g.u['id']
    if request.method=='POST':
        items=request.form.getlist('selected')
        if not 1<=len(items)<=500:abort(400)
        selected={}
        for pair in items:
            if not re.fullmatch('[a-f0-9]{32}:[a-f0-9]{32}',pair):abort(400)
            cid,rev=pair.split(':')
            if cid in selected and selected[cid]!=rev:abort(409)
            selected[cid]=rev
        with db(uid) as c:
            found={r['id']:r for r in c.execute('select * from checks where id in ('+','.join('?'*len(selected))+')',tuple(selected))}
        if any(k not in found or found[k]['rev']!=v for k,v in selected.items()):
            return 'یک یا چند چک تغییر کرده یا در دسترس نیست؛ فهرست را تازه و دوباره انتخاب کنید.',409
        records=[found[k] for k in selected]
    else:records=rows(uid,request.args)
    return send_file(
        io.BytesIO(pdf(records,uid,changes=request.values.get('changes',''))),
        download_name="Tisa.pdf",
        as_attachment="download" in request.args,
        mimetype="application/pdf",
    )


@app.post("/tour/done")
def tour_done():
    with db() as c:
        c.execute("delete from onboarding where uid=?", (g.u["id"],))
    return {"done": True}


_identity = (0, None)
def bot_name():
    if showcase.active():return None
    global _identity
    if _identity[0] > time.monotonic():
        return _identity[1]
    import requests
    if not env("BOT_TOKEN"):
        return None
    try:
        r = requests.post("https://api.telegram.org/bot" + env("BOT_TOKEN") + "/getMe",
                          timeout=(2, 3), allow_redirects=False)
        info = r.json()["result"]
        if r.ok and info.get("is_bot") and re.fullmatch(r"[A-Za-z0-9_]{5,32}", info["username"]):
            _identity = (time.monotonic()+120, info["username"])
            return info["username"]
    except (requests.RequestException, KeyError, ValueError, TypeError, AttributeError):
        pass
    _identity = (time.monotonic()+30, None)
    return None


@app.get('/help')
def help_center():
    return render_template('help.html', page='help')


@app.post('/delivery')
def delivery():
    with db() as c:
        c.execute('delete from mute_zip where uid=?' if 'send' in request.form else 'insert or ignore into mute_zip values(?)',(g.u['id'],))
    flash('تنظیم ارسال نسخه‌های پشتیبان ذخیره شد.')
    return redirect('/settings#delivery')


@app.route("/settings", methods=["GET", "POST"])
def settings():
    uid = g.u["id"]
    f = request.form
    if request.method == "POST":
        if f.get("schedule") not in schedules:
            abort(400)
        with db() as c:
            c.execute(
                "update users set name=?,schedule=?,alerts=? where id=?",
                (
                    f.get("name", "").strip()[:80],
                    f["schedule"],
                    int("alerts" in f),
                    uid,
                ),
            )

        flash("تنظیمات ذخیره شد.")
        return redirect("/settings")
    files = [
        (
            p.name,
            jal(
                datetime.fromtimestamp(
                    int(p.stem.split("-")[-1]) / 1e9, ZoneInfo("Asia/Tehran")
                )
            )
            + datetime.fromtimestamp(
                int(p.stem.split("-")[-1]) / 1e9, ZoneInfo("Asia/Tehran")
            ).strftime(" %H:%M:%S"),
            round(p.stat().st_size / 1024, 1),
        )
        for p in archives(uid)
    ]
    code = session.pop("tg_code", "")
    if g.u["chat"] or not g.u["pair"] or g.u["expiry"] <= time.time() or digest(code.encode()) != g.u["pair"]:
        code = ""
    with db() as c:events=c.execute('select * from events where uid=? order by rowid desc limit 10',(uid,)).fetchall()
    with db() as c:
        times={r['action']:r['ts'] for r in c.execute("select action,ts from events where uid=? and action in ('ورود با گوگل','حساب گوگل متصل شد') order by rowid",(uid,))}
    return render_template("settings.html",times=times,otp_on=prefs(uid)['otp'],events=events, files=files, zip_enabled=zip_enabled(uid), page="settings", handle=bot_name(), code=code, daily=daily_pref(uid))


@app.post('/daily')
def daily_settings():
    f=request.form
    configure_daily(g.u['id'],g.u['chat'],f.get('hour',''),'enabled' in f,'archive' in f)
    flash('برنامه روزانه تلگرام ذخیره شد.')
    return redirect('/settings#daily')


@app.post("/password")
def change():
    if not g.u["pw"] or not checkpw(g.u["pw"], request.form.get("current", "")):
        raise ValueError("رمز فعلی صحیح نیست.")
    pw = password(request.form)
    with db() as c:
        result=c.execute(
            "update users set pw=?,ver=ver+1,pair=null where id=? and ver=?",
            (pw, g.u["id"], g.u["ver"]),
        )
        if not result.rowcount:abort(409)
        c.execute("delete from codes where email=?", (g.u["email"],))
    audit(g.u['id'],'تغییر رمز')
    session.clear()
    return redirect("/login")


@app.post("/pair")
def pair():
    if not env("BOT_TOKEN"):
        abort(404)
    key = secrets.token_urlsafe(18)
    with db() as c:
        c.execute(
            "update users set pair=?,expiry=? where id=? and chat is null",
            (digest(key.encode()), int(time.time()) + 300, g.u["id"]),
        )
    session["tg_code"] = key
    audit(g.u["id"],"صدور کد اتصال تلگرام")
    return redirect("/settings#telegram")


@app.post("/unlink")
def unlink():
    with db() as c:
        c.execute(
            "update users set chat=null,pair=null,mode=null where id=?", (g.u["id"],)
        )
    return redirect("/settings")


@app.post("/backup")
def make():
    archive=backup(g.u["id"])
    audit(g.u["id"],"ساخت پشتیبان")
    return send_file(export_zip(g.u["id"],archive),download_name=archive.name, as_attachment=True)


@app.get("/archive/<name>")
def download(name):
    if (
        not re.fullmatch(g.u["id"] + r"-[0-9]+\.zip", name)
        or not (home / name).is_file()
    ):
        abort(404)
    audit(g.u["id"],"دانلود پشتیبان")
    return send_file(export_zip(g.u["id"],home/name),download_name=name, as_attachment=True)


@app.post("/restore")
def recover():
    if "file" not in request.files or not request.form.get("agree"):
        abort(400)
    require_identity()
    restore(g.u["id"], request.files["file"].stream, protect=True)
    audit(g.u["id"],"بازگردانی دفتر")
    flash("اطلاعات چک‌ها بازیابی شد.")
    return redirect("/settings")


def attached(cid):
    with db(g.u['id']) as c:return [x[0] for x in c.execute('select hash from files where cid=?',(cid,))]


def saved_filters():
    if hasattr(g,"filters313"):return g.filters313
    with db(g.u['id']) as c:return list(c.execute('select * from filters order by name'))


def starred(cid):
    with db(g.u['id']) as c:return bool(one(c,'select 1 from stars where cid=?',cid))


@app.context_processor
def security_context():
    return dict(attached=attached,starred=starred,saved_filters=saved_filters,idle=g.u['idle_minutes'] if getattr(g,'u',None) else 0)


@app.route('/bin',methods=['GET','POST'])
def trash():
    uid=g.u['id']
    if request.method=='POST':
        cid=request.form['cid']
        if request.form.get('purge'):
            require_identity()
            with db(uid) as c:sweep(c,cid)
            audit(uid,'حذف دائمی',cid)
        else:
            undo(uid,cid);audit(uid,'بازیابی چک',cid)
        flash('عملیات انجام شد.');return redirect('/bin')
    with db(uid) as c:
        sweep(c);data=[(json.loads(x['payload'])['row'],30-(int(time.time())-x['ts'])//86400) for x in c.execute('select * from trash order by ts desc')]
    return render_template('bin.html',page='trash',data=data)


@app.post('/mark/<cid>')
def mark(cid):
    find(cid)
    with db(g.u['id']) as c:
        if request.form.get('on')=='1':c.execute('insert or ignore into stars values(?)',(cid,))
        else:c.execute('delete from stars where cid=?',(cid,))
    return {'ok':True}


@app.post('/filters')
def filters():
    from urllib.parse import urlencode
    name=request.form.get('label','').strip()[:48]
    if not name:abort(400)
    value=urlencode({k:v[:160] for k,v in request.form.items() if k in 'q time kind status num sayad person recipient bank project sort star start end'.split() and v})
    with db(g.u['id']) as c:
        if request.form.get('remove'):c.execute('delete from filters where name=?',(name,))
        else:c.execute('insert or replace into filters values(?,?)',(name,value))
    return {'ok':True}


@app.get('/alerts')
def notifications():
    return render_template('alerts.html',page='alerts',cfg=follow_config(g.u['id']),scheduled=follow_list(g.u['id']),active_alerts=reminders(g.u['id']))


columns=dict(num='شماره چک',sayad='شناسه صیادی',person='طرف حساب',amount='مبلغ (ریال)',issued='صدور',due='سررسید',kind='نوع',owner='مالک',medium='قالب',phone='موبایل',project='پروژه',status='وضعیت',recipient='گیرنده',note='توضیحات',bank='نام بانک')


@app.get('/excel')
def excel():
    from openpyxl import Workbook
    from openpyxl.styles import Font,PatternFill,Alignment
    from openpyxl.utils import get_column_letter
    wb=Workbook();ws=wb.active;ws.title='نمونه غیرمالی تیسا' if showcase.active() else 'چک‌یار تیسا';ws.sheet_view.rightToLeft=True;ws.freeze_panes='A2'
    for i,label in enumerate(columns.values(),1):
        cell=ws.cell(1,i,label);cell.font=Font(name='Vazirmatn',bold=True,color='FFD78A');cell.fill=PatternFill('solid',fgColor='191A1E');ws.column_dimensions[get_column_letter(i)].width=24
    ws.row_dimensions[1].height=32
    for j,r in enumerate([] if 'template' in request.args else rows(g.u['id'],request.args),2):
        for i,key in enumerate(columns,1):
            cell=ws.cell(j,i);v=r[key];cell.font=Font(name='Vazirmatn');cell.alignment=Alignment(horizontal='right')
            if key=='amount' and v<10**15:cell.value=v;cell.number_format='#,##0'
            else:cell.value=str(labels.get(v,v) if key=='status' else v);cell.data_type='s';cell.number_format='@'
    ws.auto_filter.ref=ws.dimensions;out=io.BytesIO();wb.save(out);out.seek(0);audit(g.u['id'],'دریافت اکسل')
    return send_file(out,as_attachment=True,download_name='Tisa-SAMPLE.xlsx' if showcase.active() else 'Tisa.xlsx')


def read_sheet(file):
    from openpyxl import load_workbook
    with zipfile.ZipFile(file) as z:
        if len(z.infolist())>120 or sum(x.file_size for x in z.infolist())>12*1024**2:raise ValueError()
    file.seek(0);book=load_workbook(file,read_only=True,keep_links=False)
    try:
        it=book.active.iter_rows(max_col=len(columns),max_row=502)
        if [x.value for x in next(it)] not in (list(columns.values()),list(columns.values())[:-1]+[None]):raise ValueError()
        records=[]
        for row in it:
            if all(x.value is None for x in row):continue
            if any(x.data_type=='f' for x in row):raise ValueError()
            if row[1].value and not isinstance(row[1].value,str):raise ValueError()
            if isinstance(row[3].value,(int,float)) and row[3].value>=10**15:raise ValueError()
            records.append({k:str(x.value if x.value is not None else '').strip() for k,x in zip(columns,row)})
        return records
    finally:book.close()


@app.route('/batch',methods=['GET','POST'])
def batch():
    uid=g.u['id']
    if request.method=='GET':
        with db(uid) as c:banks=[r[0] for r in c.execute("select distinct bank from checks where bank!='' order by bank limit 150")]
        return render_template('batch.html',page='batch',columns=columns,banks=banks)
    if request.files.get('excel'):
        try:records=read_sheet(request.files['excel'].stream)
        except Exception:raise ValueError('از الگوی تیسا بدون فرمول استفاده کنید. صیادی و اعداد طولانی را متن قرار دهید.')
    else:records=json.loads(request.form.get('items','[]'))
    if showcase.active() and isinstance(records,list) and len(records)>10:raise ValueError('حداکثر ۱۰ ردیف در هر ثبت آزمایشی')
    if not isinstance(records,list) or not 1<=len(records)<=500:raise ValueError('بین یک تا ۵۰۰ چک وارد کنید.')
    key=request.form.get('key','')
    if not re.fullmatch('[a-f0-9]{32}',key):abort(400)
    import tempfile,contextlib
    with contextlib.ExitStack() as stack:
        pictures={};hashes={};prepared_by_hash={};size=0
        for name,upload in request.files.items(multi=True):
            if not upload or name=='excel':continue
            if not re.fullmatch(r'pic[1-9][0-9]{0,2}',name) or request.files.get('excel'):abort(400)
            n=int(name[3:])
            if n>len(records) or n in pictures:abort(400)
            b=upload.read(12582913);size+=len(b)
            if size>72*1024**2:raise ValueError('جمع تصاویر بیشتر از ۷۲ مگابایت است.')
            key323=hashes[name]=digest(b)
            if key323 in prepared_by_hash:
                pictures[n]=prepared_by_hash[key323];del b;continue
            temp=stack.enter_context(tempfile.TemporaryFile())
            try:temp.write(photo(b))
            except ValueError as e:raise ValueError('ردیف '+fa(n)+' • '+str(e))
            pictures[n]=prepared_by_hash[key323]=temp;del b
        c=stack.enter_context(db(uid))
        c.execute('begin immediate')
        if not c.execute('insert or ignore into batches values(?)',(key,)).rowcount:raise ValueError('این فرم قبلاً ثبت شده است.')
        warn=[]
        for i,row in enumerate(records,1):
            if not isinstance(row,dict):abort(400)
            f={k:str(row.get(k,'')) for k in columns};f.update(a7=1,a3=1,a1=1,a0=1)
            for k,v in dict(kind=kinds[0],medium='کاغذی',owner='خودم',status=statuses[0]).items():f[k]=f[k] or v
            f['status']={v:k for k,v in labels.items()}.get(f['status'],f['status'])
            try:
                picture=pictures.get(i)
                if picture:picture.seek(0)
                save(uid,f,conn=c,warnings=warn,prepared=picture.read() if picture else None)
            except ValueError as e:raise ValueError('ردیف '+fa(i)+' • '+str(e))
        verify_review(uid,warn,request.form.get('ack'),dict(rows=records,pics=hashes))
    if not showcase.active():studio.track('first',uid)
    audit(uid,'ثبت گروهی',str(len(records)));return {'ok':True,'count':len(records)}


@app.get('/sw.js')
def sw():return send_file(root/'static/sw.js',mimetype='application/javascript')


@app.route('/push',methods=['GET','POST'])
def push():
    if request.method=='GET':return {'key':push_key()[1]}
    f=request.form;uid=g.u['id'];sid=session['sid']
    with db() as c:
        if f.get('remove'):c.execute('delete from pushes where uid=? and sid=?',(uid,sid))
        else:
            sub=json.loads(f['sub']);endpoint=sub['endpoint'];u=urlsplit(endpoint)
            if not (u.scheme=='https' and u.netloc==u.hostname and (u.hostname in ['fcm.googleapis.com','web.push.apple.com','updates.push.services.mozilla.com'] or u.hostname.endswith('.notify.windows.com')) and len(endpoint)<2048 and sub.get('keys',{}).get('auth') and sub['keys'].get('p256dh')):raise ValueError('سرویس اعلان مرورگر پشتیبانی نمی‌شود.')
            c.execute('insert or replace into pushes values(?,?,?,?)',(endpoint,uid,json.dumps(sub),sid))
    return {'ok':True}

@app.get('/lock')
def lock():
    return logout()

@app.errorhandler(Review)
def review30(err):
    return {'error':str(err),'review':err.key},422

@app.route('/branding',methods=['GET','POST'])
def branding():
    import base64
    uid=g.u['id'];d=option(uid,'brand')
    if request.method=='POST':
        f=request.form
        for k,n in [('company',90),('manager',70),('address',200),('tel',40),('national',22),('footer',350)]:
            value=f.get(k,'').strip()
            if len(value)>n:raise ValueError('متن سربرگ طولانی است.')
            d[k]=value
        for k,opts in [('size',['A4','A5']),('layout',['landscape','portrait']),('design',['formal','minimal','eco'])]:
            if f.get(k) not in opts:raise ValueError('نوع چاپ نامعتبر است.')
            d[k]=f[k]
        if not re.fullmatch('#[0-9a-fA-F]{6}',f.get('color','')):raise ValueError('رنگ معتبر نیست.')
        d.update(color=f['color'],signature='signature' in f)
        if 'clear' in f:d.pop('logo',None)
        if request.files.get('logo'):
            b=request.files['logo'].read();photo(b)
            im=ImageOps.exif_transpose(Image.open(io.BytesIO(b)));im.thumbnail((360,180));buf=io.BytesIO();im.convert('RGBA').save(buf,'PNG')
            d['logo']=base64.b64encode(buf.getvalue()).decode()
        setoption(uid,'brand',d);flash('سربرگ و قالب چاپ ذخیره شد.');return redirect('/branding')
    return render_template('brand.html',page='settings',b=d)

@app.get('/branding/logo')
def brand_logo():
    import base64
    logo=option(g.u['id'],'brand').get('logo')
    if not logo:abort(404)
    return send_file(io.BytesIO(base64.b64decode(logo)),mimetype='image/png')

@app.route('/check/<cid>/swap',methods=['GET','POST'])
def swap(cid):
    r=find(cid);uid=g.u['id']
    if r['status'] not in (statuses[0],statuses[2]):raise ValueError('فقط چک در انتظار وصول یا برگشتی قابل تعویض است.')
    if request.method=='GET':return render_template('swap.html',r=r)
    f=request.form;items=[]
    for n in f.getlist('row'):
        if not re.fullmatch('[0-9]{1,5}',n):abort(400)
        file=request.files.get('img'+n)
        items.append(({k:f.get(k+n,'') for k in ['num','sayad','amount','issued','due','person','medium','owner','phone','note','project','bank']},file.read() if file else None))
    exchange(uid,cid,f.get('rev'),f.get('reason',''),items,f.get('ack'))
    return {'url':('/demo' if showcase.active() else '')+'/exchanges/'+cid}

@app.get('/exchanges')
@app.get('/exchanges/<cid>')
def exchanges(cid=None):
    uid=g.u['id']
    with db(uid) as c:
        if not cid:
            tab=request.args.get('tab','active')
            if tab not in ('active','renew','archive'):abort(400)
            q=request.args.get('q','').strip()[:100]
            p=max(1,min(1000000,request.args.get('p',1,type=int)))
            args=[]
            if tab=='active':
                sql='select id,num,person,kind,amount,due,status,sayad from checks where status in (?,?)'
                args.extend([statuses[0],statuses[2]])
                if q:sql+=' and id in (select cid from lookup where instr(value,?)>0)';args.append(norm(q))
                sql+=' order by due,rowid desc'
            else:
                if tab=='archive':
                    sql="select id,ts,reason,json_extract(original,'$.person') person,json_extract(original,'$.num') num,json_extract(original,'$.sayad') sayad from exchanges"
                else:
                    sql="""with entries as (
                        select id,person,num,sayad,history,0 archived from checks where instr(history,'تمدید • ')
                        union all select id,json_extract(original,'$.person'),json_extract(original,'$.num'),json_extract(original,'$.sayad'),json_extract(original,'$.history'),1 from exchanges where instr(original,'تمدید • '))
                        select e.id,person,num,sayad,archived,json_extract(j.value,'$[3]') reason,coalesce(json_extract(j.value,'$[4]'),json_extract(j.value,'$[0]')) ts,j.key seq from entries e,json_each(e.history) j where json_extract(j.value,'$[3]') like 'تغییر موعد از % • تمدید • %'"""
                sql='select * from ('+sql+')'
                if q:sql+=" where instr(norm(person||' '||num||' '||coalesce(sayad,'')),?)>0";args.append(norm(q))
                sql+=' order by ts desc,id'+(',seq desc' if tab=='renew' else '')
            rs=c.execute(sql+' limit 21 offset ?',args+[(p-1)*20]).fetchall()
            return render_template('hub.html',page='exchange',rs=rs[:20],more=len(rs)>20,q=q,tab=tab,p=p)
        x=one(c,'select * from exchanges where id=?',cid)
        if not x:abort(404)
        r=json.loads(x['original']);kids=json.loads(x['children']);parent=parent_of(c,cid)
        files=[f[0] for f in c.execute('select hash from files where cid=?',(cid,))]
        if request.args.get('pic'):
            h=request.args['pic']
            if h not in files+[r['pic']]:abort(404)
            pic=one(c,'select original,coalesce(preview,original) from pics where hash=?',h);dl='download' in request.args
            return send_file(io.BytesIO(pic[0 if dl else 1]),mimetype='application/octet-stream' if dl else 'image/webp',as_attachment=dl,download_name='original.'+Image.open(io.BytesIO(pic[0])).format.lower())
        if 'pdf' in request.args:return send_file(io.BytesIO(pdf(kids,uid,dict(num=r['num'],ts=x['ts'],reason=x['reason'],amount=r['amount'],person=r['person'],due=r['due']))),mimetype='application/pdf',download_name='exchange.pdf')
        for kid in kids:
            kid['live']=one(c,'select status,num from checks where id=?',kid['id']);kid['next']=one(c,'select id from exchanges where id=?',kid['id'])
    return render_template('exchanges.html',page='exchange',r=r,x=x,kids=kids,parent=parent,files=files)

@app.post('/follow')
def follow_settings():
    f=request.form;cfg=dict(enabled='enabled' in f)
    for k,low,high in [('gap',1,168),('limit',1,30),('start',0,23),('end',0,23)]:
        n=f.get(k,type=int)
        if n is None or not low<=n<=high:raise ValueError('زمان یا سقف نامعتبر است.')
        cfg[k]=n
    setoption(g.u['id'],'follow',cfg);flash('زمان‌بندی پیگیری ذخیره شد.');return redirect('/alerts')

@app.route('/check/<cid>/delay',methods=['GET','POST'])
def delay_alert(cid):
    if request.method=='GET':return render_template('delay.html',r=find(cid))
    f=request.form;msg=snooze(g.u['id'],cid,f.get('op'),f.get('custom',''),f['rev'])
    return {'id':cid,'msg':msg}

@app.route('/check/<cid>/renew',methods=['GET','POST'])
def renew(cid):
    uid=g.u['id'];r=dict(find(cid))
    if r['status'] not in (statuses[0],statuses[2]):raise ValueError('فقط چک در انتظار وصول یا برگشتی قابل تمدید است.')
    if request.method=='GET':return render_template('renew.html',r=r)
    extend_due(uid,cid,request.form)
    audit(uid,'تمدید سررسید',cid);return dict(id=cid,msg='موعد جدید ثبت شد.')

import studio,functools,brotli,mailing
app.config['MAIL_ADMIN']=lambda *args:mailing.admin(*args,rate,emailof)
@functools.lru_cache(96)
def gzip400(body):
    import gzip
    return gzip.compress(body,compresslevel=4,mtime=0)
@functools.lru_cache(128)
def compress320(body):return brotli.compress(body,quality=4)
@functools.lru_cache(64)
def static322(name,encoding):
    import gzip
    source=(root/'static'/name).read_bytes()
    blob=brotli.compress(source,quality=5) if encoding=='br' else gzip.compress(source,compresslevel=5,mtime=0)
    return blob,digest(blob)
landing311=studio.bind(app,bot_name,rate)

import smart
smart.bind(app)
