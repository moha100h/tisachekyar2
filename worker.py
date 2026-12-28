from core import *
import requests, logging, sys

log = logging.getLogger("tisa")
buttons = [
    ["دریافتی", "پرداختی"],
    ["نزدیک سررسید", "سررسید گذشته"],
    ["جستجو", "جستجوی صیادی"],
    ["گزارش", "فاکتور PDF"],
    ["گزارش روزانه", "پشتیبان‌گیری"],
    ["قطع اتصال"],
]
icons='📥 📤 ⏳ 🔴 🔍 🔢 📊 📄 🕘 🗂 🔌'.split()
labels={icon+' '+name:name for icon,name in zip(icons,sum(buttons,[]))}
styles=['success','primary',None,'danger',None,None,'primary',None,None,'success',None]
keys=[dict(text=k,**({'style':style} if style else {})) for k,style in zip(labels,styles)]
keyboard={'keyboard':[keys[i:i+2] for i in range(0,len(keys),2)],'resize_keyboard':True,'is_persistent':True,'input_field_placeholder':'انتخاب گزینه یا جست‌وجوی چک'}

def btn(text,data,style='primary'):
    return dict(text=text,callback_data=data,style=style)

def inline(*groups):
    return {'inline_keyboard':list(groups)}

# Short lived, account-bound references; search terms never enter callback data.
views={}
def remember(uid,chat,kind,value):
    ts=time.monotonic()
    while views and (len(views)>=2048 or next(iter(views.values()))[0]<=ts):
        views.pop(next(iter(views)))
    key=ident()[:20]
    views[key]=(ts+(90 if kind in ('unlink','apply') else 900),uid,chat,kind,value)
    return key

def recall(uid,chat,kind,key):
    item=views.get(key)
    if item and item[0]>time.monotonic() and item[1:4]==(uid,chat,kind):
        return item[4]

def listing(uid,chat,f,page=1,key=None,mid=None):
    rs,count,totals,page,pages=rows(uid,f,page,size=5)
    if not count: return tell(chat,'چکی با این مشخصات پیدا نشد. جست‌وجوی دیگری امتحان کنید.')
    title=f.get('kind') or {'late':'سررسید گذشته','near':'نزدیک سررسید'}.get(f.get('time'),'نتیجه جست‌وجو')
    text=[f'{title}  •  {fa(count)} چک  |  صفحه {fa(page)} از {fa(pages)}',f'جمع مبلغ: {money(sum(totals))} ریال']
    actions=[]
    for i,r in enumerate(rs,1):
        text.append('\n'+fa(i)+' • '+line(r))
        actions.append([btn(f"{fa(i)}  ·  {r['person'][:18]}  |  {fa(r['num'][:20])}",'show:'+r['id'],'success' if r['kind']==kinds[0] else 'primary')])
    if pages>1:
        key=key or remember(uid,chat,'page',f)
        actions.append([btn(label,f'page:{key}:{n}') for label,n in [('قبلی',page-1),('بعدی',page+1)] if 1<=n<=pages])
    if user(uid)['chat']!=chat: return
    menu=inline(*actions)
    body='\n'.join(text)
    if mid:
        try:
            return api('editMessageText',chat_id=chat,message_id=mid,text=body,reply_markup=json.dumps(menu,ensure_ascii=False))
        except RuntimeError:
            pass
    return tell(chat,body,menu)


def report(uid,chat):
    with db(uid) as c:
        stats=c.execute('select kind,status,count(*),exact_sum(amount) from checks group by kind,status').fetchall()
    if not stats: return tell(chat,'هنوز چکی ثبت نشده است.')
    out=['📊 چک‌یار تیسا  |  '+fa(today()),'مبلغ‌ها به ریال']
    for k in kinds+statuses:
        part=[x for x in stats if k in x[:2]]
        out.append(f'{k}: {fa(sum(x[2] for x in part))} چک • {money(sum(int(x[3]) for x in part))}')
    return tell(chat,'\n'.join(out),inline([btn('📥 دریافتی','list:0','success'),btn('📤 پرداختی','list:1')],[btn('⏳ نزدیک سررسید','list:2'),btn('معوق','list:3','danger')]))

def api(method, files=None, **data):
    r = requests.post(
        "https://api.telegram.org/bot" + os.environ["BOT_TOKEN"] + "/" + method,
        data=data,
        files=files,
        timeout=35,
    )
    if not r.ok:
        raise RuntimeError("Telegram HTTP " + str(r.status_code))
    return r.json()["result"]


