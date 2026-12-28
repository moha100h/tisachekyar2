import zlib
import os, sqlite3, uuid, json, hashlib, hmac, zipfile, io, time, re
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from contextlib import contextmanager
import jdatetime as jd
from PIL import Image, ImageOps
from jinja2 import Environment, FileSystemLoader
from weasyprint import HTML

root = Path(__file__).resolve().parent
env = os.environ.get
home = Path(env("TISA_DATA", "data")).resolve()
home.mkdir(mode=0o700, exist_ok=True, parents=True)
secret = os.environ["TISA_SECRET"].encode()


def digest(s):
    return hashlib.sha256(s).hexdigest()


def sign(s):
    return hmac.new(secret, s, "sha256").hexdigest()


def now():
    return datetime.now(ZoneInfo("Asia/Tehran"))


def jal(dt):
    return jd.date.fromgregorian(date=dt.date()).strftime("%Y/%m/%d")


def today():
    return jal(now())


def stamp():
    return today() + now().strftime(" %H:%M")


DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩يك", "01234567890123456789یک")
PERSIAN = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")

def norm(s):
    return (
        str(s)
        .strip()
        .translate(DIGITS)
        .lower()
    )


def fa(s):
    return str(s).translate(PERSIAN)


def money(n):
    return fa(f"{n:,}")


def date(s):
    try:
        text = norm(s).replace("-", "/")
        if not re.fullmatch(r"[0-9]{4}/[0-9]{1,2}/[0-9]{1,2}", text):
            raise ValueError()
        y, m, d = map(int, text.split("/"))
        if not 1200 <= y <= 1600:
            raise ValueError()
        return jd.date(y, m, d).strftime("%Y/%m/%d")
    except Exception:
        raise ValueError("تاریخ شمسی معتبر وارد کنید؛ مانند ۱۴۰۵/۰۲/۱۹")


def days(s):
    return (
        jd.date(*map(int, s.split("/"))) - jd.date(*map(int, today().split("/")))
    ).days


statuses = ["در جریان", "وصول‌شده", "برگشتی", "باطل‌شده", "واگذارشده"]
kinds = ["دریافتی", "پرداختی"]
schedules = {"خاموش": 0, "ساعتی": 3600, "روزانه": 86400, "هفتگی": 604800}
periods = [7, 3, 1, 0]


class Exact:
    def __init__(self): self.value = 0
    def step(self, value): self.value += value
    def finalize(self): return str(self.value)

