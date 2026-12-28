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

app = Flask(__name__)
app.secret_key = secret
base = env("BASE_URL", "").rstrip("/")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=base.startswith("https:"),
    PERMANENT_SESSION_LIFETIME=43200,
    MAX_CONTENT_LENGTH=512 * 1024**2,
)
if base:
    from urllib.parse import urlsplit

    app.config["TRUSTED_HOSTS"] = [urlsplit(base).hostname]
google = None
if env("GOOGLE_ID") and env("GOOGLE_SECRET"):
    google = OAuth(app).register(
        "google",
        client_id=env("GOOGLE_ID"),
        client_secret=env("GOOGLE_SECRET"),
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"},
    )
app.jinja_env.globals.update(**helpers, google=bool(google), bot=bool(env("BOT_TOKEN")))


def token():
    return secrets.token_urlsafe(30)


def login(u):
    session.clear()
    session.permanent = True
    session.update(uid=u["id"], v=u["ver"], csrf=token())
    return redirect("/")


@app.before_request
def before():
    if request.endpoint == "static":
        return
    session.setdefault("csrf", token())
    g.u = user(session["uid"]) if "uid" in session else None
    if g.u and session.get("v") != g.u["ver"]:
        session.clear()
        return redirect("/login")
    if request.method == "POST":
        if request.path != "/restore":
            request.max_content_length = 13 * 1024**2
        if not hmac.compare_digest(
            session["csrf"].encode(), request.form.get("csrf", "").encode()
        ):
            abort(400)
    if not g.u and request.endpoint not in ["auth", "oauth", "callback"]:
        return redirect("/login")


@app.after_request
def headers(r):
    r.headers.update(
        {
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
        }
    )
    if request.endpoint == 'static' and r.status_code in (200,304):
        r.headers['Cache-Control'] = 'public, max-age=604800' if request.path.endswith('.ttf') else 'public, max-age=0, must-revalidate'
    if r.mimetype == "application/pdf":
        r.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
    return r


@app.errorhandler(ValueError)
def fail(e):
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


def rate(key, n, period):
    t = int(time.time())
    with db() as c:
        c.execute("delete from limits where until<=?", (t,))
        c.execute(
            "insert into limits values(?,1,?) on conflict(k) do update set n=n+1",
            (key, t + period),
        )
        v = one(c, "select n from limits where k=?", key)[0]
    if v > n:
        raise ValueError("درخواست زیاد است؛ کمی بعد دوباره تلاش کنید.")


def sendmail(email, code, mode="signup"):
    msg = EmailMessage()
    msg["To"] = email
    msg["From"] = os.environ["SMTP_FROM"]
    purpose = "بازیابی رمز عبور" if mode == "forgot" else "تأیید حساب کاربری"
    msg["Subject"] = purpose + " | چک‌یار تیسا"
    msg.set_content(f"چک‌یار تیسا • {purpose}\nکد یک‌بارمصرف: {code}\nاعتبار: ۱۰ دقیقه. کد را در اختیار کسی نگذارید. اگر درخواست نداده‌اید، پیام را نادیده بگیرید.")
    msg.add_alternative(render_template('security_email.html', purpose=purpose, code=code), subtype='html')
    port = int(env("SMTP_PORT", "587"))
    ctx = ssl.create_default_context()
    with (
        smtplib.SMTP_SSL(env("SMTP_HOST"), port, timeout=15, context=ctx)
        if port == 465
        else smtplib.SMTP(env("SMTP_HOST"), port, timeout=15)
    ) as s:
        if port != 465:
            s.starttls(context=ctx)
        if env("SMTP_USER"):
            s.login(env("SMTP_USER"), os.environ["SMTP_PASS"])
        s.send_message(msg)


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


@app.route("/<mode>", methods=["GET", "POST"])
def auth(mode):
    if mode not in ["login", "signup", "forgot", "verify"]:
        abort(404)
    if g.u:
        return redirect("/")
    if mode == "verify" and "pending" not in session:
        return redirect("/signup")
    if request.method == "GET":
        return render_template("auth.html", mode=mode)
    f = request.form
    rate("ip" + request.headers.get("X-Real-IP", request.remote_addr or ""), 40, 600)
    if mode == "verify":
        email, purpose = session["pending"]
        pw = password(f)
        valid = False
        with db() as c:
            c.execute("begin immediate")
            x = one(
                c, "select * from codes where email=? and purpose=?", email, purpose
            )
            if x and x["expires"] > time.time() and x["tries"] < 5:
                if hmac.compare_digest(
                    x["token"],
                    sign((email + purpose + norm(f.get("code", ""))).encode()),
                ):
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
    rate("otp" + email, 4, 900)
    session["pending"] = [email, mode]
    if bool(u) == (mode == "forgot"):
        code = f"{secrets.randbelow(1000000):06d}"
        with db() as c:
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
    return redirect("/verify")


@app.get("/google/start")
def oauth():
    if not google:
        abort(404)
    session["link"] = g.u["id"] if g.u else None
    return google.authorize_redirect(base + "/google/callback")