def tell(chat, text, menu=keyboard):
    return api(
        "sendMessage",
        chat_id=chat,
        text=text,
        reply_markup=json.dumps(menu, ensure_ascii=False),
    )


def document(chat, name, b):
    return api("sendDocument", chat_id=chat, files={"document": (name, b)})


def line(r):
    return f"{r['kind']} | {r['person']} | {fa(r['num'])}\n{money(r['amount'])} ریال • {fa(r['due'])} • {r['status']}"


def handle(update):
    cb = update.get("callback_query")
    m = cb.get("message",{}) if cb else update.get("message", {})
    ch = m.get("chat", {})
    chat = ch.get("id")
    if ch.get("type") != "private" or chat != (cb or m).get("from", {}).get("id"):
        return
    if cb:
        api("answerCallbackQuery", callback_query_id=cb["id"])
    t = m.get("text", "").strip()
    t=labels.get(t,t)
    action = cb.get("data","") if cb else ""
    with db() as c:
        c.execute("begin immediate")
        u = one(c, "select * from users where chat=?", chat)
        if not cb and not u and t.startswith("/start "):
            c.execute(
                "update users set chat=?,pair=null where pair=? and expiry>? and chat is null",
                (chat, digest(t[7:].strip().encode()), int(time.time())),
            )
            u = one(c, "select * from users where chat=?", chat)
        if u and not cb:
            c.execute(
                "update users set mode=? where chat=?",
                (t if t in buttons[2] or t == "گزارش روزانه" else None, chat),
            )
    if not u:
        return tell(
            chat,
            "دستور اتصال را از تنظیمات چک‌یار تیسا بگیرید.",
            {"remove_keyboard": True},
        )
    uid = u["id"]
    if not cb and t in ('پشتیبان‌گیری','پشتیبانگیری','/backup'):
        state='فعال' if zip_enabled(uid) else 'خاموش'
        return tell(chat,'پشتیبان‌گیری  •  ارسال خودکار: '+state+'\nفایل شامل اطلاعات و عکس‌های چک‌هاست و رمزگذاری نشده است. تنظیم ارسال در پنل قرار دارد.',inline([btn('ساخت و دریافت بکاپ','vault:new','success')],[btn('بازگردانی نسخه قبلی','vault:list')]))
    if cb and action.startswith('vault:'):
        return vault(uid,chat,action[6:])
    mode = u["mode"]
    f = {}
    if cb:
        op, _, cid = action.partition(":")
        if op=='page':
            key,_,n=cid.partition(':')
            query=recall(uid,chat,'page',key)
            if not query or not re.fullmatch('[0-9]{1,9}',n):
                return tell(chat,'مهلت مرور تمام شد. فهرست را دوباره باز کنید.')
            return listing(uid,chat,query,int(n),key,m.get('message_id'))
        if op=='list' and cid in ('0','1','2','3'):
            return listing(uid,chat,[{'kind':kinds[0]},{'kind':kinds[1]},{'time':'near'},{'time':'late'}][int(cid)])
        if op in ('unlink','cancel'):
            if not recall(uid,chat,'unlink',cid): return tell(chat,'این درخواست دیگر معتبر نیست.')
            views.pop(cid,None)
            if op=='cancel': return tell(chat,'اتصال حفظ شد.')
            with db() as c:
                c.execute('update users set chat=null,pair=null,mode=null where id=? and chat=?',(uid,chat))
            return tell(chat,'اتصال قطع شد.',{'remove_keyboard':True})
        if op=='clock' and cid in ('08:00','12:00','18:00','off'):
            d=daily_pref(uid)
            configure_daily(uid,chat,cid if cid!='off' else (d['at'] if d else '08:00'),cid!='off',bool(d and d['archive']))
            with db() as c: c.execute('update users set mode=null where id=? and chat=?',(uid,chat))
            return tell(chat,'گزارش روزانه خاموش شد.' if cid=='off' else 'گزارش روزانه ساعت '+fa(cid)+' به وقت تهران فعال شد.')
        if op not in ('show','pdf','pic'): return
        r = get(uid, cid)
        if not r:
            return tell(chat, "چک پیدا نشد.")
        if op == "pdf":
            data=pdf([r])
            if user(uid)["chat"]==chat: return document(chat,"Tisa.pdf",data)
            return
        if op == "pic":
            with db(uid) as c:
                b = one(c, "select preview from pics where hash=?", r["pic"])
            return (
                document(chat, "check.webp", b[0])
                if b
                else tell(chat, "تصویری وجود ندارد.")
            )
        return tell(
            chat,
            line(r)
            + f"\nصیادی: {fa(r['sayad'])}\nصدور: {fa(r['issued'])} • {r['medium']} • {r['owner']}\nموبایل: {fa(r['phone'])}\nپروژه: {r['project']}\nواگذاری: {r['recipient']}\n{r['note']}",
            {
                "inline_keyboard": [
                    [{"text": "📄 فاکتور PDF", "style":"primary", "callback_data": "pdf:" + cid}]
                    + (
                        [{"text": "🖼 تصویر", "style":"success", "callback_data": "pic:" + cid}]
                        if r["pic"]
                        else []
                    )
                ]
            },
        )
    if t == "قطع اتصال":
        key=remember(uid,chat,'unlink',True)
        return tell(chat,'با قطع اتصال، هشدار و گزارش روزانه متوقف می‌شوند. ادامه می‌دهید؟',inline([btn('انصراف','cancel:'+key),btn('قطع اتصال','unlink:'+key,'danger')]))
    if t.startswith("/start") or t=="/menu":
        return tell(chat, "چک‌یار تیسا  |  دفتر چک شما\nگزینه‌ای را انتخاب کنید یا نام شخص و شماره چک را مستقیم بنویسید.")
    if t == 'گزارش روزانه':
        d=daily_pref(uid)
        state='فعال • '+fa(d['at']) if d and d['enabled'] else 'خاموش'
        return tell(chat,'گزارش روزانه: '+state+'\nبرای فعال‌سازی یا تغییر ساعت، زمان تهران را مثل ۰۸:۳۰ بفرستید. برای لغو بنویسید «خاموش». پیوست پشتیبان گزارش در پنل قابل تنظیم است.',inline([btn(fa(x),'clock:'+x) for x in ('08:00','12:00','18:00')],[btn('خاموش کردن گزارش','clock:off','danger')]))
    if mode == 'گزارش روزانه' and t not in sum(buttons,[]):
        d=daily_pref(uid)
        if t=='خاموش':
            configure_daily(uid,chat,d['at'] if d else '08:30',False)
            return tell(chat,'گزارش و فایل روزانه خاموش شدند.')
        try:
            configure_daily(uid,chat,t,True,bool(d and d['archive']))
        except ValueError as err:
            with db() as c:
                c.execute("update users set mode='گزارش روزانه' where id=? and chat=?",(uid,chat))
            return tell(chat,str(err))
        return tell(chat,'گزارش روزانه ساعت '+fa(norm(t))+' به وقت تهران فعال شد.')
    if t in buttons[2]:
        return tell(
            chat,
            "شناسه ۱۶ رقمی را بفرستید."
            if t == buttons[2][1]
            else "شماره چک، نام، موبایل یا پروژه را وارد کنید.",
        )
    if t in kinds:
        f = {"kind": t}
    elif t in buttons[1]:
        f = {"time": "near" if t == buttons[1][0] else "late"}
    elif t not in buttons[3]:
        if not t or t.startswith('/') or len(t)>120: return tell(chat,'از منو انتخاب کنید یا عبارت کوتاه‌تری بنویسید.')
        if mode=='جستجوی صیادی' and not re.fullmatch('[0-9]{16}',norm(t)):
            with db() as c: c.execute('update users set mode=? where id=? and chat=?',(mode,uid,chat))
            return tell(chat,'شناسه باید دقیقاً ۱۶ رقم باشد. دوباره بفرستید.')
        f={'sayad' if mode=='جستجوی صیادی' else 'q':t}
    if t=='گزارش': return report(uid,chat)
    if t=='فاکتور PDF':
        rs=rows(uid,{})
        if not rs: return tell(chat,'هنوز چکی ثبت نشده است.')
        data=pdf(rs)
        if user(uid)['chat']==chat: return document(chat,'Tisa.pdf',data)
        return
    return listing(uid,chat,f)


