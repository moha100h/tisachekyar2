from content import *
import growth
import os, json, re, time, sqlite3, secrets, base64, io, datetime as dt, hashlib, hmac
from contextlib import contextmanager, closing
from zoneinfo import ZoneInfo
from flask import (
    current_app,
    request,
    render_template,
    abort,
    redirect,
    session,
    g,
    Response,
    send_file,
)
from werkzeug.security import generate_password_hash, check_password_hash
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from cryptography.hazmat.primitives.hashes import SHA1
from PIL import Image, ImageDraw, ImageFont, ImageOps
import jdatetime as jd
from urllib.parse import urlsplit
from xml.sax.saxutils import escape
from functools import lru_cache

zone = ZoneInfo("Asia/Tehran")
root = Path(__file__).resolve().parent
folder = Path(os.getenv("TISA_DATA", "data")).resolve()
folder.mkdir(parents=True, exist_ok=True)
site = os.getenv("BASE_URL", "").rstrip("/") or "https://tisachek.ir"


def date(t):
    return (
        jd.datetime.fromtimestamp(t, zone).strftime("%Y/%m/%d %H:%M")
        if t
        else "پیش‌نویس"
    )


def iso(t):
    return dt.datetime.fromtimestamp(t, zone).isoformat()


def utc():
    return int(time.time())


def day():
    return date(utc())[:10]


def dump(obj):
    return json.dumps(obj, ensure_ascii=False)


@contextmanager
def conn():
    with closing(sqlite3.connect(folder / "publication.sqlite", timeout=4)) as c:
        c.row_factory = sqlite3.Row
        with c:
            yield c


def init():
    with conn() as c:
        c.execute("pragma journal_mode=wal")
        c.executescript(
            """create table if not exists pages(k text primary key,doc text,at integer,modified integer,rev integer);
  create index if not exists pages_published on pages(at);
  create table if not exists render_version(id integer primary key,v integer not null);
  insert or ignore into render_version values(1,0);
  create trigger if not exists render_insert after insert on pages begin update render_version set v=v+1; end;
  create trigger if not exists render_update after update on pages begin update render_version set v=v+1; end;
  create trigger if not exists render_delete after delete on pages begin update render_version set v=v+1; end;
  create table if not exists mail421(slot text primary key,rev text,cipher blob,sent integer,tries integer,proof text);
  create table if not exists oidc(slot text primary key,sealed blob,rev text,tested integer,enabled integer);
  create table if not exists staff(login text primary key,pw text,key blob,role text,last integer);
  create table if not exists sessions(id text primary key,login text,expires integer);
  create table if not exists log(at integer,login text,action text);
  create table if not exists history(k text,rev integer,doc text,at integer);
  create table if not exists links(src text primary key,dst text);
  create table if not exists totals(day text,name text,n integer,primary key(day,name));
  create table if not exists visitors(day text,h text,primary key(day,h));
  create table if not exists once(h text primary key);
  create table if not exists photos(name text primary key,body blob);"""
        )
        c.execute("begin immediate")
        if not c.execute("select 1 from pages limit 1").fetchone():
            t = utc()
            rows["home"].update(
                order=parts,
                cta="شروع استفاده",
                action="signup",
                secondary="نسخه نمایشی",
                other="demo",
                contact="",
            )
            c.executemany(
                "insert into pages values(?,?,?,?,1)",
                [(k, dump(v), t, t) for k, v in rows.items()],
            )

        growth.migrate(c, rows, utc())
        growth.upgrade(c,rows,utc())
        for slug in ['download',*forms41]:
            c.execute('insert or ignore into pages values(?,?,?,?,1)',(slug,dump(rows[slug]),utc(),utc()))
        if not growth.pref(c,"started"):growth.save(c,"started",day())


init()


def enroll():
    import getpass, sys

    if len(sys.argv) != 3:
        raise SystemExit("studio.py admin|writer|disable USER")
    role, name = sys.argv[1:]
    assert role in ("admin", "writer", "disable") and re.fullmatch(
        "[a-z0-9_-]{3,32}", name
    )
    if role != "disable":
        pw = getpass.getpass("New password (14+ characters): ")
        if not 14 <= len(pw) <= 160 or pw != getpass.getpass("Repeat: "):
            raise SystemExit("Check password")
        key = secrets.token_bytes(20)
        print(
            "Authenticator manual key (keep private, time-based):",
            base64.b32encode(key).decode(),
        )
        if not verify(key, input("Authenticator code: "), utc()):
            raise SystemExit("Not saved")
    with conn() as c:
        c.execute("delete from sessions where login=?", (name,))
        c.execute("delete from staff where login=?", (name,))
        if role != "disable":
            c.execute(
                "insert into staff values(?,?,?,?,0)",
                (name, generate_password_hash(pw), key, role),
            )
        c.execute("insert into log values(?,?,?)", (utc(), "CLI", role + ": " + name))