@app.get("/google/callback")
def callback():
    if not google:
        abort(404)
    try:
        info = google.authorize_access_token()["userinfo"]
        email = emailof(info["email"])
        sub = info["sub"]
        if info.get("email_verified") is not True or not sub:
            raise Exception()
    except Exception:
        raise ValueError("تأیید ورود گوگل انجام نشد.")
    with db() as c:
        c.execute("begin immediate")
        u = one(c, "select * from users where sub=?", sub)
        link = session.pop("link", None)
        if link:
            if (
                not g.u
                or link != g.u["id"]
                or email != g.u["email"]
                or (u and u["id"] != link)
            ):
                raise ValueError("حساب گوگل باید متعلق به همین ایمیل باشد.")
            c.execute("update users set sub=? where id=?", (sub, link))
            return redirect("/settings")
        if not u:
            if one(c, "select id from users where email=?", email):
                raise ValueError(
                    "برای این ایمیل با رمز وارد شوید و از تنظیمات، گوگل را متصل کنید."
                )
            c.execute(
                "insert into users(id,email,sub) values(?,?,?)", (ident(), email, sub)
            )
            u = one(c, "select * from users where sub=?", sub)
            c.execute("insert into onboarding values(?)", (u["id"],))
    return login(u)


@app.post("/logout")
def logout():
    with db() as c:
        c.execute("update users set ver=ver+1 where id=?", (g.u["id"],))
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
        in "kind status q time num sayad person project recipient start end id sort".split()
        and v
    }
    if page == "home":
        with db() as c:
            show_tour = bool(one(c, "select 1 from onboarding where uid=?", uid))
        with db(uid) as c:
            c.execute("begin")
            start,end = today(),jal(now()+jd.timedelta(days=7))
            stats = c.execute("select kind,status,count(*),exact_sum(amount) from checks group by kind,status").fetchall()
            late = one(c,"select count(*) from checks where status=? and due<?",statuses[0],start)[0]
            soon = one(c,"select count(*) from checks where status=? and due between ? and ?",statuses[0],start,end)[0]
            recent = c.execute(
                "select id,kind,person,project,num,sayad,status,due,amount from checks order by rowid desc limit 6"
            ).fetchall()
            near = c.execute(
                "select id,person,due,amount from checks where status=? and due between ? and ? order by due,rowid desc limit 6",
                (statuses[0], today(), jal(now() + jd.timedelta(days=7))),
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
        groups = {}
        with db(uid) as c:
            entries = c.execute('select person,project,phone,kind,amount from checks order by rowid desc').fetchall()
        for x in entries:
            if not x[key]:
                continue
            a = groups.setdefault(
                x[key], dict(phone="", count=0, incoming=0, outgoing=0)
            )
            a["count"] += 1
            if key == "person" and not a["phone"]:
                a["phone"] = x["phone"]
            a["incoming" if x["kind"] == kinds[0] else "outgoing"] += x["amount"]
        return render_template("directory.html", page=page, groups=groups, key=key)
    if page not in ("ledger", "reports"):
        abort(404)
    rs,count,totals,n,pages = rows(uid,f,request.args.get("n",1,type=int))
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
    if request.method == "POST":
        file = request.files.get("image")
        saved = save(g.u["id"], request.form, cid, file.read() if file else None)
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
            for key in ["person", "project"]
        }
    return render_template("edit.html", r=r, cid=cid, suggestions=suggestions)


@app.get("/check/<cid>")
def detail(cid):
    return render_template("detail.html", r=find(cid))


@app.post("/delete/<cid>")
def delete(cid):
    with db(g.u["id"]) as c:
        if not c.execute(
            "delete from checks where id=? and rev=?", (cid, request.form.get("rev"))
        ).rowcount:
            abort(409)
        clean(c)
    return {"ok": True} if ajax() else redirect("/")


@app.get("/photo/<cid>")
def image(cid):
    dl = "download" in request.args
    with db(g.u["id"]) as c:
        r = one(
            c,
            "select "
            + ("original" if dl else "preview")
            + " from pics join checks on hash=pic where id=?",
            cid,
        )
    if not r:
        abort(404)
    ext = Image.open(io.BytesIO(r[0])).format.lower() if dl else "webp"
    return send_file(
        io.BytesIO(r[0]),
        mimetype="image/" + ext,
        download_name="check." + ext,
        as_attachment=dl,
    )


@app.get("/invoice/pdf")
def bill():
    return send_file(
        io.BytesIO(pdf(rows(g.u["id"], request.args))),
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
    return render_template("settings.html", files=files, zip_enabled=zip_enabled(uid), page="settings", handle=bot_name(), code=code, daily=daily_pref(uid))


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
        c.execute(
            "update users set pw=?,ver=ver+1,pair=null where id=? and ver=?",
            (pw, g.u["id"], g.u["ver"]),
        )
        c.execute("delete from codes where email=?", (g.u["email"],))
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
    return send_file(backup(g.u["id"]), as_attachment=True)


@app.get("/archive/<name>")
def download(name):
    if (
        not re.fullmatch(g.u["id"] + r"-[0-9]+\.zip", name)
        or not (home / name).is_file()
    ):
        abort(404)
    return send_file(home / name, as_attachment=True)


@app.post("/restore")
def recover():
    if "file" not in request.files or not request.form.get("agree"):
        abort(400)
    restore(g.u["id"], request.files["file"].stream, protect=True)
    flash("اطلاعات چک‌ها بازیابی شد.")
    return redirect("/settings")