def stamp(path):
    dt=datetime.fromtimestamp(int(path.stem.split('-')[-1])/1e9,ZoneInfo('Asia/Tehran'))
    return fa(jal(dt)+dt.strftime('  %H:%M:%S'))


def ship(uid,chat,path):
    with path.open('rb') as stream:
        if user(uid)['chat']!=chat: return
        if os.fstat(stream.fileno()).st_size>48_000_000:
            return tell(chat,'حجم نسخه '+stamp(path)+' از سقف ارسال بیشتر است. از تنظیمات پنل دانلود کنید.')
        return document(chat,'Tisa-'+path.stem.split('-')[-1]+'.zip',stream)


def drain():
    # Single backup service. No database lock during Telegram calls.
    with db() as c:
        jobs=c.execute('select * from outbox where due<=? order by rowid limit 20',(int(time.time()),)).fetchall()
    for item in jobs:
        uid,chat,name=item['uid'],item['chat'],item['name']
        try:
            with db() as c:
                if not one(c,'select 1 from outbox where name=?',name): continue
            path=home/name
            if path in archives(uid) and zip_enabled(uid): ship(uid,chat,path)
            with db() as c: c.execute('delete from outbox where name=?',(name,))
        except Exception as exc:
            log.warning('ZIP delivery: %s',type(exc).__name__)
            delay=min(1800,30*2**min(6,item['tries']))
            with db() as c: c.execute('update outbox set tries=tries+1,due=? where name=?',(int(time.time())+delay,name))