@contextmanager
def db(uid=None):
    if uid is not None and not re.fullmatch("[a-f0-9]{32}", uid):
        raise ValueError("شناسه نامعتبر")
    c = sqlite3.connect(home / ((uid or "accounts") + ".db"), timeout=20)
    c.row_factory = sqlite3.Row
    c.execute("pragma foreign_keys=on")
    c.execute("pragma journal_mode=wal")
    c.create_aggregate("exact_sum", 1, Exact)
    c.create_function("norm", 1, norm)
    try:
        version = c.execute("pragma user_version").fetchone()[0]
        if version == (25 if uid is None else 23):
            pass
        elif uid is None:
            c.executescript("""create table if not exists users(id text primary key,email text unique not null,pw text,sub text unique,name text default '',ver integer default 0,chat integer unique,pair text unique,expiry int,mode text,schedule text default 'روزانه',last int default 0,alerts int default 1);
   create table if not exists daily(uid text primary key references users(id) on delete cascade, at text not null, enabled integer default 1, archive integer default 0, reported text default '', delivered text default '');
   create trigger if not exists clear_daily after update of chat on users when new.chat is null begin delete from daily where uid=old.id; end;
   create table if not exists onboarding(uid text primary key references users(id) on delete cascade);
   create table if not exists codes(email text, purpose text, token text,expires integer,tries int,primary key(email,purpose));
   create table if not exists limits(k text primary key,n integer,until int);
   create table if not exists offsets(id int primary key,val int);
   create table if not exists mute_zip(uid text primary key references users(id) on delete cascade);
   create table if not exists outbox(name text primary key, uid text references users(id) on delete cascade, chat integer, due integer, tries integer default 0);
   create trigger if not exists discard_zip after update of chat on users when new.chat is not old.chat begin delete from outbox where uid=old.id; end;
   create trigger if not exists silence_zip after insert on mute_zip begin delete from outbox where uid=new.uid; end;
   pragma user_version=25;""")
        else:
            c.executescript("""create table if not exists submissions(key text primary key,cid text);create table if not exists pics(hash text primary key,original blob,preview blob);
   create table if not exists checks(id text primary key,kind text,owner text,medium text,num text,sayad text,amount integer check(amount>0),issued text,due text,person text,phone text,project text,note text,status text,recipient text,alerts text,pic text references pics(hash),history text,rev text);
   create unique index if not exists say on checks(sayad) where sayad!='';create index if not exists dueidx on checks(due);create index if not exists picidx on checks(pic);create index if not exists numidx on checks(num);
   create index if not exists nextdue on checks(status,due);
   create index if not exists personidx on checks(person);
   create index if not exists projectidx on checks(project);
   create index if not exists amountidx on checks(amount);
   create table if not exists sent(cid text references checks(id) on delete cascade,due text,period int,primary key(cid,due,period));""")
            names = ('num','sayad','person','phone','project','recipient')
            def text(prefix):
                return "||char(31)||".join('norm('+prefix+field+')' for field in names)
            c.executescript(f"""begin immediate;
                create table if not exists lookup(cid text primary key references checks(id) on delete cascade, value text not null);
                create trigger if not exists search_add after insert on checks begin
                    insert or replace into lookup values(new.id,{text('new.')}); end;
                create trigger if not exists search_edit after update on checks begin
                    update lookup set value={text('new.')} where cid=new.id; end;
                insert or ignore into lookup select id,{text('')} from checks;
                pragma user_version=23; commit;""")
        with c:
            yield c
    finally:
        c.close()


def one(c, q, *params):
    return c.execute(q, params).fetchone()


def user(uid):
    with db() as c:
        return one(c, "select * from users where id=?", uid)


def ident():
    return uuid.uuid4().hex


def photo(b):
    try:
        if len(b) > 12 * 1024**2:
            raise ValueError()
        im = Image.open(io.BytesIO(b), formats=["JPEG", "WEBP", "PNG"])
        if im.width * im.height > 24000000 or getattr(im, "is_animated", False):
            raise ValueError()
        im.thumbnail((2200, 2200))
        im = ImageOps.exif_transpose(im)
        if im.has_transparency_data:
            layer = im.convert("RGBA")
            im = Image.new("RGB", im.size, "white")
            im.paste(layer, mask=layer.getchannel("A"))
        out = io.BytesIO()
        im.convert("RGB").save(out, "WEBP", quality=87, method=5)
        return out.getvalue()
    except Exception:
        raise ValueError(
            "تصویر معتبر PNG، JPG یا WebP تا ۱۲ مگابایت و ۲۴ مگاپیکسل انتخاب کنید."
        )


