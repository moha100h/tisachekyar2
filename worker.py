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
tabs={'📚 دفتر چک':'book','📅 سررسیدها':'dates','📊 گزارش‌ها':'reports','⚙️ حساب و راهنما':'account','🔎 جست‌وجو':'search'}
keyboard={'keyboard':[
    [dict(text='➕ ثبت چک',style='success'),dict(text='📚 دفتر چک',style='primary')],
    [dict(text='🔎 جست‌وجو'),dict(text='📅 سررسیدها')],
    [dict(text='📊 گزارش‌ها'),dict(text='⚙️ حساب و راهنما')]],
    'resize_keyboard':True,'is_persistent':True,'input_field_placeholder':'نام شخص، شماره چک یا پروژه'}
commands={'daily':'گزارش روزانه','pdf':'فاکتور PDF','stats':'گزارش','backup':'/backup','disconnect':'قطع اتصال','help':'/help','find':'جستجو','sayad':'جستجوی صیادی'}

def panel(uid,chat,name,mid=None):
    text,groups={
      'home':('چک‌یار تیسا  •  دسترسی سریع',[[('📚 دفتر چک','book'),('📅 سررسیدها','dates')],[('🔎 جست‌وجو','search'),('📊 گزارش‌ها','reports')],[('⚙️ حساب و راهنما','account')]]),
      'book':('📚 دفتر چک\nفهرست را انتخاب کنید؛ برای جزئیات روی نام بزنید.',[[('📥 دریافتی','list:0'),('📤 پرداختی','list:1')],[('⭐ نشان‌شده‌ها','star'),('آخرین ثبت‌ها','recent')],[('🔎 جست‌وجو','search'),('📅 سررسیدها','dates')]]),
      'dates':('📅 سررسیدها  •  '+fa(today())+'\nفقط چک‌های در انتظار وصول',[[('امروز','today'),('امروز تا ۷ روز بعد','list:2')],[('سررسید گذشته','list:3')],[('🕘 تنظیم گزارش روزانه','daily')]]),
      'reports':('📊 گزارش‌ها\nفاکتور کامل شامل همهٔ چک‌های دفتر است.',[[('خلاصه مالی','stats'),('📄 فاکتور کامل','pdf')],[('🕘 گزارش روزانه','daily')]]),
      'account':('⚙️ حساب و راهنما  •  متصل\nبرای بازگردانی، ابتدا از بخش امنیت پنل مجوز بگیرید.',[[('🗂 پشتیبان‌گیری','backup')],[('📖 راهنمای ربات','help'),('🕘 گزارش روزانه','daily')],[('قطع اتصال','disconnect')]]),
      'search':('🔎 جست‌وجو\nنام، شماره چک، موبایل یا پروژه را همین‌جا بنویسید. برای جست‌وجوی دقیق صیادی دکمه زیر را بزنید.',[[('شناسه صیادی  •  ۱۶ رقم','sayad')],[('⭐ نشان‌شده‌ها','star'),('آخرین ثبت‌ها','recent')]])
    }[name]
    if name!='home':groups.append([('بازگشت به خانه','home')])
    menu=inline(*[[btn(label,op if ':' in op else 'nav:'+op,'danger' if op in ('disconnect','list:3') else 'success' if op in ('today','list:0','backup') else 'primary') for label,op in row] for row in groups])
    if user(uid)['chat']!=chat:return
    if mid:
        try:return api('editMessageText',chat_id=chat,message_id=mid,text=text,reply_markup=json.dumps(menu,ensure_ascii=False))
        except RuntimeError:pass
    return tell(chat,text,menu)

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
    title=f.get('_label') or f.get('kind') or {'late':'سررسید گذشته','near':'نزدیک سررسید'}.get(f.get('time'),'نتیجه جست‌وجو')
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


fields=dict(kind='نوع چک',owner='مالک',medium='قالب',num='شماره چک',amount='مبلغ به ریال',person='طرف حساب',issued='تاریخ صدور',due='سررسید',sayad='شناسه صیادی',phone='موبایل',project='پروژه',note='توضیحات',image='تصویر',alarm='یادآوری')
choices=dict(kind=kinds,owner=['خودم','مشتری'],medium=['کاغذی','دیجیتال'],alarm=['۷، ۳، ۱ روز و روز موعد','خاموش'])
optional={'sayad','phone','project','note','image'}

