import zlib, pyzipper
from contextvars import ContextVar
trial_dir=ContextVar("trial_dir", default=None)
from contextlib import nullcontext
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


from functools import lru_cache
@lru_cache(maxsize=2048)
def day_number(s):
    return jd.date(*map(int,s.split('/'))).togregorian().toordinal()

def days(s):
    return day_number(s)-now().date().toordinal()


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
    c = sqlite3.connect((trial_dir.get() or home) / ((uid or "accounts") + ".db"), timeout=20)
    c.row_factory = sqlite3.Row
    c.execute("pragma foreign_keys=on")
    c.execute("pragma journal_mode=wal")
    c.create_aggregate("exact_sum", 1, Exact)
    c.create_function("norm", 1, norm)
    try:
        version = c.execute("pragma user_version").fetchone()[0]
        if version in (26,27,28,29,30,31):
            pass
        elif version == (25 if uid is None else 23):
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
        if version not in (26,27,28,29,30,31):
            if uid is None:
                c.executescript("""begin immediate;
                create table if not exists sessions(sid text primary key,uid text,dev text,seen int,ver int);
                create index if not exists sess_owner on sessions(uid);
                create table if not exists prefs(uid text primary key,otp int default 0, idle int default 15);
                create table if not exists events(uid text,ts text,action text,info text);
                create index if not exists event_owner on events(uid);
                create table if not exists passkeys(uid text,cred blob unique);
                create table if not exists grants(uid text primary key,chat int,until int);
                create trigger if not exists drop_grant after update of chat,ver on users begin delete from grants where uid=old.id; end;
                create table if not exists pushes(endpoint text primary key,uid text,sub text,sid text);
                create table if not exists notified(uid text,day text,primary key(uid,day));
                create trigger if not exists drop_push after delete on sessions begin delete from pushes where sid=old.sid; end;
                create trigger if not exists reset_push after update of ver on users begin delete from pushes where uid=old.id; end;
                create table if not exists config(k text primary key,v blob);
                create table if not exists challenges(k text primary key,until int);
                pragma user_version=26; commit;""")
            else:
                c.executescript("""begin immediate;
                create table if not exists trash(id text primary key,ts int,payload text);
                create table if not exists files(cid text,hash text,primary key(cid,hash));
                create table if not exists stars(cid text primary key);
                create table if not exists filters(name text primary key,value text);
                create table if not exists batches(k text primary key);
                pragma user_version=26; commit;""")
        if uid and not c.execute("select 1 from sqlite_master where name='exchanges'").fetchone():
            version=26
            c.executescript("""begin immediate;
            create table if not exists exchanges(id text primary key,ts text,reason text,original text,children text);
            create unique index if not exists prior_say on exchanges(json_extract(original,'$.sayad')) where json_extract(original,'$.sayad')!='';
            create table if not exists options30(k text primary key,v text);
            create table if not exists follow(cid text primary key references checks(id) on delete cascade,due text,at integer,n integer,muted integer);
            create trigger if not exists reset_follow after update of due,status on checks when new.due!=old.due or new.status!=old.status begin delete from follow where cid=old.id;end;
            commit;""")
        if version not in (27,28,29,30,31):
            indexes = ("""
            create index if not exists checks_summary on checks(kind,status,amount);
            create index if not exists due_reverse on checks(due desc);
            create index if not exists next_reverse on checks(status,due desc);
            create index if not exists file_image on files(hash);
            create index if not exists issued_order on checks(issued);
            create index if not exists follow_schedule on follow(at) where at>0 and not muted;
            """ if uid else """
            create index if not exists limit_expiry on limits(until);
            create index if not exists session_expiry on sessions(seen);
            create index if not exists code_expiry on codes(expires);
            """)
            c.executescript('begin immediate;'+indexes+'pragma user_version=27; commit;')
        if not uid and version not in (30,31):
            c.executescript('begin immediate;create table if not exists greetings(uid text primary key references users(id) on delete cascade,method text,tries integer,due integer);create index if not exists greeting_due on greetings(due);pragma user_version=30;commit;')
        if not uid and version!=31:
            c.executescript("""begin immediate;
              create table if not exists notices422(id integer primary key,uid text not null references users(id) on delete cascade, payload blob not null, tries integer default 0, due integer not null);
              create index if not exists ready422 on notices422(due);pragma user_version=31;commit;""")
        if uid and version not in (28,29):
            c.execute('begin immediate')
            if not any(x[1]=='bank' for x in c.execute('pragma table_info(checks)')):
                c.execute("alter table checks add column bank text not null default ''")
            c.execute('create index if not exists bank_idx on checks(bank)')
            c.execute("create index if not exists past_pic on exchanges(json_extract(original,'$.pic'))")
            c.execute("create index if not exists bin_pic on trash(json_extract(payload,'$.row.pic'))")
            c.execute('create index if not exists person_sum on checks(person,amount,id)')
            fields=['num','sayad','person','phone','project','recipient','bank']
            expr=lambda prefix:'||char(31)||'.join('norm('+prefix+x+')' for x in fields)
            for name in ('search_add','search_edit'):c.execute('drop trigger if exists '+name)
            c.execute(f"create trigger search_add after insert on checks begin insert or replace into lookup values(new.id,{expr('new.')}); end")
            c.execute(f"create trigger search_edit after update of {','.join(fields)} on checks begin update lookup set value={expr('new.')} where cid=new.id; end")
            c.execute('pragma user_version=28');c.commit()
        if uid and version!=29:
            c.executescript("""begin immediate;
            create table if not exists pledges(id text primary key,num text,kind text,person text,contract text,reason text,amount integer,issued text,due text,pic text,returned text,receipt text,alarm int,notified text,rev text);
            create index if not exists due41 on pledges(returned,due);
            create unique index if not exists active41 on pledges(num,person) where returned='';
            create table if not exists parts(id text primary key,cid text,amount integer,ts text);
            create index if not exists part41 on parts(cid);
            pragma user_version=29;commit;""")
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