def verify(key, code, t):
    return hmac.compare_digest(TOTP(key, 6, SHA1(), 30).generate(t), code.encode())


if __name__ == "__main__":
    enroll()


def stat(name, uid=None, visitor=None):
    try:
        with conn() as c:
            c.execute("pragma busy_timeout=120")
            d = day()
            if (
                uid
                and not c.execute(
                    "insert or ignore into once values(?)", (sign("first:" + uid),)
                ).rowcount
            ):
                return

            def add(n):
                c.execute(
                    "insert into totals values(?,?,1) on conflict(day,name) do update set n=n+1",
                    (d, n),
                )

            add(name)
            if visitor:
                c.execute("delete from visitors where day<?", (d,))
                add(visitor[0])
                add("بازدید")
                if c.execute(
                    "insert or ignore into visitors values(?,?)",
                    (d, sign(d + visitor[1])),
                ).rowcount:
                    add("بازدیدکننده تقریبی")
    except sqlite3.Error:
        pass


def sign(s):
    return hmac.new(
        os.environ["TISA_SECRET"].encode(), s.encode(), hashlib.sha256
    ).hexdigest()


def docs(c, all=False):
    return {
        k: dict(json.loads(j), at=a, modified=m, rev=r, key=k)
        for k, j, a, m, r in c.execute(
            "select * from pages "
            + ("" if all else "where at>0 and at<=? ")
            + "order by k",
            () if all else (utc(),),
        )
    }


def path(k):
    return "/" if k == "home" else "/" + k


def visible(p):
    return p["kind"] != "faq" and p["key"] != "demo"


def src(pic):
    return (
        "/media/" + pic if pic.startswith("img-") else "/static/show-" + pic + ".webp"
    )


def getimage(c, name):
    r = c.execute("select body from photos where name=?", (name,)).fetchone()
    if not r:
        abort(404)
    return r[0]


@lru_cache(maxsize=10)
def read_shot(pic):
    return (root/'static'/('show-'+pic+'.webp')).read_bytes()

def cover(k, p):
    pic=p['pic']
    if pic.startswith('img-'):
        with conn() as c:b=getimage(c,pic)
    else:b=read_shot(pic)
    return makecover(p['title'],b,'ابزار رایگان' if k.startswith('tools/') else ('دانشنامه چک' if p.get('lesson') else ('مجله تیسا' if p['kind']=='post' else 'مدیریت و یادآوری چک')))