def save(uid, f, cid=None, image=None):
    r = {}
    for k, opts in dict(
        kind=kinds,
        owner=["خودم", "مشتری"],
        medium=["کاغذی", "دیجیتال"],
        status=statuses,
    ).items():
        if f.get(k) not in opts:
            raise ValueError("گزینه‌های چک را کامل کنید.")
        r[k] = f[k]
    for k, n in dict(
        num=40, sayad=16, person=100, phone=15, project=100, note=1500, recipient=100
    ).items():
        v = f.get(k, "").strip()
        r[k] = norm(v) if k in ["num", "sayad", "phone"] else v
        if len(v) > n:
            raise ValueError("طول متن بیش از حد مجاز است.")
    if not r["num"] or not r["person"]:
        raise ValueError("شماره و طرف حساب الزامی است.")
    if r["sayad"] and not re.fullmatch("[0-9]{16}", r["sayad"]):
        raise ValueError("شناسه صیادی باید ۱۶ رقم باشد.")
    if r["phone"] and not re.fullmatch(r"09[0-9]{9}|\+989[0-9]{9}", r["phone"]):
        raise ValueError("شماره موبایل معتبر نیست.")
    if r["status"] != statuses[-1]:
        r["recipient"] = ""
    elif not r["recipient"]:
        raise ValueError("نام گیرنده واگذاری لازم است.")
    a = re.sub("[,٬ ]", "", norm(f.get("amount", "")))
    if not re.fullmatch("[0-9]{1,18}", a) or not int(a):
        raise ValueError("مبلغ صحیح و مثبت به ریال لازم است.")
    r.update(
        amount=int(a),
        issued=date(f.get("issued", "")),
        due=date(f.get("due", "")),
        alerts=",".join(str(i) for i in periods if f.get("a" + str(i))),
        rev=ident(),
    )
    if r["issued"] > r["due"]:
        raise ValueError("سررسید قبل از صدور است.")
    preview = photo(image) if image else None
    with db(uid) as c:
        c.execute("begin immediate")
        if not cid and f.get("submission"):
            key = f["submission"]
            if not re.fullmatch("[a-f0-9]{32}", key):
                raise ValueError("شناسه فرم معتبر نیست.")
            prior = one(c, "select cid from submissions where key=?", key)
            if prior:
                return prior[0]
        old = one(c, "select * from checks where id=?", cid)
        if cid and (not old or old["rev"] != f.get("rev")):
            raise ValueError("رکورد تغییر کرده است. فهرست را تازه کنید.")
        r.update(
            id=cid or ident(), pic=old["pic"] if old and not f.get("remove") else None
        )
        if not cid and f.get("submission"):
            c.execute("insert into submissions values(?,?)", (key, r["id"]))
        if image:
            r["pic"] = digest(image)
            c.execute(
                "insert or ignore into pics values(?,?,?)", (r["pic"], image, preview)
            )
        h = json.loads(old["history"]) if old else []
        if not old or any(old[k] != r[k] for k in ["status", "recipient"]):
            when = date(f.get("changed") or today())
            comment = f.get("reason", "").strip()
            if len(comment) > 500:
                raise ValueError("توضیح حداکثر ۵۰۰ نویسه است.")
            if when > today():
                raise ValueError("تاریخ تغییر نمی‌تواند در آینده باشد.")
            h.append(
                [
                    when + now().strftime(" %H:%M") if when == today() else when,
                    r["status"],
                    r["recipient"],
                    comment,
                    stamp(),
                ]
            )
        r["history"] = json.dumps(h, ensure_ascii=False)
        try:
            c.execute(
                "insert into checks("
                + ",".join(r)
                + ") values("
                + ",".join(":" + k for k in r)
                + ") on conflict(id) do update set "
                + ",".join(k + "=excluded." + k for k in r),
                r,
            )
        except sqlite3.IntegrityError:
            raise ValueError("شناسه صیادی تکراری است.")
        clean(c)
        return r["id"]


def clean(c):
    c.execute("delete from pics where not exists(select 1 from checks where pic=hash)")


def get(uid, cid):
    with db(uid) as c:
        return one(c, "select * from checks where id=?", cid)