class PhotoError(ValueError):pass

def photo(b):
    """One canonical WebP per upload. Never transcode during ordinary backup."""
    try:
        if not b:raise PhotoError('فایل تصویر خالی است؛ عکس را دوباره انتخاب کنید.')
        if len(b)>12*1024**2:raise PhotoError('حجم تصویر باید حداکثر ۱۲ مگابایت باشد.')
        if b[4:8]==b'ftyp':raise PhotoError('این عکس فشردهٔ گوشی مستقیماً خوانده نمی‌شود. آن را به JPEG تبدیل کنید.')
        with Image.open(io.BytesIO(b),formats=['JPEG','PNG','WEBP']) as src:
            if src.width*src.height>24000000 or max(src.size)>16000:raise PhotoError('ابعاد تصویر بیش از حد است؛ تصویر را به زیر ۲۴ مگاپیکسل کاهش دهید.')
            if getattr(src,'is_animated',False):raise PhotoError('تصویر متحرک پشتیبانی نمی‌شود.')
            # Preserve sharp small scans; avoid a second lossy generation on re-upload.
            if (src.format=='WEBP' and max(src.size)<=2400 and not src.has_transparency_data
                and not any(src.info.get(k) for k in ('exif','xmp','icc_profile'))
                and len(b)<=max(256000,src.width*src.height//2)
                and b[12:16] in (b'VP8 ',b'VP8L') and int.from_bytes(b[16:20],'little')+20 in (len(b),len(b)-1)):
                src.load();return b
            edge=2400 if min(src.size)*2<max(src.size) else 2200
            src.thumbnail((edge,edge),Image.Resampling.LANCZOS,reducing_gap=2)
            im=ImageOps.exif_transpose(src)
            if im.has_transparency_data:
                layer=im.convert('RGBA');im=Image.new('RGB',layer.size,'white')
                im.paste(layer,mask=layer.getchannel('A'))
            elif im.mode!='RGB':im=im.convert('RGB')
            im.info.clear()
            # Few-colour scans and line art can be both lossless and very small.
            flat=im.getcolors(32) is not None
            out=io.BytesIO()
            im.save(out,'WEBP',lossless=flat,quality=65 if flat else (88 if max(im.size)<1600 else 80),method=3)
            result=out.getvalue()
            if len(result)>12*1024**2:raise ValueError()
            return result
    except PhotoError:raise
    except Exception:
        raise ValueError('فایل خوانده نشد؛ یک عکس سالم JPEG، PNG یا WebP انتخاب کنید.')


def store_photo(c,blob):
    key=digest(blob)
    c.execute('insert or ignore into pics(hash,original,preview) values(?,?,NULL)',(key,blob))
    return key


def save(uid, f, cid=None, image=None, extra=(), drop=(), conn=None, warnings=None, prepared=None, prepared_extra=None):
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
        bank=100, num=40, sayad=16, person=100, phone=15, project=100, note=1500, recipient=100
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
    preview = prepared or (photo(image) if image is not None else None)
    extras=prepared_extra if prepared_extra is not None else [photo(b) for b in extra]
    with (nullcontext(conn) if conn else db(uid)) as c:
        if not conn: c.execute("begin immediate")
        if not cid and f.get("submission"):
            key = f["submission"]
            if not re.fullmatch("[a-f0-9]{32}", key):
                raise ValueError("شناسه فرم معتبر نیست.")
            prior = one(c, "select cid from submissions where key=?", key)
            if prior:
                if not one(c,'select 1 from checks where id=?',prior[0]):
                    raise ValueError('فرم قبلاً ثبت شده و چک دیگر فعال نیست. فهرست را تازه کنید.')
                return prior[0]
        old = one(c, "select * from checks where id=?", cid)
        if cid and one(c,'select coalesce(sum(amount),0) from parts where cid=?',cid)[0]>=r['amount']:raise ValueError('مبلغ باید بیشتر از مجموع تسویه‌های جزئی باشد.')
        if cid and (not old or old["rev"] != f.get("rev")):
            raise ValueError("رکورد تغییر کرده است. فهرست را تازه کنید.")
        r.update(
            id=cid or ident(), pic=old["pic"] if old and not f.get("remove") else None
        )
        if not cid and f.get("submission"):
            c.execute("insert into submissions values(?,?)", (key, r["id"]))
        if preview:r['pic']=store_photo(c,preview)
        if r['sayad'] and (one(c,"select 1 from exchanges where json_extract(original,'$.sayad')=?",r['sayad']) or one(c,'select 1 from checks where sayad=? and id<>?',r['sayad'],r['id'])):raise ValueError('شناسه صیادی تکراری است.')
        if old and (r['amount']!=old['amount'] or r['kind']!=old['kind']) and parent_of(c,cid):raise ValueError('مبلغ و جهت چک جایگزین برای حفظ تراز ثابت است.')
        if warnings is not None: warnings.extend(inspect_row(c,r,old))
        h = json.loads(old["history"]) if old else []
        if not old or any(old[k] != r[k] for k in ["status", "recipient", "due"]):
            when = date(f.get("changed") or today())
            comment = f.get("reason", "").strip()
            if len(comment) > 500:
                raise ValueError("توضیح حداکثر ۵۰۰ نویسه است.")
            if when > today():
                raise ValueError("تاریخ تغییر نمی‌تواند در آینده باشد.")
            if old and old['due']!=r['due']:
                comment='تغییر موعد از '+fa(old['due'])+' به '+fa(r['due'])+' • '+comment
                c.execute('delete from sent where cid=?',(cid,))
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
        for hsh in drop:
            c.execute('delete from files where cid=? and hash=?',(r['id'],hsh))
        for b in extras:
            key=store_photo(c,b)
            if key==r['pic']:continue
            c.execute('insert or ignore into files values(?,?)',(r['id'],key))
        c.execute('delete from files where cid=? and hash=?',(r['id'],r['pic']))
        if one(c,'select count(*) from files where cid=?',r['id'])[0]>5: raise ValueError('حداکثر پنج تصویر تکمیلی مجاز است.')
        if not conn and (drop or (old and old["pic"]!=r["pic"])): clean(c)
        return r["id"]


def clean(c):
    c.execute("""delete from pics where not exists(select 1 from pledges where pic=pics.hash or receipt=pics.hash) and not exists(select 1 from checks where pic=pics.hash)
            and not exists(select 1 from files where files.hash=pics.hash)
            and not exists(select 1 from exchanges where json_extract(original,'$.pic')=pics.hash) and not exists(select 1 from trash where json_extract(payload,'$.row.pic')=pics.hash)""")


def get(uid, cid):
    with db(uid) as c:
        return one(c, "select * from checks where id=?", cid)


def totals_query(c, sql, args=()):
    # SQLite SUM is exact for integers; on overflow redo with Python integers.
    try:
        return c.execute(sql.replace('exact_sum(', 'sum('),args).fetchall()
    except sqlite3.OperationalError as error:
        if 'integer overflow' not in str(error):raise
        return c.execute(sql,args).fetchall()


def directory(uid,key):
    if key not in ('person','project'):raise ValueError('گروه نامعتبر')
    phone = "substr(max(case when phone!='' then printf('%020d',rowid)||phone end),21)" if key=='person' else "''"
    with db(uid) as c:
        rows_=totals_query(c,f"""select {key},count(*),{phone},
          exact_sum(case when kind=? then amount else 0 end),
          exact_sum(case when kind=? then amount else 0 end)
          from checks where {key}!='' group by {key} order by max(rowid) desc""",kinds)
    return {name:dict(count=n,phone=tel or '',incoming=int(a),outgoing=int(b)) for name,n,tel,a,b in rows_}


def quota(key,n,period):
    # Single-writer transaction shared across Gunicorn workers and the bot.
    k=sign(('quota:'+key).encode());t=int(time.time())
    with db() as c:
        c.execute('begin immediate')
        c.execute('delete from limits where until<=?',(t,))
        v=one(c,'select n,until from limits where k=?',k)
        if v and v[0]>=n:return max(1,v[1]-t)
        c.execute('insert into limits values(?,1,?) on conflict(k) do update set n=n+1',(k,t+period))
    return 0


def rows(uid, f, page=None, size=40, filter_names=None):
    q = "select * from checks where 1"
    if f.get("star"): q+=" and id in (select cid from stars)"
    p = []
    for k in ["id", "kind", "status", "person", "project", "recipient", "bank", "sayad", "num"]:
        if f.get(k):
            q += " and " + k + "=?"
            p.append(norm(f[k]) if k in ["sayad", "num"] else f[k].strip())
    term=norm(f.get('q',''))
    if term and page is None:
        q += ' and id in (select cid from lookup where instr(value,?)>0)'
        p.append(term)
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
            if filter_names is not None:filter_names.extend(c.execute('select * from filters order by name'))
            if term:
                # Reuse hits for the exact totals and the page, in one read snapshot.
                c.execute('create temp table hits as select cid from lookup where instr(value,?)>0',(term,))
                q+=' and id in (select cid from hits)'
            sums = totals_query(c,q.replace('select *', 'select kind,count(*),exact_sum(amount)')+' group by kind',p)
            count = sum(x[1] for x in sums)
            totals = {x[0]:int(x[2]) for x in sums}
            pages = max(1,(count+size-1)//size)
            page = max(1,min(page,pages))
            cols = 'id,rev,kind,amount,person,project,bank,num,sayad,status,due'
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


def change_trails(uid,records):
    # Only walk ancestry of the current account's selected rows, never sibling checks.
    parents={}
    with db(uid) as conn:
        for ex in conn.execute('select * from exchanges'):
            for child in json.loads(ex['children']):
                parents[child['id']]=(ex,child)
    groups=[]
    for index,row in enumerate(records,1):
        chain=[];seen=set();current=row
        while True:
            cid=current['id']
            if cid in seen:raise ValueError('ارتباط چک‌های تعویضی معتبر نیست.')
            seen.add(cid);block=[]
            for h in json.loads(current['history']):
                if len(h)<4:continue
                found=re.fullmatch(r'تغییر موعد از (\d{4}/\d{2}/\d{2}) به (\d{4}/\d{2}/\d{2}) • (تمدید • )?(.*)',h[3] or '',re.S)
                if found:
                    before,after,renew,reason=found.groups()
                    block.append(dict(title='تمدید سررسید' if renew else 'اصلاح موعد',at=h[4] if len(h)>4 else h[0],source=current['num'],before=before,after=after,reason=reason))
            chain.append(block)
            if cid not in parents:break
            ex,child=parents[cid];current=json.loads(ex['original'])
            chain.append([dict(title='تعویض چک',at=ex['ts'],source=current['num'],target=child['num'],before=current['due'],after=child['due'],reason=ex['reason'])])
        events=[e for block in reversed(chain) for e in block]
        if events:groups.append(dict(index=index,num=row['num'],events=events))
    return groups


def pdf(rs,uid=None,receipt=None,changes=''):
    if not rs:
        raise ValueError("چکی برای چاپ نیست.")
    trails=change_trails(uid,rs) if uid and changes in ('dates','full') else []
    return invoice_document(rs,option(uid,'brand') if uid else {},receipt,trails,changes=='full').write_pdf()


def invoice_document(rs,brand,receipt=None,trails=(),reasons=False):
    # Measure the actual localized running bands with the same fonts and paper width.
    from math import ceil
    template=tpl.get_template('bill.html')
    printed=stamp()
    def render(probe,top,bottom):
        html=template.render(trial=bool(trial_dir.get()),trails=trails,reasons=reasons,rs=rs,brand=brand,receipt=receipt,printed=printed,
                             probe=probe,top=top,bottom=bottom,**helpers)
        return HTML(string=html,base_url=str(root)+'/').render()
    bands=render(True,0,0).pages[0]._page_box.children[0].children[0].children
    top=ceil(bands[0].margin_height()+9*96/25.4)
    bottom=ceil(bands[1].margin_height()+16*96/25.4)
    return render(False,top,bottom)


def archives(uid):
    if not re.fullmatch('[0-9a-f]{32}',uid):raise ValueError()
    return sorted((p for p in (trial_dir.get() or home).glob(uid + "-*.zip") if re.fullmatch(uid+r'-[0-9]+\.zip',p.name) and not p.is_symlink()), reverse=True)


def zip_enabled(uid):
    with db() as c:
        return not one(c,'select 1 from mute_zip where uid=?',uid)


def backup(uid, notify=True, *, safety=False):
    u = user(uid) if notify else None
    path = build_zip(uid,safety=safety)
    if u and u['chat'] and env('BOT_TOKEN'):
        with db() as c:
            c.execute("insert into outbox(name,uid,chat,due) select ?,id,chat,0 from users where id=? and chat=? and not exists(select 1 from mute_zip where uid=users.id)", (path.name,uid,u['chat']))
    return path


def archive_zip(uid,file,write=False):
    z=pyzipper.AESZipFile(file,'w' if write else 'r',compression=pyzipper.ZIP_DEFLATED,compresslevel=5)
    z.setpassword(sign(('archive-v26:'+uid).encode()).encode())
    if write: z.setencryption(pyzipper.WZ_AES,nbits=256)
    return z


def image_keys(data):
    return {x[k] for x in data.get("pledges",[]) for k in ("pic","receipt") if x[k]} | {json.loads(x['original'])['pic'] for x in data.get('exchanges',[]) if json.loads(x['original'])['pic']} | {r['pic'] for r in data['checks'] if r['pic']} | {r['hash'] for r in data.get('files',[])} | {json.loads(r['payload'])['row']['pic'] for r in data.get('trash',[])} - {None}


import fcntl,tempfile
@contextmanager
def pool_lock(uid):
    if not re.fullmatch('[0-9a-f]{32}',uid):raise ValueError()
    folder=home/('pool-'+uid);folder.mkdir(exist_ok=True,mode=0o700)
    with (folder/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        yield folder

def manifest(uid,path):
    with archive_zip(uid,path) as z:
        raw=z.read('data.json')
        if not hmac.compare_digest(sign(raw).encode(),z.read('signature')):raise ValueError('امضای نسخه معتبر نیست.')
        data=json.loads(raw)
        if data['owner']!=uid:raise ValueError()
        return raw,{data.get('packed',{}).get(h,h) for h in image_keys(data)},'pool41' in z.namelist()

def chunk(uid,path,h):
    try:
        with archive_zip(uid,path) as z:b=z.read(h)
    except (OSError,KeyError,RuntimeError,pyzipper.BadZipFile) as exc:
        raise ValueError('فایل تصویر پشتیبان در دسترس نیست یا آسیب دیده است. نسخه دیگری را بررسی کنید.') from exc
    if digest(b)!=h:raise ValueError('تصویر پشتیبان آسیب دیده است.')
    return b

def prune_locked(uid,folder):
    paths=archives(uid);needed=set()
    for path in paths[:3]:
        _,keys,pooled=manifest(uid,path)
        if pooled:
            for h in keys-needed:
                chunk(uid,folder/h,h)
            needed.update(keys)
        else:
            for h in keys:chunk(uid,path,h)
    for path in paths[3:]:path.unlink(missing_ok=True)
    for p in folder.iterdir():
        if re.fullmatch('[a-f0-9]{64}|[a-f0-9]{32}\\.tmp',p.name) and p.name not in needed:p.unlink(missing_ok=True)

def export_zip(uid,path):
    path=Path(path)
    with pool_lock(uid) as folder:
        if path not in archives(uid):raise ValueError('این نسخه دیگر موجود نیست.')
        raw,keys,pooled=manifest(uid,path)
        if not pooled:return path.open('rb')
        out=tempfile.TemporaryFile(dir=folder)
        try:
            with archive_zip(uid,out,True) as z:
                z.writestr('data.json',raw);z.writestr('signature',sign(raw))
                for h in keys:z.writestr(h,chunk(uid,folder/h,h),zipfile.ZIP_STORED)
            out.seek(0);return out
        except Exception:out.close();raise

def build_zip(uid,*,safety=False):
    with pool_lock(uid) as folder:
        tmp=folder/(ident()+'.tmp');dest=home/(uid+'-'+str(time.time_ns())+'.zip')
        try:
            with db(uid) as c:
                c.execute('begin');data={'owner':uid,'v':1}
                for table in ['checks','sent','files','trash','stars','filters','exchanges','options30','follow','submissions','batches','pledges','parts']:
                    data[table]=[dict(x) for x in c.execute('select * from '+table+' order by rowid')]
                for row in data['checks']:row.pop('rev',None)
                expected=image_keys(data);packed={}
                if not safety:
                    for h,b in c.execute('select hash,preview from pics where length(original)>length(preview)+1024'):
                        if h in expected:packed[h]=digest(b)
                    if packed:data.update(v=2,packed=packed)
                if data['pledges'] or data['parts']:data['v']=3
                raw=json.dumps(data,ensure_ascii=False,separators=(',',':')).encode()
                if len(raw)>64000000:raise ValueError('حجم داده بیش از ظرفیت بازیابی است.')
                for source in expected:
                    h=packed.get(source,source);target=folder/h
                    if target.exists():
                        try:chunk(uid,target,h);continue
                        except Exception:pass
                    col='preview' if source in packed else 'original'
                    b=one(c,'select '+col+' from pics where hash=?',source)[0]
                    if digest(b)!=h:raise ValueError('تصویر اصلی ناسالم است.')
                    with archive_zip(uid,tmp,True) as z:z.writestr(h,b,zipfile.ZIP_STORED)
                    chunk(uid,tmp,h);tmp.replace(target)
            previous=archives(uid)
            if previous:
                try:prior=manifest(uid,previous[0])[0]
                except Exception:prior=None
                if prior==raw:
                    os.link(previous[0],dest);prune_locked(uid,folder);return dest
            with archive_zip(uid,tmp,True) as z:
                z.writestr('data.json',raw);z.writestr('signature',sign(raw))
                if expected:z.writestr('pool41','1')
            manifest(uid,tmp);tmp.replace(dest);prune_locked(uid,folder);return dest
        finally:tmp.unlink(missing_ok=True)

def restore(uid, file, protect=False, chat=None):
    if isinstance(file,(str,Path)) and Path(file).resolve() in archives(uid):
        with export_zip(uid,Path(file).resolve()) as stream:return restore(uid,stream,protect,chat)
    try:
        with archive_zip(uid,file) as z:
            if (
                z.getinfo("data.json").file_size > 64000000
                or z.getinfo("signature").file_size != 64
            ):
                raise ValueError()
            raw = z.read("data.json")
            if not hmac.compare_digest(sign(raw).encode(), z.read("signature")):
                raise ValueError()
            data = json.loads(raw)
            if data["owner"] != uid or data["v"] not in (1,2,3):
                raise ValueError()
            packed=data.get('packed',{})
            originals=image_keys(data)
            pics={packed.get(h,h) for h in originals}
            if sorted(z.namelist()) != sorted(["signature", "data.json", *pics]):
                raise ValueError()
            # Retain at most 12 MiB of verified bytes locally to avoid decrypting twice.
            verified={};remaining=12*1024**2
            for h in pics:
                if z.getinfo(h).file_size>12*1024**2:raise ValueError()
                blob=z.read(h)
                if digest(blob)!=h:raise ValueError()
                if len(blob)<=remaining:
                    verified[h]=blob;remaining-=len(blob)
                del blob
            with db(uid) as c:
                c.execute("begin immediate")
                if protect:
                    # WAL readers can snapshot the last commit under this writer lock.
                    backup(uid,safety=True)
                if chat is not None and user(uid)['chat'] != chat:
                    raise ValueError()
                c.execute("delete from submissions")
                c.execute("delete from batches")
                c.execute("delete from checks")
                for t in ("files","trash","stars","filters","exchanges","options30","follow","pledges","parts"): c.execute("delete from "+t)
                # Keep byte-identical originals when available in this same account.
                mapping={};available=set()
                for h in originals:
                    local=one(c,'select original from pics where hash=?',h)
                    if local and digest(local[0])==h:available.add(h)
                    else:mapping[h]=packed.get(h,h)
                def remap(r):r['pic']=mapping.get(r['pic'],r['pic'])
                for r in data.get('pledges',[]):
                    remap(r);r['rev']=ident();r['receipt']=mapping.get(r['receipt'],r['receipt'])
                for r in data['checks']:remap(r)
                for r in data.get('files',[]):r['hash']=mapping.get(r['hash'],r['hash'])
                for table,key in [('trash','payload'),('exchanges','original')]:
                    for item in data.get(table,[]):
                        value=json.loads(item[key]);remap(value['row'] if table=='trash' else value)
                        item[key]=json.dumps(value,ensure_ascii=False)
                data['files']=list({(r['cid'],r['hash']):r for r in data.get('files',[])}.values())
                previews=set(packed.values())
                for h in set(mapping.values())-available:
                    b=verified.pop(h,None)
                    if b is None:
                        b=z.read(h)
                        if digest(b)!=h:raise ValueError()
                    if h in previews or (b[:4]==b'RIFF' and b[8:12]==b'WEBP'):
                        with Image.open(io.BytesIO(b),formats=['WEBP']) as im:
                            if im.width*im.height>24000000 or im.is_animated:raise ValueError()
                            im.load()
                            preview=None if max(im.size)<=2400 and not im.info.get('exif') else photo(b)
                    else:preview=photo(b)
                    c.execute('insert or replace into pics values(?,?,?)',(h,b,preview))
                for table in ["checks", "sent", "files", "trash", "stars", "filters", "exchanges", "options30", "follow", "submissions", "batches", "pledges", "parts"]:
                    for x in data.get(table,[]):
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
                sweep(c);clean(c)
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


def audit(uid,event,info=''):
    with db() as d:
        d.execute('insert into events values(?,?,?,?)',(uid,stamp(),event,info[:160]))
        d.execute('delete from events where uid=? and rowid not in (select rowid from events where uid=? order by rowid desc limit 500)',(uid,uid))


def sweep(c,cid=None):
    where,args=('ts<=?',(int(time.time())-2592000,)) if cid is None else ('id=?',(cid,))
    if not one(c,'select 1 from trash where '+where,*args):return
    for t in ('files','stars','submissions','parts'):
        c.execute('delete from '+t+' where cid in(select id from trash where '+where+')',args)
    c.execute('delete from trash where '+where,args)
    clean(c)


def to_trash(uid,cid,rev):
    with db(uid) as c:
        c.execute('begin immediate')
        r=one(c,'select * from checks where id=? and rev=?',cid,rev)
        if not r:return False
        data=dict(row=dict(r),sent=[list(x) for x in c.execute('select * from sent where cid=?',(cid,))])
        c.execute('insert into trash values(?,?,?)',(cid,int(time.time()),json.dumps(data,ensure_ascii=False)))
        c.execute('delete from checks where id=?',(cid,))
    return True


def undo(uid,cid,rev=None):
    with db(uid) as c:
        c.execute('begin immediate');sweep(c)
        x=one(c,'select payload from trash where id=?',cid)
        if not x: raise ValueError('این چک دیگر قابل بازیابی نیست.')
        data=json.loads(x[0]);r=data['row']
        if rev and rev!=r['rev'] or one(c,'select 1 from exchanges where id=?',cid):raise ValueError('نسخه حذف‌شده تغییر کرده است.')
        r['rev']=ident()
        if r['sayad'] and one(c,"select 1 from exchanges where json_extract(original,'$.sayad')=?",r['sayad']):raise ValueError('صیادی در سوابق تعویض استفاده شده است.')
        try:c.execute('insert into checks('+','.join(r)+') values('+','.join(':'+k for k in r)+')',r)
        except sqlite3.IntegrityError:raise ValueError('شماره صیادی قبلاً ثبت شده است. ابتدا تداخل را رفع کنید.')
        c.executemany('insert into sent values(?,?,?)',data['sent'])
        c.execute('delete from trash where id=?',(cid,))


def reminders(uid):
    result=[]
    with db(uid) as c:
        for r in c.execute('select id,num,due,person,alerts from checks where status=? and due<=? order by due desc',(statuses[0],jal(now()+jd.timedelta(days=7)))):
            n=days(r['due'])
            if n<0 or str(n) in r['alerts'].split(','):result.append((r,n))
    return result


def push_key():
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives import serialization as ser
    import base64
    with db() as c:
        c.execute('begin immediate');entry=one(c,"select v from config where k='vapid'")
        if entry:key=ser.load_pem_private_key(entry[0],None)
        else:
            key=ec.generate_private_key(ec.SECP256R1());c.execute("insert into config values('vapid',?)",(key.private_bytes(ser.Encoding.PEM,ser.PrivateFormat.PKCS8,ser.NoEncryption()),))
    enc=lambda x:base64.urlsafe_b64encode(x).rstrip(b'=').decode()
    return enc(key.private_numbers().private_value.to_bytes(32,'big')),enc(key.public_key().public_bytes(ser.Encoding.X962,ser.PublicFormat.UncompressedPoint))

# Calendar snapshot: python-holidays IR 0.111, 2020-2037. Lunar dates are estimates.
calendar30=json.loads((root/'templates/holidays.json').read_text())
def inspect_row(c,r,old=None):
    out=[];cid=r['id']
    if not old or any(old[k]!=r[k] for k in ('person','num','amount')):
        if one(c,'select 1 from checks where num=? and amount=? and norm(person)=? and id<>?',r['num'],r['amount'],norm(r['person']),cid):out.append('همین شماره، مبلغ و طرف حساب قبلاً ثبت شده است.')
        n,total=totals_query(c,'select count(*),exact_sum(amount) from checks where person=? and id<>?',(r['person'],cid))[0]
        if n and r['amount']*n>=10*int(total):out.append('مبلغ دست‌کم ۱۰ برابر میانگین این شخص است؛ تعداد صفرها را بررسی کنید.')
    if not old or old['due']!=r['due']:
        dt=jd.date(*map(int,r['due'].split('/'))).togregorian()
        if r['due']<today():out.append('سررسید گذشته است.')
        if str(dt) in calendar30 or dt.weekday()==4:out.append('احتمال تعطیلی: '+calendar30.get(str(dt),'جمعه'))
    if r['pic'] and (not old or old['pic']!=r['pic']) and one(c,"select 1 from checks where pic=? and id<>? union all select 1 from files where hash=? and cid<>? union all select 1 from exchanges where json_extract(original,'$.pic')=?",r['pic'],cid,r['pic'],cid,r['pic']):out.append('همین تصویر قبلاً استفاده شده است.')
    return ['شماره '+fa(r['num'])+' • '+x for x in out]

class Review(ValueError):
    def __init__(self,items,key):
        self.key=key
        super().__init__('\n'.join(items[:12])+ ('\nو '+fa(len(items)-12)+' هشدار دیگر' if len(items)>12 else ''))

def verify_review(uid,items,ack,form):
    if not items:return
    key=sign(json.dumps([uid,items,dict(form)],sort_keys=True,default=str).encode())
    if key!=ack:raise Review(items,key)

def option(uid,k):
    with db(uid) as c:r=one(c,'select v from options30 where k=?',k)
    return json.loads(r[0]) if r else {}

def setoption(uid,k,d):
    with db(uid) as c:c.execute('insert or replace into options30 values(?,?)',(k,json.dumps(d,ensure_ascii=False)))

def parent_of(c,cid):
    return one(c,"select e.* from exchanges e,json_each(e.children) j where json_extract(j.value,'$.id')=?",cid)

def exchange(uid,cid,rev,reason,items,ack='',log_event=True):
    with db(uid) as check:
        if one(check,'select 1 from parts where cid=?',cid):raise ValueError('چک دارای تسویه جزئی است؛ تعویض مبلغ اسمی مجاز نیست.')
    if not reason.strip() or len(reason)>500 or not 1<=len(items)<=12:raise ValueError('دلیل و یک تا ۱۲ جایگزین لازم است.')
    items=[(data,photo(img) if img is not None else None) for data,img in items]
    with db(uid) as c:
        c.execute('begin immediate')
        r=one(c,'select * from checks where id=? and rev=?',cid,rev)
        if not r or r['status'] not in (statuses[0],statuses[2]):raise ValueError('فقط چک در جریان یا برگشتی با نسخه فعلی قابل تعویض است.')
        kids=[];warn=[];seen=set();forms=[]
        for data,img in items:
            f=dict(r);f.update(data);f.update(kind=r['kind'],status=statuses[0],recipient='',reason='جایگزین چک '+r['num'])
            for a in r['alerts'].split(','):f['a'+a]=1
            if norm(f['num']) in seen|{r['num']}:raise ValueError('شماره جایگزین‌ها باید متفاوت باشد.')
            seen.add(norm(f['num']));forms.append([data,digest(img) if img else ''])
            child=save(uid,f,prepared=img,conn=c,warnings=warn)
            kids.append(dict(one(c,'select id,num,sayad,person,issued,due,kind,amount,status,recipient,medium,owner,phone,note,project,bank from checks where id=?',child)))
        if sum(x['amount'] for x in kids)!=r['amount']:raise ValueError('جمع جایگزین‌ها باید دقیقاً برابر مبلغ اصلی باشد.')
        verify_review(uid,warn,ack,dict(rev=rev,forms=forms))
        c.execute('insert into exchanges values(?,?,?,?,?)',(cid,stamp(),reason,json.dumps(dict(r),ensure_ascii=False),json.dumps(kids,ensure_ascii=False)))
        c.execute('delete from checks where id=?',(cid,));c.execute('delete from stars where cid=?',(cid,))
    if log_event:audit(uid,'تعویض چک',cid)
    return kids

follow_defaults=dict(enabled=False,gap=3,limit=3,start=22,end=8)
def follow_config(uid):return {**follow_defaults,**option(uid,'follow')}
def silent(cfg,clock):
    a,b=cfg['start'],cfg['end'];h=clock.hour
    return a<=h<b if a<=b else h>=a or h<b

def snooze(uid,cid,op,custom='',rev=None):
    dt=now();ts=int(dt.timestamp());at=0
    if op in ('1','3','24'):at=ts+3600*int(op)
    elif op=='custom':
        try:
            day,hour=norm(custom).split();h,m=map(int,hour.split(':'));d=jd.date(*map(int,date(day).split('/'))).togregorian();at=int(dt.replace(year=d.year,month=d.month,day=d.day,hour=h,minute=m,second=0,microsecond=0).timestamp())
        except Exception:raise ValueError('نمونه زمان تهران: ۱۴۰۶/۰۱/۰۵ ۱۵:۳۰')
        if at<=ts:raise ValueError('زمان آینده را وارد کنید.')
    elif op not in ('stop','reset'):raise ValueError('زمان نامعتبر است.')
    with db(uid) as c:
        c.execute('begin immediate');r=one(c,'select * from checks where id=? and status=?',cid,statuses[0])
        if not r or rev and r['rev']!=rev:raise ValueError('وضعیت چک تغییر کرده است.')
        if op=='reset':c.execute('delete from follow where cid=?',(cid,))
        else:c.execute('insert or replace into follow values(?,?,?,?,?)',(cid,r['due'],at,0,int(op=='stop')))
    return 'یادآوری متوقف شد.' if op=='stop' else 'زمان‌بندی اصلی فعال شد.' if not at else 'یادآوری برای '+fa(jal(datetime.fromtimestamp(at,dt.tzinfo))+datetime.fromtimestamp(at,dt.tzinfo).strftime(' %H:%M'))+' تنظیم شد. ساعات سکوت رعایت می‌شود.'

def follow_time(x):
    if not x:return ''
    if x['muted']:return 'متوقف'
    if not x['at']:return 'پایان پیگیری'
    dt=datetime.fromtimestamp(x['at'],ZoneInfo('Asia/Tehran'));return fa(jal(dt)+dt.strftime(' %H:%M'))
def follow_list(uid):
    with db(uid) as c:return [(r,follow_time(r)) for r in c.execute('select * from follow join checks on cid=id order by at')]

def extend_due(uid,cid,f):
    old=get(uid,cid)
    if not old or old['status'] not in (statuses[0],statuses[2]):raise ValueError('این چک قابل تمدید نیست.')
    r=dict(old)
    due=date(f.get('due',''));reason=f.get('reason','').strip()
    if not reason or len(reason)>450:raise ValueError('دلیل تمدید را در حداکثر ۴۵۰ نویسه بنویسید.')
    if due<=r['due'] or due<today():raise ValueError('موعد باید بعد از سررسید قبلی و حداقل امروز باشد. دلیل تمدید ضروری است.')
    if f.get('rev')!=r['rev']:raise ValueError('چک تغییر کرده است. دوباره باز کنید.')
    r.update(rev=f['rev'],status=statuses[0],due=due,reason='تمدید • '+reason)
    for a in r['alerts'].split(','):r['a'+a]=1
    warn=[]
    with db(uid) as c:
        c.execute('begin immediate');save(uid,r,cid,conn=c,warnings=warn);verify_review(uid,warn,f.get('ack'),r)