@lru_cache(maxsize=48)
def makecover(title, b, tag):
    bg=Image.new('RGB',(1200,630),'#171a20')
    d=ImageDraw.Draw(bg); gold='#f5c46f'
    def font(size):return ImageFont.truetype(str(root/'static/Vazirmatn-Bold.ttf'),size)
    def right(text,y,size,color):d.text((1136,y),text,font=font(size),anchor='rt',fill=color)
    d.rounded_rectangle((55,54,525,572),radius=35,fill='#262b33')
    d.rounded_rectangle((76,104,506,534),radius=20,fill='#e9b95e')
    snap=Image.open(io.BytesIO(b)).convert('RGB');snap.thumbnail((410,398),Image.Resampling.LANCZOS)
    bg.paste(snap,(291-snap.width//2,319-snap.height//2))
    logo=Image.open(root/'static/icon192.png').convert('RGBA').resize((64,64))
    bg.paste(logo,(1072,52),logo)
    d.text((1049,66),brand,font=font(36),anchor='rt',fill='white')
    d.text((70,75),'T I S A   /   C H E C K Y A R',font=font(18),anchor='lt',fill=gold)
    right(tag,172,26,gold)
    for size in range(52,23,-2):
        lines=[''];f=font(size)
        for word in title.split():
            test=(lines[-1]+' '+word).strip()
            if d.textlength(test,font=f)>562 and lines[-1]:lines.append(word)
            else:lines[-1]=test
        if len(lines)*(size+20)<=260 and all(d.textlength(l,font=f)<=562 for l in lines):break
    for i,line in enumerate(lines[:5]):
        while d.textlength(line,font=f)>562:line=line[:-2]+'…'
        right(line,233+i*(size+20),size,'white')
    d.line((580,512,1136,512),fill='#464951',width=2)
    right(urlsplit(site).hostname,541,26,gold)
    out=io.BytesIO();bg.save(out,'JPEG',quality=87,optimize=True);return out.getvalue()


# Only session-independent HTML. Previews and redirects never enter this cache.
@lru_cache(maxsize=160)
def published(k, version, last_publication, local_day):
    return render_page(k, False)


# Reuse read-only handles within a worker thread, never across forks or DB replacements.
from threading import local
_reader=local()
def version_row(key):
    filename=folder/'publication.sqlite'
    st=filename.stat()
    identity=(os.getpid(),st.st_dev,st.st_ino)
    if getattr(_reader,'identity',None)!=identity:
        if hasattr(_reader,'db'):_reader.db.close()
        _reader.db=sqlite3.connect(filename.as_uri()+'?mode=ro',uri=True,timeout=2,isolation_level=None)
        _reader.identity=identity
    now=utc()
    return _reader.db.execute("select v,(select max(at) from pages where at<=?) from render_version where id=1 and exists(select 1 from pages where k=? and at>0 and at<=?)",(now,key,now)).fetchone()


def public(k, preview=False):
    if preview or k == "demo":
        return render_page(k, preview)
    key=version_row(k)
    if not key:
        return render_page(k, False)
    g.pub = True
    return published(k, *key, day())


def render_page(k, preview=False):
    if k == "demo":
        return redirect("/demo")
    with conn() as c:
        items = docs(c)
        if preview:
            items[k] = docs(c, True).get(k)
        picks = growth.targets(c, k, items)
        related, shortcuts=growth.next_reads(c,k,items,picks)
        p = items.get(k)
        if not p:
            dest = c.execute("select dst from links where src=?", (k,)).fetchone()
            if dest and dest[0] in items:
                return redirect(path(dest[0]), 301)
            abort(404)
    if p["kind"] == "faq":
        abort(404)
    if not preview:
        g.pub = visible(p)
    url = site + path(k)
    pic = site + "/social/" + k + ".jpg?v=40-" + str(p["rev"])
    posts = sorted(
        [v for v in items.values() if v["kind"] == "post"],
        key=lambda v: (-v["at"], v["rank"]),
    )
    jobs = [v for v in items.values() if v["kind"] == "job"]
    qs = sorted(
        [v for v in items.values() if v["kind"] == "faq"], key=lambda v: v["rank"]
    )
    org = {
        "@type": "Organization",
        "@id":site+"/#publisher", "alternateName":"TISA CHECKYAR",
        "name": brand,
        "url": site + "/",
        "logo": site + "/static/icon512.png",
    }
    schema = [
        {
            "@type": "WebPage",
            "name": p["seo"],
            "description": p["desc"],
            "url": url,
            "inLanguage": "fa-IR",
            "image": pic,
        }
    ]
    if items["home"].get("owner"):
        org["legalName"] = items["home"]["owner"]
    if items["home"].get("contact"):
        org["email"] = items["home"]["contact"]
    schema.append(
        {
            "@type": "ImageObject",
            "contentUrl": pic,
            "width": 1200,
            "height": 630,
            "caption": p["title"],
        }
    )
    if k == "home":
        schema.extend(
            [
                org,
                {
                    "@type": "WebSite",
                    "name": brand,
                    "alternateName": "TISA CHECKYAR",
                    "url": url,
                },
                {
                    "@type": ["WebApplication", "SoftwareApplication"],
                    "name": brand,
                    "url": url,
                    "operatingSystem": "Web",
                    "applicationCategory": "FinanceApplication",
                    "description": intro,"@id":site+"/#app","publisher":{"@id":site+"/#publisher"},"inLanguage":"fa-IR","alternateName":"TISA CHECKYAR","featureList":["هشدار سررسید در تلگرام","چاپ گزارش فارسی","ثبت و تعویض چک","تقویم شمسی"],
                },
            ]
        )
    if k.startswith("tools/"):
        schema.append(
            {
                "@type": ["SoftwareApplication", "WebApplication"],
                "url": url,
                "name": p["title"],
                "description": p["desc"],
                "operatingSystem": "Web",
                "applicationCategory": "FinanceApplication",
                "provider": org,
            }
        )
    if k == "faq" and qs:
        schema.append(
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": x["title"],
                        "acceptedAnswer": {"@type": "Answer", "text": x["desc"]},
                    }
                    for x in qs
                ],
            }
        )
    if p["kind"] == "post":
        schema.append(
            {
                "@type": ["Article", "BlogPosting"],
                "headline": p["title"],
                "image": pic,
                "datePublished": iso(p["at"] or utc()),
                "dateModified": iso(max(p["modified"], p["at"])),
                "author": {
                    "@type": (
                        "Organization"
                        if p["author"].startswith("تحریریه")
                        else "Person"
                    ),
                    "name": p["author"],
                },
                "publisher": org,
                "mainEntityOfPage": url,
            }
        )
    trail = (
        ["home"]
        + (
            ["download"] if k.startswith("download/") else ["tools"]
            if k.startswith("tools/")
            else (
                ["academy"] if p.get("lesson") else ["blog"]
                if k.startswith("learn/")
                else {"post": ["blog"], "job": ["industries"]}.get(p["kind"], [])
            )
        )
        + ([] if k == "home" else [k])
    )
    if len(trail) > 1:
        schema.append(
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "name": "خانه" if a == "home" else items[a]["title"],
                        "position": i + 1,
                        "item": site + path(a),
                    }
                    for i, a in enumerate(trail)
                ],
            }
        )
    if k=='download':schema.append({'@type':'ItemList','itemListElement':[{'@type':'ListItem','position':i+1,'url':site+path(a),'name':items[a]['title']} for i,a in enumerate(forms41) if a in items]})
    if k in forms41:
        slug,fmt,title,cols=forms41[k]
        schema.append({'@type':'DigitalDocument','name':title,'inLanguage':'fa-IR','url':url,'encoding':{'@type':'MediaObject','contentUrl':site+'/static/tisa-'+slug+'.'+fmt,'encodingFormat':'application/pdf' if fmt=='pdf' else 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}})
    lessons=[x for x in posts if x.get('lesson')]
    if k=='academy':
        schema.append({'@type':'ItemList','itemListElement':[{'@type':'ListItem','position':i+1,'url':site+path(a['key']),'name':a['title']} for i,a in enumerate(lessons)]})
    return render_template(
        "public.html",
        **locals(),
        forms41=forms41,tools=growth.TOOLS,
        hubs=growth.HUBS,
        topics=topics,
        nav=nav,
        features=features,
        compare=compare,
        site=site,
        home=items["home"],
        day=day(),
        previewing=preview
    )