def fetch_photo(fid):
    info=api('getFile',file_id=fid)
    path=info.get('file_path','')
    if not re.fullmatch(r'[\w/-]+\.[a-zA-Z0-9]+',path): raise ValueError('تصویر را دوباره بفرستید.')
    with requests.get('https://api.telegram.org/file/bot'+os.environ['BOT_TOKEN']+'/'+path,stream=True,timeout=15) as res:
        res.raise_for_status()
        b=res.raw.read(12*1024**2+1)
    photo(b)
    return b

def draft(uid,chat,state,m,action,cb):
    t=m.get('text','').strip() if not cb else ''
    old=(state or '')[6:]
    d=recall(uid,chat,'draft',old)
    names=list(fields)
    if not cb and t in ('/new','ثبت چک','➕ ثبت چک') and not d:
        d=dict(i=0,f=dict(status=statuses[0],submission=ident()),last=0)
        cmd='open'
    elif not d or (cb and not action.startswith('add:'+old+':')):
        return tell(chat,'این مرحله دیگر فعال نیست. آخرین پیام ثبت را دنبال کنید یا /new را بزنید.')
    else:
        cmd=action.split(':',2)[2] if cb else 'input'
        if not cb and t in ('/new','ثبت چک','➕ ثبت چک'):cmd='open'
    d=dict(d,f=d['f'].copy());f=d['f'];i=d['i'];k=names[i] if i<len(names) else None
    if not cb and m.get('message_id',0):
        if m['message_id']<=d['last']:return
        d['last']=m['message_id']
    def setmode(value):
        with db() as con:return con.execute('update users set mode=? where id=? and chat=? and mode is ?',(value,uid,chat,state)).rowcount
    if cmd=='stop':
        if setmode(None):views.pop(old,None);return tell(chat,'ثبت لغو شد. چکی اضافه نشد.')
        return
    error=''
    try:
        if cmd=='save' and not k:
            img=fetch_photo(f['image']) if f.get('image') else None
            for slot in ('a7','a3','a1','a0'):f.pop(slot,None)
            if f['alarm']==choices['alarm'][0]:f.update(a7=1,a3=1,a1=1,a0=1)
            with db() as con:
                con.execute('begin immediate')
                if not one(con,'select 1 from users where chat=? and id=? and mode=?',chat,uid,state):return
                cid=save(uid,f,image=img)
                con.execute('update users set mode=null where id=?',(uid,))
            views.pop(old,None);audit(uid,'ثبت چک از تلگرام',cid)
            return tell(chat,'✅ ثبت شد\n'+line(get(uid,cid)),inline([btn('مشاهده چک','show:'+cid),btn('فاکتور PDF','pdf:'+cid)]))
        if cmd=='back':i=max(0,i-1);d.pop('edit',None)
        elif cmd=='fast' and k=='sayad' and not d.get('edit'):
            for name in optional:f.setdefault(name,'')
            i=names.index('alarm')
        elif cmd.startswith('edit') and not k:
            i=int(cmd[4:]);d['edit']=True
        elif cmd!='open' and k:
            v=t
            if cmd=='skip' and k in optional:v=''
            elif k in choices:
                if not cmd.startswith('pick'):raise ValueError('یکی از دکمه‌های زیر را انتخاب کنید.')
                v=choices[k][int(cmd[4:])]
            elif k=='image':
                file=(m.get('photo') or [m.get('document',{})])[-1]
                if not file.get('file_id') or file.get('file_size',0)>12582912:raise ValueError('عکس یا فایل تصویری تا ۱۲ مگابایت بفرستید.')
                v=file['file_id']
            elif k in ('issued','due'):
                v=date(today() if cmd=='today' else v)
                if k=='due' and v<f['issued'] or k=='issued' and f.get('due','9999')<v:raise ValueError('سررسید نباید قبل از صدور باشد.')
            elif not v:raise ValueError('متن وارد کنید یا دکمه مناسب را بزنید.')
            elif k=='amount':
                v=re.sub('[,٬ ]','',norm(v))
                if not re.fullmatch('[0-9]{1,18}',v) or not int(v):raise ValueError('مبلغ صحیح و مثبت به ریال لازم است.')
            elif k=='phone' and not re.fullmatch(r'09[0-9]{9}|\+989[0-9]{9}',norm(v)):raise ValueError('موبایل معتبر وارد کنید.')
            elif k=='sayad':
                v=norm(v)
                if not re.fullmatch('[0-9]{16}',v):raise ValueError('صیادی باید ۱۶ رقم باشد.')
                with db(uid) as con:
                    if one(con,'select 1 from checks where sayad=?',v):raise ValueError('این شناسه قبلاً ثبت شده است.')
            elif len(v)>dict(num=40,note=1500).get(k,100):raise ValueError('متن بیش از حد طولانی است.')
            f[k]=v;i=len(names) if d.pop('edit',False) else i+1
    except (ValueError,IndexError) as e:error='⚠️ '+str(e)+'\n'
    except (requests.RequestException,RuntimeError):error='تصویر دریافت نشد؛ دوباره تلاش یا تصویر را اصلاح کنید.\n'
    if not 0<=i<=len(names):return
    d['i']=i;key=remember(uid,chat,'draft',d)
    if not setmode('draft:'+key):return
    views.pop(old,None)
    def b(label,op,style='primary'):return btn(label,'add:'+key+':'+op,style)
    rows_=[]
    if i<len(names):
        k=names[i];text=('مشخصات چک' if i<4 else 'مبلغ و تاریخ‌ها' if i<8 else 'اطلاعات تکمیلی' if i<13 else 'یادآوری')+'  •  '+fa(i+1)+' از '+fa(len(names))+'\n'+fields[k]+(' (اختیاری)' if k in optional else '')
        text+='\n'+dict(amount='مثال: ۱۲٬۵۰۰٬۰۰۰',issued='شمسی؛ مانند ۱۴۰۵/۰۷/۰۲',due='شمسی؛ مانند ۱۴۰۵/۰۸/۱۵',image='برای حفظ کیفیت، تصویر را به‌صورت فایل بفرستید.',sayad='۱۶ رقم').get(k,'')
        if k in choices:rows_.append([b(x,'pick'+str(j)) for j,x in enumerate(choices[k])])
        if k in ('issued','due'):rows_.append([b('امروز • '+fa(today()),'today')])
        if k in optional:rows_.append([b('بدون '+fields[k],'skip')])
    else:
        text='مرور نهایی • هنوز ثبت نشده\n'
        for name,label in fields.items():
            v=f[name];v=money(int(v)).replace(',', '٬') if name=='amount' else ('دارد' if v else '') if name=='image' else v
            text+=label+' : '+(fa(v) or '—')+'\n'
        rows_=[[b('تأیید و ثبت چک','save','success')]]+[[b('اصلاح '+fields[names[j]],'edit'+str(j)) for j in (n,n+1)] for n in range(0,len(names),2)]
    if i==names.index('sayad') and not d.get('edit'):rows_.append([b('عبور از همه موارد اختیاری','fast')])
    rows_.append(([b('قبلی','back')] if i else [])+[b('انصراف','stop','danger')])
    return tell(chat,error+text,inline(*rows_))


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
    nav=action[4:] if action.startswith('nav:') else ''
    if nav in commands:
        t=commands[nav];cb=None
    with db() as c:
        c.execute("begin immediate")
        u = one(c, "select * from users where chat=?", chat)
        if not cb and not u and t.startswith("/start "):
            c.execute(
                "update users set chat=?,pair=null where pair=? and expiry>? and chat is null",
                (chat, digest(t[7:].strip().encode()), int(time.time())),
            )
            u = one(c, "select * from users where chat=?", chat)
        active=u and (u['mode'] or '').startswith('draft:')
        if active and ((cb and not action.startswith('add:')) or nav or (not cb and t in tabs)):
            busy=True
        else: busy=False
        writing=(cb and action.startswith('add:')) or (not cb and (t in ('/new','ثبت چک','➕ ثبت چک') or active and t not in sum(buttons,[])+['/menu','/cancel','/help','📖 راهنما','راهنما','/backup','/start']))
        if u and not busy and not writing and (not cb or nav):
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
    if busy:return tell(chat,'ثبت چک هنوز تمام نشده است. برای ادامه، آخرین مرحله را دنبال کنید یا برای خروج /cancel بفرستید.')
    section=nav if nav else (tabs.get(t) if not cb else None)
    if section in ('book','home','dates','search','account','reports'):
        return panel(uid,chat,section,m.get('message_id') if cb else None)
    if nav in ('star','recent','today'):
        return listing(uid,chat,{'star':dict(star=True,_label='نشان‌شده‌ها'),'recent':dict(sort='latest',_label='آخرین ثبت‌ها'),'today':dict(start=today(),end=today(),status=statuses[0],_label='سررسید امروز')}[nav])
    if writing:return draft(uid,chat,u['mode'],m,action,cb)
    if active and not cb:views.pop(u['mode'][6:],None)
    if not cb and t=='/cancel':return tell(chat,'عملیات متوقف شد.')
    if not cb and t in ('/help','📖 راهنما','راهنما'):return tell(chat,'چک‌یار تیسا | راهنمای سریع\n/new ثبت چک با مبلغ ریالی و تاریخ شمسی\nتا تأیید نهایی چیزی ثبت نمی‌شود. هر مرحله ۱۵ دقیقه فرصت دارد. خروج به منو یا انتخاب بخش دیگر پیش‌نویس را لغو می‌کند.\n/cancel انصراف\n/menu منوی اصلی\n/backup پشتیبان‌گیری\nبرای جست‌وجو نام یا شماره چک را بفرستید. هنگام بازگردانی ابتدا در امنیت پنل مجوز بگیرید.')
    if not cb and t in ('پشتیبان‌گیری','پشتیبانگیری','/backup'):
        state='فعال' if zip_enabled(uid) else 'خاموش'
        return tell(chat,'پشتیبان‌گیری  •  ارسال خودکار: '+state+'\nفایل شامل اطلاعات و عکس‌های چک‌هاست و رمزگذاری شده است. تنظیم ارسال در پنل قرار دارد.',inline([btn('ساخت و دریافت بکاپ','vault:new','success')],[btn('بازگردانی نسخه قبلی','vault:list')]))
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
            if user(uid)['chat']!=chat:return
            return (
                document(chat, "check.webp", b[0])
                if b
                else tell(chat, "تصویری وجود ندارد.")
            )
        if user(uid)['chat']!=chat:return
        return tell(
            chat,
            '🧾 جزئیات چک\n'+line(r)
            + f"\nصیادی: {fa(r['sayad'])}\nصدور: {fa(r['issued'])} • {r['medium']} • {r['owner']}\nموبایل: {fa(r['phone'])}\nپروژه: {r['project']}\nواگذاری: {r['recipient']}\n{r['note']}",
            {
                "inline_keyboard": [
                    [{"text": "📄 فاکتور PDF", "style":"primary", "callback_data": "pdf:" + cid}]
                    + (
                        [{"text": "🖼 تصویر", "style":"success", "callback_data": "pic:" + cid}]
                        if r["pic"]
                        else []
                    ),
                    *([[dict(text='کپی شناسه صیادی',copy_text=dict(text=r['sayad']))]] if r['sayad'] else []),
                    [btn('دفتر چک','nav:book'),btn('جست‌وجو','nav:search')]
                ]
            },
        )
    if t == "قطع اتصال":
        key=remember(uid,chat,'unlink',True)
        return tell(chat,'با قطع اتصال، هشدار و گزارش روزانه متوقف می‌شوند. ادامه می‌دهید؟',inline([btn('انصراف','cancel:'+key),btn('قطع اتصال','unlink:'+key,'danger')]))
    if t.startswith("/start") or t=="/menu":
        return tell(chat, "چک‌یار تیسا  |  دفتر چک شما\nنام یا شماره چک را بنویسید یا از منوی پایین انتخاب کنید.\nپشتیبان‌گیری و راهنما در «حساب و راهنما» هستند.")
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
            if path in archives(uid) and zip_enabled(uid):
                with zipfile.ZipFile(path) as z:
                    safe=all(x.flag_bits & 1 for x in z.infolist())
                if safe: ship(uid,chat,path)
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
            return tell(chat,'ابتدا از منوی امنیت پنل مجوز بازگردانی بگیرید. نسخه را انتخاب کنید • ساعت تهران، جدیدترین در ابتدا. برای فایل قدیمی‌تر از پنل استفاده کنید.',inline(*[[btn(stamp(p),'vault:pick:'+remember(uid,chat,'pick',p))] for p in paths]))
        op,_,key=action.partition(':')
        if op not in ('pick','apply','stop'): return
        path=recall(uid,chat,'pick' if op=='pick' else 'apply',key)
        if not path or path not in archives(uid): return tell(chat,stale)
        views.pop(key,None)
        if op=='stop': return tell(chat,'بازگردانی لغو شد.')
        if op=='pick':
            token=remember(uid,chat,'apply',path)
            return tell(chat,'بازگردانی '+stamp(path)+'؟\nهمه چک‌ها، تصاویر و سوابق فعلی جایگزین می‌شوند. ابتدا یک نسخه ایمنی می‌سازیم. مهلت تأیید: ۹۰ ثانیه.',inline([btn('انصراف','vault:stop:'+token),btn('تأیید جایگزینی','vault:apply:'+token,'danger')]))
        with db() as c:
            authorized=c.execute('delete from grants where uid=? and chat=? and until>?',(uid,chat,int(time.time()))).rowcount
        if not authorized:return tell(chat,'ابتدا در پنل ← امنیت، مجوز سه‌دقیقه‌ای بازگردانی را بگیرید و دوباره نسخه را انتخاب کنید.')
        with path.open('rb') as source:
            restore(uid,source,protect=True,chat=chat)
    except Exception as exc:
        log.error('Vault operation: %s',type(exc).__name__)
        return tell(chat,'عملیات کامل نشد. فایل، فضای سرور و اتصال را بررسی کنید و از تنظیمات پنل کمک بگیرید.')
    audit(uid,'بازگردانی از تلگرام')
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