def vault(uid,chat,action):
    stale='این انتخاب منقضی شده است. دوباره «پشتیبان‌گیری» را بزنید.'
    try:
        if action=='new':
            return ship(uid,chat,backup(uid,notify=False))
        if action=='list':
            paths=archives(uid)[:12]
            if not paths: return tell(chat,'هنوز نسخه‌ای ندارید. ابتدا یک بکاپ بسازید.')
            return tell(chat,'نسخه را انتخاب کنید • ساعت تهران، جدیدترین در ابتدا. برای فایل قدیمی‌تر از پنل استفاده کنید.',inline(*[[btn(stamp(p),'vault:pick:'+remember(uid,chat,'pick',p))] for p in paths]))
        op,_,key=action.partition(':')
        if op not in ('pick','apply','stop'): return
        path=recall(uid,chat,'pick' if op=='pick' else 'apply',key)
        if not path or path not in archives(uid): return tell(chat,stale)
        views.pop(key,None)
        if op=='stop': return tell(chat,'بازگردانی لغو شد.')
        if op=='pick':
            token=remember(uid,chat,'apply',path)
            return tell(chat,'بازگردانی '+stamp(path)+'؟\nهمه چک‌ها، تصاویر و سوابق فعلی جایگزین می‌شوند. ابتدا یک نسخه ایمنی می‌سازیم. مهلت تأیید: ۹۰ ثانیه.',inline([btn('انصراف','vault:stop:'+token),btn('تأیید جایگزینی','vault:apply:'+token,'danger')]))
        with path.open('rb') as source:
            restore(uid,source,protect=True,chat=chat)
    except Exception as exc:
        log.error('Vault operation: %s',type(exc).__name__)
        return tell(chat,'عملیات کامل نشد. فایل، فضای سرور و اتصال را بررسی کنید و از تنظیمات پنل کمک بگیرید.')
    return tell(chat,'نسخه '+stamp(path)+' بازگردانی شد. پنل باز را دوباره بارگذاری کنید.')


def poll():
    with db() as c:
        offset = one(c, "select val from offsets where id=1")
    for upd in api(
        "getUpdates",
        offset=offset[0] if offset else 0,
        timeout=20,
        allowed_updates='["message","callback_query"]',
    ):
        try:
            handle(upd)
        except Exception as e:
            log.error("update failed: %s", type(e).__name__)
        with db() as c:
            c.execute(
                "insert or replace into offsets values(1,?)", (upd["update_id"] + 1,)
            )


def summary(uid, dt):
    datekey=jal(dt)
    end=jal(dt+jd.timedelta(days=7))
    out=['چک‌یار تیسا | گزارش روزانه • '+fa(datekey),'چک‌های در انتظار وصول • مبالغ به ریال']
    with db(uid) as c:
        c.execute('begin')
        for title,cond,args in [('سررسید گذشته','due<?',[datekey]),('امروز','due=?',[datekey]),('۷ روز آینده','due>? and due<=?',[datekey,end])]:
            data={r[0]:r[1:] for r in c.execute('select kind,count(*),exact_sum(amount) from checks where status=? and '+cond+' group by kind',[statuses[0],*args])}
            out.append('\n'+title)
            for kind in kinds:
                n,total=data.get(kind,(0,0))
                out.append(f'{kind}: {fa(n)} چک • {money(int(total))}')
    return '\n'.join(out)