def bind(app, bot, limit):
    app.jinja_env.globals.update(photo311=src, path311=path, date311=date)

    def landing():
        return public("home")

    for k in rows:
        if rows[k]["kind"] == "page" and k != "home":
            app.add_url_rule("/" + k, "public311", public, defaults={"k": k})
    app.url_map.redirect_defaults = False

    @app.get("/blog/<slug>")
    @app.get("/for/<slug>")
    def entry311(slug):
        return public(request.path[1:])

    @app.get("/media/<name>")
    def media311(name):
        with conn() as c:
            return Response(getimage(c, name), mimetype="image/webp")

    @app.get("/social/<path:k>.jpg")
    def social311(k):
        with conn() as c:
            row=c.execute('select doc,rev from pages where k=? and at between 1 and ?',(k,utc())).fetchone()
        if not row:abort(404)
        p=dict(json.loads(row[0]),key=k)
        if not visible(p):abort(404)
        r=Response(cover(k,p),mimetype="image/jpeg")
        r.add_etag();return r.make_conditional(request)

    @app.get("/open-telegram")
    def bot311():
        n = bot()
        return redirect("https://t.me/" + n if n else "/settings#telegram")

    with conn() as c:
        index_key = growth.pref(c, "key")

    @app.get("/" + index_key + ".txt")
    def key320():
        return Response(index_key, mimetype="text/plain")

    def feed_version():
        return version_row('home')

    @app.get("/llms.txt")
    def guide320():
        return Response(text_feed(feed_version()),mimetype='text/plain')

    @lru_cache(maxsize=2)
    def text_feed(version):
        with conn() as c:
            pages = growth.public(docs(c))
        lines = [
            "# چک‌یار تیسا",
            "> دفتر آنلاین مدیریت و یادآوری چک؛ نه بانک یا مرجع استعلام.",
            "",
            "- نام انگلیسی: TISA CHECKYAR؛ زبان فارسی؛ قابل استفاده از مرورگر.",
            "- ثبت در دفتر شخصی، گزارش و هشدار تلگرام؛ بدون ثبت یا استعلام رسمی بانکی.",
            "- دانشنامه: "+site+"/academy", "- امکانات: "+site+"/features", "## صفحات عمومی",
        ]
        for s, x in pages.items():
            clean = lambda t: re.sub(r"[\[\]<>\r\n]", " ", t)
            lines.append(
                "- ["
                + clean(x["title"])
                + "]("
                + site
                + path(s)
                + "): "
                + clean(x["desc"])
            )
        return "\n".join(lines)+"\n"

    @app.get("/robots.txt")
    def robots311():
        return Response(
            "User-agent: *\nAllow: /\nSitemap: " + site + "/sitemap.xml\n",
            mimetype="text/plain",
        )

    @app.get("/sitemap.xml")
    def map311():
        return Response(xml_feed(feed_version()),mimetype='application/xml')

    @lru_cache(maxsize=2)
    def xml_feed(version):
        with conn() as c:
            pages = docs(c)

        def updated(k, p):
            t = max(p["at"], p["modified"])
            for s, v in pages.items():
                if (
                    (k == "home" and v["kind"] in ["post", "faq", "job"])
                    or (k in ("blog","academy") and v["kind"] == "post")
                    or (k == "faq" and v["kind"] == "faq")
                    or (k == "download" and s.startswith("download/"))
                    or (k == "tools" and s.startswith("tools/"))
                    or (k.startswith("learn/") and v.get("hub") == k[6:])
                    or (k in ("about", "trust", "privacy", "contact") and s == "home")
                ):
                    t = max(t, v["at"], v["modified"])
            return t

        xml = "".join(
            "<url><loc>"
            + escape(site + path(k))
            + "</loc><lastmod>"
            + iso(updated(k, p))
            + "</lastmod></url>"
            for k, p in pages.items()
            if visible(p)
        )
        return (
            '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            + xml
            + "</urlset>"
        )

    @app.post("/pulse")
    def pulse311():
        request.max_content_length = 512
        if (
            request.headers.get("X-Tisa-Public") != "1"
            or request.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin"
        ):
            abort(403)
        data = request.get_json(silent=True)
        if silent():
            return "", 204
        if type(data) != dict or not isinstance(data.get("page"), str):
            abort(400)
        k = data["page"]
        source = data.get("source")
        source=source if source in growth.SOURCES else growth.SOURCES[-1]
        if k=='demo':abort(400)
        with conn() as c:
            if not c.execute(
                "select 1 from pages where k=? and at between 1 and ? and json_extract(doc,'$.kind')!='faq'",
                (k, utc()),
            ).fetchone():
                abort(400)
        if "metric" in data:
            name = data["metric"]
            v = data.get("value")
            if (
                name not in ("LCP", "INP", "CLS", "TTFB")
                or type(v) not in (int, float)
                or not 0 <= v < 600000
            ):
                abort(400)
            limit("vitals:" + ip(), 180, 60)
            with conn() as c:
                c.execute("insert into vitals values(?,?,?)", (utc(), name, v))
                c.execute("delete from vitals where rowid<=last_insert_rowid()-50000")
            return "", 204
        limit("public-pages:"+ip(),120,60)
        try:r=arrive(k,str(growth.SOURCES.index(source)))
        except sqlite3.Error:return '',204
        stat(path(k), visitor=(source, ip() + request.user_agent.string[:160]))
        return r

    @app.errorhandler(404)
    def missing(e):
        if (
            re.fullmatch(r"/(blog|for|tools|learn)/[a-z-]{1,55}", request.path)
            and request.method == "GET"
        ):
            try:
                with conn() as c:
                    c.execute(
                        "insert into miss values(?,1,?) on conflict(path) do update set n=n+1,at=excluded.at",
                        (request.path, utc()),
                    )
                    c.execute(
                        "delete from miss where rowid<= (select max(rowid)-500 from miss)"
                    )
            except sqlite3.Error:
                pass
            stat("خطای ۴۰۴ محتوا")
        return e.get_response()

    @app.route("/studio", methods=["POST", "GET"])
    def studio311():
        return console(limit)

    return landing