def push_tick():
    if now().hour<8:return
    from pywebpush import webpush
    with db() as c:
        subs=c.execute('select * from pushes where not exists(select 1 from notified where uid=endpoint and day=?)',(today(),)).fetchall()
    for sub in subs:
        try:
            if not any(n>=0 for r,n in reminders(sub['uid'])):continue
            webpush(subscription_info=json.loads(sub['sub']),data='یادآوری سررسید جدید دارید.',vapid_private_key=push_key()[0],vapid_claims={'sub':'mailto:'+env('SMTP_FROM','admin@example.org')},timeout=8,ttl=3600)
            with db() as c:c.execute('insert or replace into notified values(?,?)',(sub['endpoint'],today()))
        except Exception as e:
            if getattr(getattr(e,'response',None),'status_code',None) in (404,410):
                with db() as c:c.execute('delete from pushes where endpoint=?',(sub['endpoint'],))
            else:log.warning('Web push: %s',type(e).__name__)


def housekeeping():
    last=0
    while True:
        try:
            if time.time()-last>3600:
                with db() as c:
                    ids=c.execute('select id from users').fetchall();c.execute('delete from notified where day<>?',(today(),))
                for u in ids:
                    if (home/(u[0]+'.db')).exists():
                        with db(u[0]) as c:sweep(c)
                last=time.time()
            push_tick()
        except Exception as e:log.error('Maintenance: %s',type(e).__name__)
        time.sleep(180)


if __name__ == "__main__":
    task = sys.argv[1]
    if task=='backup':
        import threading
        threading.Thread(target=housekeeping,daemon=True).start()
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