def report_tick(dt):
    if not env('BOT_TOKEN'): return
    day=jal(dt)
    with db() as c:
        jobs=c.execute('select uid,chat from daily join users on users.id=daily.uid where enabled=1 and chat is not null and at<=? and (reported!=? or (archive=1 and delivered!=?))',(dt.strftime('%H:%M'),day,day)).fetchall()
    for uid,chat in jobs:
        def valid(field):
            with db() as c:
                d=one(c,'select daily.* from daily join users on users.id=uid where uid=? and chat=? and enabled=1 and at<=?',uid,chat,dt.strftime('%H:%M'))
            return d and d[field]!=day and (field=='reported' or d['archive'])
        def mark(field):
            with db() as c:
                c.execute('update daily set '+field+'=? where uid=? and exists(select 1 from users where id=? and chat=?)',(day,uid,uid,chat))
        try:
            if valid('reported'):
                text=summary(uid,dt)
                if valid('reported'):
                    tell(chat,text)
                    mark('reported')
            if valid('delivered'):
                path=backup(uid,notify=False)
                if not valid('delivered'): continue
                if path.stat().st_size>48_000_000:
                    tell(chat,'حجم پشتیبان بیش از سقف ارسال تیساست. نسخه امروز را از تنظیمات پنل دریافت کنید.')
                else:
                    with path.open('rb') as stream:
                        document(chat,'Tisa-'+day.replace('/','-')+'.zip',stream)
                mark('delivered')
        except Exception as exc:
            log.error('Daily delivery failed: %s',type(exc).__name__)


def daily_loop():
    while True:
        try: report_tick(now())
        except Exception as exc: log.error('Daily scheduler: %s',type(exc).__name__)
        time.sleep(20)


def tick(task):
    with db() as c:
        selector = "schedule!='خاموش'" if task=='backup' else 'chat is not null and alerts=1'
        users = c.execute('select id,chat,alerts,schedule,last from users where '+selector).fetchall()
    for u in users:
        uid = u["id"]
        try:
            if task == "backup":
                interval = schedules[u["schedule"]]
                ts = int(time.time())
                if interval and ts - u["last"] >= interval:
                    backup(uid)
                    with db() as c:
                        c.execute("update users set last=? where id=?", (ts, uid))
            elif u["alerts"] and u["chat"] and env("BOT_TOKEN") and now().hour >= 8:
                clock=now()
                with db(uid) as con:
                    pending=[]
                    for d in sorted(periods):
                        due=jal(clock+jd.timedelta(days=d))
                        pending.extend((d,r) for r in con.execute("""select id,rev,due,kind,person,num,amount,status,alerts from checks
                            where status=? and due=? and instr(','||alerts||',',?)>0
                            and not exists(select 1 from sent where cid=checks.id and sent.due=checks.due and period=?)""",(statuses[0],due,f',{d},',d)))
                for d,r in pending:
                    if jal(now())!=jal(clock): break
                    key = (r["id"], r["due"], d)
                    if str(d) not in r["alerts"].split(","):
                        continue
                    with db(uid) as c:
                        if one(
                            c,
                            "select 1 from sent where cid=? and due=? and period=?",
                            *key,
                        ):
                            continue
                        live = user(uid)
                        if live["chat"] != u["chat"] or not live["alerts"]:
                            break
                        fresh = get(uid, r["id"])
                        if not fresh or fresh["rev"] != r["rev"]:
                            continue
                        tell(
                            u["chat"],
                            ("سررسید امروز" if not d else fa(d) + " روز تا سررسید")
                            + "\n"
                            + line(r),inline([btn("مشاهده چک","show:"+r["id"])]),
                        )
                        c.execute("insert or ignore into sent values(?,?,?)", key)
                    time.sleep(1.1)
        except Exception as e:
            log.error("%s failed for %s: %s", task, uid, type(e).__name__)


if __name__ == "__main__":
    task = sys.argv[1]
    if task=='alerts' and env('BOT_TOKEN'):
        import threading
        threading.Thread(target=daily_loop,daemon=True).start()
    while True:
        try:
            if task == "bot":
                poll()
            else:
                tick(task)
                if task=="backup" and env("BOT_TOKEN"): drain()
                time.sleep(30)
        except Exception as e:
            log.error("%s: %s", task, type(e).__name__)
            time.sleep(10)