def ip():
    return request.headers.get("X-Real-IP", request.remote_addr or "")


class Invalid(Exception):
    pass


def require(ok, error="مقادیر را بررسی کنید."):
    if not ok:
        raise Invalid(error)


def slug(s):
    require(
        re.fullmatch("[a-z0-9][a-z0-9-]{0,69}", s),
        "نشانی باید با حرف یا رقم انگلیسی آغاز شود و تنها خط تیره مجاز است.",
    )
    return s


def signin(c, f, limit):
    name = f.get("login", "")[:40]
    limit("staff:" + ip(), 12, 600)
    limit("staffuser:" + name, 8, 600)
    row = c.execute("select * from staff where login=?", (name,)).fetchone()
    t = utc()
    if (
        row
        and check_password_hash(row["pw"], f.get("pw", "")[:160])
        and verify(
            row["key"],
            f.get("otp", "")
            .strip()
            .translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")),
            t,
        )
    ):
        if c.execute(
            "update staff set last=? where login=? and last<? and key=?",
            (t // 30, name, t // 30, row["key"]),
        ).rowcount:
            sid = secrets.token_urlsafe(32)
            c.execute("delete from sessions where expires<=? or login=?", (t, name))
            c.execute("insert into sessions values(?,?,?)", (sign(sid), name, t + 3600))
            session.clear()
            session.update(studio=sid, guard=secrets.token_urlsafe())
            c.execute("insert into log values(?,?,?)", (t, name, "ورود"))
            return redirect("/studio")
    return (
        render_template(
            "studio.html", error="نام، رمز یا کد معتبر نیست. برای کد جدید صبر کنید."
        ),
        403,
    )


def console(limit):
    request.max_content_length = 3400000
    session.setdefault("guard", secrets.token_urlsafe())
    f = request.form
    post = request.method == "POST"
    op = f.get("op", "")
    if post and not hmac.compare_digest(
        f.get("guard", "").encode(), session["guard"].encode()
    ):
        abort(400)
    with conn() as c:
        sid = sign(session.get("studio", ""))
        u = c.execute(
            "select login,role from staff join sessions using(login) where id=? and expires>?",
            (sid, utc()),
        ).fetchone()
        if not u:
            if post and op == "login":
                return signin(c, f, limit)
            return render_template(
                "studio.html", error="نشست تمام شد." if post else ""
            ), (403 if post else 200)
        if op == "exit":
            c.execute("delete from sessions where id=?", (sid,))
            session.clear()
            return redirect("/studio")
        admin = u["role"] == "admin"
        login = u["login"]
        k = f.get("k", "") if post else request.args.get("edit", "")
        view = request.args.get("view", "growth" if admin else "posts")
        if post:
            c.execute("begin immediate")
            if not c.execute(
                "select 1 from sessions where id=? and expires>?", (sid, utc())
            ).fetchone():
                abort(403)
        if view=='mail':
            if not admin or k:abort(403)
            mail_panel=current_app.config['MAIL_ADMIN'](c,login,f,post)
            if post:return mail_panel
        if view=='google':
            if not admin or k:abort(403)
            oauth_panel=current_app.config['GOOGLE_ADMIN'](c,login,f,post)
            if post:return oauth_panel
        pages = docs(c, True)
        p = pages.get(k)
        preview = request.args.get("preview", "")
        if preview:
            if preview not in pages:
                abort(404)
            if not admin and (
                not preview.startswith("blog/")
                or preview not in pages
                or pages[preview]["author"] != login
            ):
                abort(403)
            return public(preview, True)
        if k in ("new", "question"):
            p = dict(
                kind="post" if k == "new" else "faq",
                title="",
                desc="",
                body="",
                at=0,
                rev=0,
                pic="desk",
                rank=len(pages),
                author=login,
            )
        if k and not p:
            abort(404)
        if not admin and (
            view != "posts"
            or (p and (p["kind"] != "post" or p["at"] or p["author"] != login))
            or (post and op != "save")
        ):
            abort(403)
        if post:
            try:
                if op == "decision":
                    a, b = f.get("src"), f.get("dst")
                    mode = f.get("mode")
                    live = growth.public(docs(c))
                    require(
                        admin
                        and mode in ["yes", "no", "reset"]
                        and (
                            mode == "reset"
                            or (
                                a in live
                                and b in live
                                and a != b
                                and live[a]["kind"] == "post"
                            )
                        )
                    )
                    c.execute("delete from decision where src=? and dst=?", (a, b))
                    if mode != "reset":
                        c.execute(
                            "insert into decision values(?,?,?)",
                            (a, b, int(mode == "yes")),
                        )
                    if a in live:
                        if mode != "no":
                            c.execute(
                                "update pages set modified=? where k=?", (utc(), a)
                            )
                    c.execute(
                        "insert into log values(?,?,?)",
                        (utc(), login, "link " + mode + ": " + a + " " + b),
                    )
                    return redirect("/studio?view=seo&ok=1#suggest")
                target = change(c, pages, p, k, f, admin, login, op)
                c.execute(
                    "insert into log values(?,?,?)", (utc(), login, op + ": " + target)
                )
                return redirect(
                    "/studio?ok=1&"
                    + ("view=seo" if op in ["link", "unlink"] else "edit=" + target)
                )
            except (Invalid, ValueError, sqlite3.IntegrityError) as e:
                c.rollback()
                return (
                    render_template(
                        "studio.html",
                        error=(
                            str(e)
                            if isinstance(e, Invalid)
                            else "مقدار یا تاریخ نامعتبر است. نشانی تکراری نباشد."
                        ),
                        retry=True,
                    ),
                    422,
                )
        if not admin:
            pages = {
                s: a
                for s, a in pages.items()
                if a["kind"] == "post" and a["author"] == login and not a["at"]
            }
        start = {"today": 0, "week": 6, "month": 29}.get(request.args.get("range"), 29)
        since = date(utc() - 86400 * start)[:10]
        totals = (
            dict(
                c.execute(
                    "select name,sum(n) from totals where day>=? group by name order by sum(n) desc",
                    (since,),
                )
            )
            if admin
            else {}
        )
        daily = (
            c.execute(
                "select day,sum(case when name='بازدید' then n else 0 end),sum(case when name in ('تأیید ایمیل','عضویت گوگل') then n else 0 end) from totals where day>=? group by day order by day desc",
                (since,),
            ).fetchall()
            if admin
            else []
        )
        photos = shots + [
            r[0] for r in c.execute("select name from photos order by rowid desc")
        ]
        links = dict(c.execute("select * from links")) if admin else {}
        logs = (
            c.execute("select * from log order by rowid desc limit 80").fetchall()
            if admin
            else []
        )
        versions = (
            c.execute(
                "select rev,at from history where k=? order by rev desc limit 15", (k,)
            ).fetchall()
            if admin and k
            else []
        )
        flags = []
        seen = {}
        for key, a in pages.items():
            if a["kind"] == "faq":
                continue
            for field in ["seo", "desc"]:
                val = a[field].strip()
                if not val:
                    flags.append((key, "مقدار خالی: " + field))
                elif val in seen:
                    flags.append((key, "تکرار با " + seen[val]))
                seen[val] = key
            if a.get("pic") not in photos:
                flags.append((key, "تصویر پیدا نشد"))
            if not a.get("focus"):
                flags.append((key, "عبارت هدف مشخص نشده"))
            if len(a["seo"]) > 70:
                flags.append((key, "عنوان طولانی"))
        for src1, dest in links.items():
            if dest not in pages or not 0 < pages[dest]["at"] <= utc():
                flags.append((src1, "مقصد منتشر نشده"))
        if view=='monitor' and admin:
            import monitor
            panel41=monitor.dashboard()
        sources=growth.SOURCES
        insights=growth.summary(c,since) if admin and view in ('growth','discovery') else None
        seo320 = growth.dashboard(c, docs(c)) if admin and view == "seo" else None
        return render_template(
            "studio.html", **locals(), sections=sections, stamp=utc(), site=site
        )


def change(c, pages, p, k, f, admin, login, op):
    if op in ["link", "unlink"]:
        prefix = f.get("prefix", "")
        require(prefix in ("blog", "for"))
        source = prefix + "/" + slug(f.get("source", ""))
        dst = f.get("dst", "")
        require(source not in pages)
        if op == "unlink":
            c.execute("delete from links where src=?", (source,))
        else:
            require(
                dst in pages and visible(pages[dst]) and 0 < pages[dst]["at"] <= utc()
            )
            c.execute("insert or replace into links values(?,?)", (source, dst))
        return source
    require(p and op in ["save", "restore"])
    old = k
    rev = int(f.get("rev", "-1"))
    require(rev == p["rev"], "این نسخه تغییر کرده است. دوباره باز کنید.")
    kind = p["kind"]
    t = utc()
    at = p["at"]
    data = {a: b for a, b in p.items() if a not in ["key", "rev", "at", "modified"]}
    if op == "restore":
        row = c.execute(
            "select doc from history where k=? and rev=?",
            (k, int(f.get("version", "0"))),
        ).fetchone()
        require(row)
        data = json.loads(row[0])
    else:
        for key, size in dict(
            focus=220,
            title=155,
            desc=850,
            seo=170,
            body=24000,
            tags=200,
            category=65,
            author=70,
            refs=1200,
            cta=44,
            secondary=44,
            contact=120,
            owner=120,
        ).items():
            if key in f:
                value = f[key].strip()
                require(
                    len(value) <= size and "\x00" not in value, key + " طولانی است."
                )
                data[key] = value
        require(data["title"] and data["desc"], "عنوان و توضیح لازم است.")
        if kind != "faq":
            require(data.get("seo"), "عنوان سئو لازم است.")
        if kind in ["faq", "post"]:
            mode = f.get("state") if admin else "draft"
            require(mode in ["draft", "live", "future"])
            at = 0
            if mode == "live":
                at = p["at"] if 0 < p["at"] <= t else t
            if mode == "future":
                a = (
                    jd.datetime.strptime(
                        f.get("schedule", "").translate(
                            str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
                        ),
                        "%Y/%m/%d %H:%M",
                    )
                    .togregorian()
                    .replace(tzinfo=zone)
                )
                at = int(a.timestamp())
                require(at > t, "زمان انتشار باید در آینده باشد.")
            if not admin:
                at = 0
                data["author"] = login
        if kind == "faq":
            data["rank"] = int(f.get("rank", "0"))
            require(0 <= data["rank"] < 100000)
            k = "q" + secrets.token_hex(6) if k == "question" else k
        else:
            pic = f.get("pic", "")
            require(
                pic in shots
                or c.execute("select 1 from photos where name=?", (pic,)).fetchone()
            )
            file = request.files.get("upload")
            if file and file.filename:
                require(admin)
                try:
                    im = Image.open(file.stream, formats=["WEBP", "JPEG", "PNG"])
                    require(im.width * im.height <= 8000000)
                    im.thumbnail((1440, 1100))
                    out = io.BytesIO()
                    ImageOps.exif_transpose(im).convert("RGB").save(
                        out, "WEBP", quality=85
                    )
                    b = out.getvalue()
                except Exception:
                    raise Invalid("تصویر معتبر تا ۸ مگاپیکسل و ۳ مگابایت انتخاب کنید.")
                pic = "img-" + hashlib.sha256(b).hexdigest()[:20]
                c.execute("insert or ignore into photos values(?,?)", (pic, b))
            data["pic"] = pic
        if kind == "post":
            if admin and 'library40' in f:data['lesson']=f.get('lesson')=='yes'
            require(
                data["body"] and data["author"] and data["category"],
                "متن، نویسنده و دسته لازم است.",
            )
            for ref in data.get("refs", "").splitlines():
                require(
                    re.fullmatch(r"https://[a-zA-Z0-9.-]+/[^\s]*", ref),
                    "منابع باید پیوند کامل HTTPS باشند.",
                )
            k = "blog/" + slug(f.get("slug", ""))
        if k == "home":
            order = f.getlist("part")
            require(len(set(order)) == len(order) and set(order) <= set(parts))
            data["order"] = sorted(order, key=lambda x: int(f.get("o" + x)))
            for a in ["action", "other"]:
                require(
                    f.get(a) in ["signup", "login", "demo", "features", "guide", "blog"]
                )
                data[a] = f[a]
            require(data["cta"] and data["secondary"])
            require(
                not data.get("contact")
                or re.fullmatch(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}", data["contact"]),
                "ایمیل تماس معتبر نیست.",
            )
    if rev:
        c.execute(
            "insert into history select k,rev,doc,modified from pages where k=?", (old,)
        )
    if k != old:
        require(
            k not in pages
            and not c.execute("select 1 from links where src=?", (k,)).fetchone(),
            "نشانی قبلاً استفاده شده است.",
        )
        if rev:
            c.execute("update decision set src=? where src=?", (k, old))
            c.execute("update decision set dst=? where dst=?", (k, old))
            c.execute("delete from pages where k=?", (old,))
            c.execute("update history set k=? where k=?", (k, old))
            c.execute("update links set dst=? where dst=?", (k, old))
            if p["at"]:
                c.execute("insert into links values(?,?)", (old, k))
    if not admin and not rev:
        data["rank"] = len(pages)
    c.execute(
        "insert or replace into pages values(?,?,?,?,?)",
        (k, dump(data), at, t, rev + 1),
    )
    return k

# Anonymous acquisition cohorts. Never store referrer, URL query or raw account ID.
def silent():
    return request.headers.get('DNT')=='1' or request.headers.get('Sec-GPC')=='1' or growth.crawler(request.user_agent.string)

def touch(c,cohort,event):
    c.execute('insert into visits values(?,?,?,?,1) on conflict(d,source,page,event) do update set n=n+1',(*cohort,event))

def attribution():
    raw=request.cookies.get('tisaOrigin','')
    data,_,sig=raw.rpartition('.')
    if not sig or not hmac.compare_digest(sign('origin:'+data).encode(),sig.encode()):return
    stamp,d,s,k=data.split(':')
    if 0<=utc()-int(stamp)<1800:return d,s,k

def arrive(k,source):
    r=Response(status=204)
    cohort=attribution()
    if not cohort:
        cohort=(day(),source,k)
        data=':'.join((str(utc()),*cohort))
        r.set_cookie('tisaOrigin',data+'.'+sign('origin:'+data),max_age=1800,httponly=True,secure=request.is_secure or bool(os.getenv('BASE_URL','').startswith('https')),samesite='Lax')
        with conn() as c:
            touch(c,cohort,'entry')
            c.execute('delete from attribution where expires<?',(utc(),))
    return r

def track(event,uid=None):
    from flask import has_request_context
    try:
        if has_request_context() and silent():return
        with conn() as c:
            c.execute('pragma busy_timeout=100')
            if event=='first':
                key=sign('activation:'+uid)
                row=c.execute('delete from attribution where h=? and expires>? returning d,source,page',(key,utc())).fetchone()
                if row:touch(c,tuple(row),event)
                return
            cohort=attribution()
            if not cohort:return
            if event=='demo':g.entered_demo=True
            if event=='member':
                if hmac.compare_digest(request.cookies.get('tisaTrial','').encode(),sign('trial:'+request.cookies.get('tisaOrigin','')).encode()):touch(c,cohort,'afterdemo')
                g.completed_signup=True
                c.execute('insert or ignore into attribution values(?,?,?,?,?)',(sign('activation:'+uid),*cohort,utc()+604800))
            touch(c,cohort,event)
    except sqlite3.Error:pass

def robot_hit(status):
    bot=growth.crawler(request.user_agent.string)
    if not bot:return
    try:
        with conn() as c:
            c.execute('pragma busy_timeout=45')
            c.execute('insert into robots values(?,?,?,1,?) on conflict(d,name,status) do update set n=n+1,last=excluded.last',(day(),bot,status,utc()))
    except sqlite3.Error:pass