def rows(uid, f, page=None, size=40):
    q = "select * from checks where 1"
    p = []
    for k in ["id", "kind", "status", "person", "project", "recipient", "sayad", "num"]:
        if f.get(k):
            q += " and " + k + "=?"
            p.append(norm(f[k]) if k in ["sayad", "num"] else f[k].strip())
    if norm(f.get("q", "")):
        q += ' and id in (select cid from lookup where instr(value,?)>0)'
        p.append(norm(f['q']))
    if f.get("start") and f.get("end") and date(f["start"]) > date(f["end"]):
        raise ValueError("ابتدای بازه نباید بعد از انتهای آن باشد.")
    for k, op in [("start", ">="), ("end", "<=")]:
        if f.get(k):
            q += " and due" + op + "?"
            p.append(date(f[k]))
    if f.get("time") in ["late", "near"]:
        q += " and status=?"
        p.append(statuses[0])
        if f["time"] == "late":
            q += " and due<?"
            p.append(today())
        else:
            q += " and due between ? and ?"
            p.extend([today(), jal(now() + jd.timedelta(days=7))])
    with db(uid) as c:
        order = {
            "latest": "rowid desc",
            "high": "amount desc",
            "low": "amount",
            "far": "due desc",
            "issued": "issued desc",
        }.get(f.get("sort"), "due")
        if page is not None:
            c.execute('begin')
            sums = c.execute(q.replace('select *', 'select kind,count(*),exact_sum(amount)')+' group by kind',p).fetchall()
            count = sum(x[1] for x in sums)
            totals = {x[0]:int(x[2]) for x in sums}
            pages = max(1,(count+size-1)//size)
            page = max(1,min(page,pages))
            cols = 'id,kind,amount,person,project,num,sayad,status,due'
            res = c.execute(q.replace('select *','select '+cols)+' order by '+order+',rowid desc limit ? offset ?',p+[size,(page-1)*size]).fetchall()
            return res,count,[totals.get(k,0) for k in kinds],page,pages
        res = c.execute(q + " order by " + order + ",rowid desc", p).fetchall()
    return res


tpl = Environment(loader=FileSystemLoader(root / "templates"), autoescape=True)
helpers = dict(
    fa=fa,
    money=money,
    today=today,
    days=days,
    statuses=statuses,
    kinds=kinds,
    periods=periods,
    schedules=schedules,
    loads=json.loads,
    stamp=stamp,
    status_title=lambda v: {
        statuses[0]: "در انتظار وصول",
        statuses[2]: "برگشت‌خورده",
    }.get(v, v),
)


def pdf(rs):
    if not rs:
        raise ValueError("چکی برای چاپ نیست.")
    html = tpl.get_template("bill.html").render(rs=rs, **helpers)
    return HTML(string=html, base_url=str(root) + "/").write_pdf()


def archives(uid):
    return sorted(home.glob(uid + "-*.zip"), reverse=True)


def zip_enabled(uid):
    with db() as c:
        return not one(c,'select 1 from mute_zip where uid=?',uid)


def backup(uid, notify=True):
    u = user(uid) if notify else None
    path = build_zip(uid)
    if u and u['chat'] and env('BOT_TOKEN'):
        with db() as c:
            c.execute("insert into outbox(name,uid,chat,due) select ?,id,chat,0 from users where id=? and chat=? and not exists(select 1 from mute_zip where uid=users.id)", (path.name,uid,u['chat']))
    return path


def build_zip(uid):
    tmp = home / (ident() + ".tmp")
    dest = home / (uid + "-" + str(time.time_ns()) + ".zip")
    try:
        with (
            db(uid) as c,
            zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z,
        ):
            c.execute("begin")
            data = {"owner": uid, "v": 1}
            for table in ["checks", "sent"]:
                data[table] = [
                    dict(x)
                    for x in c.execute("select * from " + table + " order by rowid")
                ]
            # Revision tokens are regenerated on every restore, never reused.
            for row in data['checks']:
                row.pop('rev', None)
            raw = json.dumps(data, ensure_ascii=False, separators=(',',':')).encode()
            expected = {row['pic'] for row in data['checks'] if row['pic']}
            if len(raw) > 64000000:
                raise ValueError("حجم داده متنی بیش از ظرفیت بازیابی است؛ پشتیبان کامل سرور تهیه کنید.")
            prior = archives(uid)
            if prior:
                try:
                    with zipfile.ZipFile(prior[0]) as prev:
                        if (
                            prev.read("signature") == sign(raw).encode()
                            and prev.read('data.json') == raw
                            and sorted(prev.namelist()) == sorted(['data.json','signature',*expected])
                            and all(digest(prev.read(h)) == h for h in expected)
                        ):
                            os.link(prior[0], dest)
                            for path in archives(uid)[12:]:
                                path.unlink(missing_ok=True)
                            return dest
                except (OSError, KeyError, zipfile.BadZipFile, RuntimeError, EOFError, zlib.error):
                    pass
            z.writestr("data.json", raw)
            z.writestr("signature", sign(raw))
            for h, b in c.execute("select hash,original from pics"):
                if h not in expected: continue
                if digest(b) != h: raise ValueError('تصویر اصلی ناسالم است.')
                expected.remove(h)
                z.writestr(h, b, zipfile.ZIP_STORED)
            if expected: raise ValueError('تصویر اصلی پیدا نشد.')
        tmp.replace(dest)
        for path in archives(uid)[12:]:
            path.unlink(missing_ok=True)
        return dest
    finally:
        tmp.unlink(missing_ok=True)


def restore(uid, file, protect=False, chat=None):
    try:
        with zipfile.ZipFile(file) as z:
            if (
                z.getinfo("data.json").file_size > 64000000
                or z.getinfo("signature").file_size != 64
            ):
                raise ValueError()
            raw = z.read("data.json")
            if not hmac.compare_digest(sign(raw).encode(), z.read("signature")):
                raise ValueError()
            data = json.loads(raw)
            if data["owner"] != uid or data["v"] != 1:
                raise ValueError()
            pics = set(x["pic"] for x in data["checks"] if x["pic"])
            if sorted(z.namelist()) != sorted(["signature", "data.json", *pics]):
                raise ValueError()
            for h in pics:
                if z.getinfo(h).file_size > 12 * 1024**2 or digest(z.read(h)) != h:
                    raise ValueError()
            with db(uid) as c:
                c.execute("begin immediate")
                if protect:
                    # WAL readers can snapshot the last commit under this writer lock.
                    backup(uid)
                if chat is not None and user(uid)['chat'] != chat:
                    raise ValueError()
                c.execute("delete from submissions")
                c.execute("delete from checks")
                c.execute("delete from pics")
                for h in pics:
                    b = z.read(h)
                    c.execute("insert into pics values(?,?,?)", (h, b, photo(b)))
                for table in ["checks", "sent"]:
                    for x in data[table]:
                        if table == "checks":
                            x["rev"] = ident()
                        c.execute(
                            "insert into "
                            + table
                            + "("
                            + ",".join(x)
                            + ") values("
                            + ",".join(":" + k for k in x)
                            + ")",
                            x,
                        )
                for table in ('checks','sent'):
                    if one(c,'select count(*) from '+table)[0] != len(data[table]):
                        raise ValueError()
                if one(c,'pragma foreign_key_check') or one(c, "pragma integrity_check")[0] != "ok":
                    raise ValueError()
    except Exception as e:
        raise ValueError(
            "بازیابی انجام نشد؛ فایل، امضا، حساب و فضای دیسک را بررسی کنید."
        ) from e


def daily_pref(uid):
    with db() as c:
        return one(c, 'select * from daily where uid=?',uid)


def configure_daily(uid, chat, hour, enabled, archive=False):
    hour=norm(hour)
    if not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',hour):
        raise ValueError('ساعت را به شکل ۰۸:۳۰ وارد کنید.')
    with db() as c:
        c.execute('begin immediate')
        if not chat or not one(c,'select 1 from users where id=? and chat=?',uid,chat):
            raise ValueError('ابتدا ربات را به حساب خود متصل کنید.')
        c.execute('insert into daily(uid,at,enabled,archive) values(?,?,?,?) on conflict(uid) do update set at=excluded.at,enabled=excluded.enabled,archive=excluded.archive', (uid,hour,int(enabled),int(enabled and archive)))
