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
    [dict(text='📷 اسکن چک')],
    [dict(text='📊 گزارش‌ها'),dict(text='⚙️ حساب و راهنما')]],
    'resize_keyboard':True,'is_persistent':True,'input_field_placeholder':'نام شخص، شماره چک یا پروژه'}
commands={'daily':'گزارش روزانه','pdf':'فاکتور PDF','stats':'گزارش','backup':'/backup','disconnect':'قطع اتصال','help':'/help','find':'جستجو','sayad':'جستجوی صیادی'}

def panel(uid,chat,name,mid=None):
    text,groups={
      'home':('چک‌یار تیسا  •  دسترسی سریع',[[('📚 دفتر چک','book'),('📅 سررسیدها','dates')],[('🔎 جست‌وجو','search'),('📊 گزارش‌ها','reports')],[('⚙️ حساب و راهنما','account')]]),
      'book':('📚 دفتر چک\nفهرست را انتخاب کنید؛ برای جزئیات، نام را از منوی پایین انتخاب کنید.',[[('📥 دریافتی','list:0'),('📤 پرداختی','list:1')],[('⭐ نشان‌شده‌ها','star'),('آخرین ثبت‌ها','recent')],[('🔎 جست‌وجو','search'),('📅 سررسیدها','dates')]]),
      'dates':('📅 سررسیدها  •  '+fa(today())+'\nفقط چک‌های در انتظار وصول',[[('امروز','today'),('امروز تا ۷ روز بعد','list:2')],[('سررسید گذشته','list:3'),('پیگیری','nav:follow')],[('🕘 تنظیم گزارش روزانه','daily')]]),
      'reports':('📊 گزارش‌ها\nفاکتور کامل شامل همهٔ چک‌های دفتر است.',[[('خلاصه مالی','stats'),('📄 فاکتور کامل','pdf')],[('🕘 گزارش روزانه','daily')],[('رسیدهای تعویض','receipts:0')]]),
      'account':('⚙️ حساب و راهنما  •  متصل\nبرای بازگردانی، ابتدا از بخش امنیت پنل مجوز بگیرید.',[[('🗂 پشتیبان‌گیری','backup')],[('📖 راهنمای ربات','help'),('🕘 گزارش روزانه','daily')],[('زباله‌دان','bin:0'),('قطع اتصال','disconnect')]]),
      'search':('🔎 جست‌وجو\nنام، شماره چک، موبایل یا پروژه را همین‌جا بنویسید. برای جست‌وجوی دقیق صیادی گزینهٔ منوی پایین را بزنید.',[[('شناسه صیادی  •  ۱۶ رقم','sayad')],[('⭐ نشان‌شده‌ها','star'),('آخرین ثبت‌ها','recent')]])
    }[name]
    if name=='home':return tell(chat,text+'\nاز منوی پایین انتخاب کنید یا نام و شماره چک را برای جست‌وجو بفرستید.')
    parent='nav:book' if name in ('dates','search') else None
    return tell(chat,text,pad(*[[btn(label,op if ':' in op else 'nav:'+op,'danger' if op in ('disconnect','list:3') else 'success' if op in ('today','list:0','backup') else 'primary') for label,op in row] for row in groups],parent=parent,hint='نام، موبایل، پروژه یا شماره چک' if name=='search' else 'از منوی پایین انتخاب کنید'))

from contextvars import ContextVar
from collections import OrderedDict
current=ContextVar('current',default=None)
menus=OrderedDict()
HOME='🏠 خانه'
BACK='↩️ بازگشت'

def btn(text,data,style='primary'):
    return (text,data,style)

def pad(*groups,parent=None,hint='از منوی پایین انتخاب کنید',wizard=False):
    items=list(groups)
    if not wizard:
        items.append(([btn(BACK,parent)] if parent else [])+[btn(HOME,'nav:home')])
    keys=[]; routes={}
    for row in items:
        keys.append([])
        for label,action,style in row:
            if label in routes:raise ValueError('duplicate menu label')
            routes[label]=action
            keys[-1].append(dict(text=label,style=style))
    return dict(keyboard=keys,resize_keyboard=True,is_persistent=True,one_time_keyboard=False,input_field_placeholder=hint[:64]),routes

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
    if not count: return tell(chat,'چکی با این مشخصات پیدا نشد. جست‌وجوی دیگری امتحان کنید.',pad([btn('🔎 جست‌وجو','nav:search')],parent='nav:dates' if f.get('time') or f.get('start') else 'nav:book'))
    title=f.get('_label') or f.get('kind') or {'late':'سررسید گذشته','near':'نزدیک سررسید'}.get(f.get('time'),'نتیجه جست‌وجو')
    text=[f'{title}  •  {fa(count)} چک  |  صفحه {fa(page)} از {fa(pages)}',f'جمع مبلغ: {money(sum(totals))} ریال']
    actions=[]
    for i,r in enumerate(rs,1):
        text.append('\n'+fa(i)+' • '+line(r))
        actions.append([btn(f"{fa(i)}  ·  {r['person'][:18]}  |  {fa(r['num'][:20])}",'show:'+r['id'],'success' if r['kind']==kinds[0] else 'primary')])
    key=key or remember(uid,chat,'page',f)
    if pages>1:
        actions.append([btn(label,f'page:{key}:{n}') for label,n in [('قبلی',page-1),('بعدی',page+1)] if 1<=n<=pages])
    parent='nav:dates' if f.get('time') or f.get('start') else 'nav:search' if 'q' in f or 'sayad' in f else 'nav:book'
    return tell(chat,'\n'.join(text),pad(*actions,parent=parent,hint='انتخاب چک یا جست‌وجوی جدید'),breadcrumb=f'page:{key}:{page}')


def report(uid,chat):
    with db(uid) as c:
        stats=totals_query(c,'select kind,status,count(*),exact_sum(amount) from checks group by kind,status')
    if not stats: return tell(chat,'هنوز چکی ثبت نشده است.')
    out=['📊 چک‌یار تیسا  |  '+fa(today()),'مبلغ‌ها به ریال']
    for k in kinds+statuses:
        part=[x for x in stats if k in x[:2]]
        out.append(f'{k}: {fa(sum(x[2] for x in part))} چک • {money(sum(int(x[3]) for x in part))}')
    return tell(chat,'\n'.join(out),pad([btn('📥 دریافتی','list:0','success'),btn('📤 پرداختی','list:1')],[btn('⏳ نزدیک سررسید','list:2'),btn('معوق','list:3','danger')]))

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


def tell(chat,text,menu=keyboard,breadcrumb=None):
    # Bound long history and detail messages even with astral characters.
    while len(text.encode('utf-16-le'))>8000:
        cut=text.rfind('\n',1000,2000)
        if cut<0:cut=2000
        tell(chat,text[:cut],None)
        text=text[cut:].lstrip('\n')
    ctx=current.get()
    if menu is None or not ctx:
        return api('sendMessage',chat_id=chat,text=text)
    uid,owner=ctx
    if owner!=chat:return
    routes={}
    if isinstance(menu,tuple):menu,routes=menu
    u=user(uid)
    if not menu.get('remove_keyboard') and (not u or u['chat']!=chat):return
    result=api('sendMessage',chat_id=chat,text=text,reply_markup=json.dumps(menu,ensure_ascii=False))
    menus.pop(ctx,None)
    if routes:
        menus[ctx]=(time.monotonic()+900,u['mode'],menu,routes,breadcrumb)
        if len(menus)>2048:menus.popitem(last=False)
    return result


def retry(chat,text):
    entry=menus.get(current.get())
    if not entry:return tell(chat,text)
    return tell(chat,text,(entry[2],entry[3]),entry[4])


def document(chat, name, b):
    return api("sendDocument", chat_id=chat, files={"document": (name, b)})


def line(r):
    return f"{r['kind']} | {r['person']} | {fa(r['num'])}\n{money(r['amount'])} ریال • {fa(r['due'])} • {r['status']}"


fields=dict(kind='نوع چک',owner='مالک',medium='قالب',num='شماره چک',amount='مبلغ به ریال',person='طرف حساب',issued='تاریخ صدور',due='سررسید',sayad='شناسه صیادی',phone='موبایل',project='پروژه',bank='نام بانک',note='توضیحات',image='تصویر',alarm='یادآوری')
choices=dict(kind=kinds,owner=['خودم','مشتری'],medium=['کاغذی','دیجیتال'],alarm=['۷، ۳، ۱ روز و روز موعد','خاموش'])
optional={'sayad','phone','project','bank','note','image'}

def fetch_photo(fid):
    info=api('getFile',file_id=fid)
    path=info.get('file_path','')
    if not re.fullmatch(r'[\w/-]+\.[a-zA-Z0-9]+',path): raise ValueError('تصویر را دوباره بفرستید.')
    with requests.get('https://api.telegram.org/file/bot'+os.environ['BOT_TOKEN']+'/'+path,stream=True,timeout=15) as res:
        res.raise_for_status()
        b=res.raw.read(12*1024**2+1)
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
        if not cb and t in ('/new','➕ ثبت چک'):cmd='open'
    d=dict(d,f=d['f'].copy());f=d['f'];i=d['i'];k=names[i] if i<len(names) else None
    if m.get('message_id',0):
        if m['message_id']<=d['last']:return
        d['last']=m['message_id']
    def setmode(value):
        with db() as con:return con.execute('update users set mode=? where id=? and chat=? and mode is ?',(value,uid,chat,state)).rowcount
    if cmd=='input' and t.startswith('='):t=t[1:].strip()
    if cmd=='stop':
        if setmode(None):views.pop(old,None);return tell(chat,'ثبت لغو شد. چکی اضافه نشد.')
        return
    error=''
    try:
        if cmd=='save' and not k:
            img=fetch_photo(f['image']) if f.get('image') and f['image']!='keep' else None
            prepared=photo(img) if img is not None else None
            f['remove']=bool(d.get('cid') and not f['image'])
            for slot in ('a7','a3','a1','a0'):f.pop(slot,None)
            if f['alarm']==choices['alarm'][0]:f.update(a7=1,a3=1,a1=1,a0=1)
            elif f['alarm']!='خاموش':
                for a in f['alarm'].split(','):f['a'+a]=1
            with db() as con:
                con.execute('begin immediate')
                if not one(con,'select 1 from users where chat=? and id=? and mode=?',chat,uid,state):return
                warn=[]
                with db(uid) as book:
                    book.execute('begin immediate')
                    cid=save(uid,f,d.get('cid'),prepared=prepared,conn=book,warnings=warn)
                    verify_review(uid,warn,d.get('ack'),f);clean(book)
                con.execute('update users set mode=null where id=?',(uid,))
            if not d.get('cid'):
                import studio
                studio.track('first',uid)
            views.pop(old,None);audit(uid,'ویرایش از تلگرام' if d.get('cid') else 'ثبت چک از تلگرام',cid)
            return tell(chat,'✅ ثبت شد\n'+line(get(uid,cid)),pad([btn('مشاهده چک','show:'+cid),btn('فاکتور PDF','pdf:'+cid)]))
        if cmd=='editmenu' and not k:d['chooser']=True
        elif cmd=='review':d.pop('chooser',None)
        elif cmd=='back':i=max(0,i-1);d.pop('edit',None)
        elif cmd=='fast' and k=='sayad' and not d.get('edit'):
            for name in optional:f.setdefault(name,'')
            i=names.index('alarm')
        elif cmd.startswith('edit') and not k:
            i=int(cmd[4:]);d.pop('chooser',None);d['edit']=True
        elif cmd=='input' and not k:raise ValueError('از منوی پایین، ثبت یا اصلاح را انتخاب کنید.')
        elif cmd!='open' and k:
            v=t
            if cmd=='accept' and d.get('scanned') and f.get(k):v=f[k]
            if cmd=='skip' and k in optional:v=''
            elif k in choices:
                if not cmd.startswith('pick'):raise ValueError('یکی از دکمه‌های منوی پایین را انتخاب کنید.')
                v=choices[k][int(cmd[4:])]
            elif k=='image' and cmd=='accept':v=f[k]
            elif k=='image':
                file=(m.get('photo') or [m.get('document',{})])[-1]
                if not file.get('file_id') or file.get('file_size',0)>12582912:raise ValueError('عکس یا فایل تصویری تا ۱۲ مگابایت بفرستید.')
                if file.get('mime_type') and file['mime_type'] not in ('image/jpeg','image/png','image/webp'):raise ValueError('فایل JPG، PNG یا WebP بفرستید.')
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
                    if one(con,'select 1 from checks where sayad=? and id<>?',v,d.get('cid','')):raise ValueError('این شناسه قبلاً ثبت شده است.')
            elif len(v)>dict(num=40,note=1500).get(k,100):raise ValueError('متن بیش از حد طولانی است.')
            f[k]=v;i=len(names) if d.pop('edit',False) else i+1
    except Review as e:d['ack']=e.key;error='⚠️ '+str(e)+'\nبرای پذیرش هشدار، دوباره تأیید کنید.\n'
    except (ValueError,IndexError) as e:error='⚠️ '+str(e)+'\n'
    except (requests.RequestException,RuntimeError):error='تصویر دریافت نشد؛ دوباره تلاش یا تصویر را اصلاح کنید.\n'
    if not 0<=i<=len(names):return
    d['i']=i;key=remember(uid,chat,'draft',d)
    if not setmode('draft:'+key):return
    views.pop(old,None)
    def b(label,op,style='primary'):return btn(label,'add:'+key+':'+op,style)
    rows_=[];hint='از منوی پایین انتخاب کنید'
    if i<len(names):
        k=names[i];text=('مشخصات چک' if i<4 else 'مبلغ و تاریخ‌ها' if i<8 else 'اطلاعات تکمیلی' if i<len(names)-1 else 'یادآوری')+'  •  '+fa(i+1)+' از '+fa(len(names))+'\n'+fields[k]+(' (اختیاری)' if k in optional else '')
        hint=dict(num='شماره چک را با صفرهای ابتدایی بفرستید',amount='مبلغ به ریال، نمونه: ۱۲٬۵۰۰٬۰۰۰',person='نام شخص یا شرکت را بنویسید',issued='تاریخ شمسی؛ نمونه: ۱۴۰۵/۰۷/۰۲',due='تاریخ شمسی؛ نمونه: ۱۴۰۵/۰۸/۱۵',image='از گیره، عکس یا فایل تصویر تا ۱۲ مگابایت بفرستید؛ فقط نسخهٔ بهینه ذخیره می‌شود.',sayad='شناسه ۱۶ رقمی را بفرستید',phone='شماره را با ۰۹ شروع کنید',project='نام پروژه را بنویسید',bank='نام بانک را بنویسید؛ مثلاً ملت',note='توضیحات را در یک پیام بفرستید').get(k,hint)
        if k=='person':text+='\nمبلغ: '+money(int(f['amount']))+' ریال'
        text+='\n'+hint
        if k not in choices and k!='image':text+='\nبرای تایپ، آیکون صفحه‌کلید کنار کادر پیام را بزنید.'
        if k=='image':text+='\nبرای حفظ کیفیت، ارسال به شکل فایل را انتخاب کنید.'
        if k in choices:rows_.append([b(x,'pick'+str(j)) for j,x in enumerate(choices[k])])
        if k in ('issued','due'):rows_.append([b('امروز • '+fa(today()),'today')])
        if d.get('scanned') and f.get(k) and k not in choices:rows_.append([b('استفاده از '+('عکس ارسالی' if k=='image' else f[k][:50]),'accept','success')])
        if k in optional:rows_.append([b('بدون '+fields[k],'skip')])
    else:
        text='مرور نهایی • هنوز ثبت نشده\n'
        for name,label in fields.items():
            v=f[name];v=money(int(v)).replace(',', '٬') if name=='amount' else ('دارد' if v else '') if name=='image' else v
            text+=label+' : '+(fa(v) or '—')+'\n'
        rows_=[[b('اصلاح '+fields[names[j]],'edit'+str(j)) for j in (n,n+1) if j<len(names)] for n in range(0,len(names),2)]
        if d.get('chooser'):
            text='کدام بخش را اصلاح کنیم؟';rows_.append([b('مرور نهایی','review')])
        else:rows_=[[b('ذخیره تغییرات' if d.get('cid') else 'تأیید و ثبت چک','save','success')],[b('✏️ اصلاح اطلاعات','editmenu')]]
    if i==names.index('sayad') and not d.get('edit') and not d.get('scanned'):rows_.append([b('عبور از همه موارد اختیاری','fast')])
    rows_.append(([b('قبلی','back')] if i and k else [])+[b('انصراف','stop','danger')])
    return tell(chat,error+text,pad(*rows_,wizard=True,hint=hint))


# State for inline-free Telegram operations, never routed by user-supplied ids.
def exchange_menu(uid,chat,action):
    op,arg=action.split(':',1)
    if op=='receipt':
        if quota('bill:'+uid,12,60):return tell(chat,'کمی بعد دوباره درخواست فاکتور بدهید.')
        with db(uid) as c:x=one(c,'select * from exchanges where id=?',arg)
        if not x:return tell(chat,'رسید پیدا نشد.')
        r=json.loads(x['original']);data=pdf(json.loads(x['children']),uid,dict(num=r['num'],person=r['person'],ts=x['ts'],amount=r['amount'],due=r['due'],reason=x['reason']))
        if user(uid)['chat']==chat:return document(chat,'Tisa-replacement.pdf',data)
        return
    index=int(arg)
    with db(uid) as c:rs=c.execute('select id,ts,original from exchanges order by rowid desc limit 6 offset ?',(index*5,)).fetchall()
    keys=[]
    for i,x in enumerate(rs[:5],1):
        old=json.loads(x['original']);keys.append([btn(fa(i)+' • '+fa(old['num'][:18])+' | '+fa(x['ts'][:10]),'receipt:'+x['id'])])
    nav=([btn('قبلی','receipts:'+str(index-1))] if index else [])+([btn('بعدی','receipts:'+str(index+1))] if len(rs)>5 else [])
    if nav:keys.append(nav)
    return tell(chat,('برای دریافت رسید PDF، شماره چک قبلی را انتخاب کنید.' if keys else 'رسید تعویضی ندارید.')+'\nثبت تعویض و تمدید در پنل: '+(env('BASE_URL','').rstrip('/')+'/exchanges' if env('BASE_URL','') else 'منو ← تعویض و تمدید'),pad(*keys,parent='nav:reports'))

def bin_menu(uid,chat,page=0):
    with db(uid) as c:
        sweep(c);rs=c.execute('select payload from trash order by ts desc limit 6 offset ?',(page*5,)).fetchall()
    if not rs:return tell(chat,'زباله‌دان خالی است.',pad(parent='nav:account'))
    keys=[]
    for i,x in enumerate(rs[:5],1):
        r=json.loads(x[0])['row'];keys.append([btn(fa(i)+' • '+r['person'][:15]+' | '+fa(r['num'][:20]),'manage:undo:'+r['id'])])
    pagekeys=([btn('قبلی','bin:'+str(page-1))] if page else [])+([btn('بعدی','bin:'+str(page+1))] if len(rs)>5 else [])
    return tell(chat,'زباله‌دان • برای بازیابی تا ۳۰ روز، چک را انتخاب کنید.',pad(*keys,*([pagekeys] if pagekeys else []),parent='nav:account'))

def manage(uid,chat,m,action,mode):
    t=m.get('text','').strip();prior=(mode or '').removeprefix('manage:')
    if action.startswith('manage:'):
        _,op,cid=action.split(':',2)
        if op=='undo':
            with db(uid) as c:x=one(c,'select payload from trash where id=?',cid)
            r=json.loads(x[0])['row'] if x else None
        else:r=get(uid,cid)
        if not r:return tell(chat,'چک پیدا نشد.')
        if op=='history':
            items=[' • '.join(str(v) for v in h[:4] if v) for h in json.loads(r['history'])]
            for start in range(0,len(items),4):tell(chat,'سوابق چک '+fa(r['num'])+'\n'+'\n'.join(items[start:start+4]),None)
            return
        if op=='edit':
            f=dict(r);f.update(image='keep' if f['pic'] else '',alarm=f['alerts'] or 'خاموش')
            key=remember(uid,chat,'draft',dict(i=len(fields),last=0,f=f,chooser=True,cid=cid))
            with db() as c:c.execute('update users set mode=? where id=? and chat=?',('draft:'+key,uid,chat))
            return draft(uid,chat,'draft:'+key,m,'add:'+key+':open',True)
        if op=='part':
            if r['status']!=statuses[0]:return tell(chat,'این چک دیگر در انتظار وصول نیست.')
            with db(uid) as book:left=r['amount']-one(book,'select coalesce(sum(amount),0) from parts where cid=?',cid)[0]
        if op=='menu':
            return tell(chat,line(r)+'\nیک عملیات انتخاب کنید.',pad(*([[btn('تسویه جزئی','manage:part:'+cid),btn('بعداً یادآوری کن','manage:delay:'+cid)]] if r['status']==statuses[0] else []),[btn('✅ وصول شد','manage:paid:'+cid),btn('برگشت خورد','manage:bounce:'+cid,'danger')],[btn('واگذاری','manage:give:'+cid),btn('در انتظار وصول','manage:pending:'+cid)],[btn('باطل شد','manage:void:'+cid),btn('✏️ ویرایش','manage:edit:'+cid)],[btn('سوابق','manage:history:'+cid),btn('حذف','manage:delete:'+cid,'danger')],*([[btn('تمدید سررسید','manage:renew:'+cid),btn('تعویض چک','manage:swap:'+cid)]] if r['status'] in (statuses[0],statuses[2]) else []),parent='show:'+cid))
        state=dict(cid=cid,op=op,rev=r['rev'],summary=line(r),step={'undo':'confirm','delete':'confirm','give':'recipient','delay':'clock'}.get(op,'date'))
        state['status']=dict(paid=statuses[1],bounce=statuses[2],give=statuses[4],pending=statuses[0],void=statuses[3],delete='انتقال به زباله‌دان',undo='بازگردانی چک',delay='پیگیری').get(op)
        if op in ('renew','swap'):
            if r['status'] not in (statuses[0],statuses[2]):return tell(chat,'این وضعیت قابل تمدید یا تعویض نیست.')
            state.update(status='تمدید سررسید' if op=='renew' else 'تعویض چک',step='newdue' if op=='renew' else 'number',amount=r['amount'],oldnum=r['num'],olddue=r['due'],kids=[])
        if op=='part':state.update(status='تسویه جزئی • بدون تغییر مبلغ اسمی یا وصول خودکار',step='partial',left=left)
        if not state['status']:return
    else:
        state=recall(uid,chat,'manage',prior)
        if not state:
            with db() as c:c.execute('update users set mode=null where id=? and chat=?',(uid,chat))
            return tell(chat,'مهلت عملیات تمام شده است. چک را دوباره باز کنید.')
        state=state.copy();cid=state['cid'];op=state['op'];step=state['step']
        if action=='do:cancel' or t in ('/cancel','/menu',HOME):
            with db() as c:c.execute('update users set mode=null where id=? and chat=?',(uid,chat))
            views.pop(prior,None);return tell(chat,'عملیات لغو شد.')
        if t.startswith('/') or t in tabs:return retry(chat,'برای لغو /cancel را بفرستید.')
        try:
            if step=='partial':
                v=re.sub('[,٬ ]','',norm(t))
                if not re.fullmatch('[0-9]{1,18}',v) or not 0<int(v)<state['left']:raise ValueError('پرداخت جزئی باید مثبت و کمتر از مانده باشد.')
                state.update(value=int(v),reason=money(int(v))+' ریال • مانده '+money(state['left']-int(v)),step='confirm')
            elif step=='number':
                num=norm(t)
                if not num or len(num)>40 or num in [state['oldnum']]+[x['num'] for x in state['kids']]:raise ValueError('شماره متفاوت و حداکثر ۴۰ نویسه باشد.')
                state.update(num=num,step='sayad35')
            elif step=='sayad35':
                v='' if action=='do:empty' else norm(t)
                if action!='do:empty' and not re.fullmatch('[0-9]{16}',v):raise ValueError('شناسه ۱۶ رقمی لازم است.')
                if v:
                    with db(uid) as d:
                        if any(k['sayad']==v for k in state['kids']) or one(d,"select 1 from checks where sayad=? union all select 1 from exchanges where json_extract(original,'$.sayad')=?",v,v):raise ValueError('شناسه تکراری است.')
                state.update(sayad=v,step='amount35')
            elif step=='amount35':
                left=state['amount']-sum(int(x['amount']) for x in state['kids'])
                v=str(left) if action=='do:left' else re.sub('[,٬ ]','',norm(t))
                if not re.fullmatch('[0-9]{1,18}',v) or not 0<int(v)<=left or len(state['kids'])==11 and int(v)!=left:raise ValueError('مبلغ مثبت و حداکثر مانده باشد؛ چک دوازدهم باید مانده را کامل کند.')
                state.update(value=v,step='issued35')
            elif step=='issued35':state.update(issued=date(today() if action=='do:today' else t),step='newdue')
            elif step=='newdue':
                day=date(t)
                if op=='renew':
                    if day<=state['olddue'] or day<today():raise ValueError('تاریخ باید پس از موعد قبلی و حداقل امروز باشد.')
                    state.update(newday=day,step='why35')
                else:
                    if day<state['issued']:raise ValueError('سررسید پیش از صدور است.')
                    child=dict(num=state['num'],sayad=state['sayad'],amount=state['value'],issued=state['issued'],due=day)
                    state['kids']=state['kids']+[child]
                    state['step']='number' if sum(int(x['amount']) for x in state['kids'])<state['amount'] else 'why35'
            elif step=='why35':
                if not t or len(t)>450:raise ValueError('دلیل در ۱ تا ۴۵۰ نویسه لازم است.')
                state.update(reason=t,step='confirm')
            elif step=='recipient':
                if not 1<=len(t)<=100:raise ValueError('نام گیرنده تا ۱۰۰ نویسه لازم است.')
                state.update(recipient=t,step='date')
            elif step=='date':
                day=date(today() if action=='do:today' else t)
                if day>today():raise ValueError('تاریخ نباید در آینده باشد.')
                state.update(changed=day,step='reason')
            elif step=='reason':
                if not t or len(t)>500:raise ValueError('توضیح کوتاه یا بدون توضیح را انتخاب کنید.')
                state.update(reason='' if action=='do:skip' else t,step='confirm')
            elif step=='clock':
                if not action.startswith('do:'):return retry(chat,'یکی از زمان‌ها را انتخاب کنید.')
                state.update(delay=action[3:],step='custom' if action=='do:custom' else 'confirm',reason=t)
            elif step=='custom':
                if not re.fullmatch(r'\d{4}/\d{1,2}/\d{1,2} \d{1,2}:\d{2}',norm(t)):raise ValueError('تاریخ و ساعت را مطابق نمونه بنویسید.')
                state.update(custom=t,reason=t,step='confirm')
            elif step=='confirm':
                if action!='do:confirm':return retry(chat,'فقط از دکمه تأیید همین مرحله استفاده کنید.')
                msg='عملیات انجام شد • '+state['status']
                with db() as con:
                    con.execute('begin immediate')
                    if not one(con,'select 1 from users where id=? and chat=? and mode=?',uid,chat,mode):return
                    if op=='part':
                        with db(uid) as book:
                            book.execute('begin immediate')
                            if not book.execute('update checks set rev=? where id=? and status=? and rev=?',(ident(),cid,statuses[0],state['rev'])).rowcount:raise ValueError('چک تغییر کرده است.')
                            book.execute('insert into parts values(?,?,?,?)',(ident(),cid,state['value'],jal(now())+now().strftime(' %H:%M')))
                    elif op=='renew':extend_due(uid,cid,dict(due=state['newday'],reason=state['reason'],rev=state['rev'],ack=state.get('ack')))
                    elif op=='swap':exchange(uid,cid,state['rev'],state['reason'],[(k,None) for k in state['kids']],state.get('ack'),log_event=False)
                    elif op=='undo':undo(uid,cid,state['rev'])
                    elif op=='delete':
                        if not to_trash(uid,cid,state['rev']):raise ValueError('چک تغییر کرده است.')
                    elif op=='delay':msg=snooze(uid,cid,state['delay'],state.get('custom',''),state['rev'])
                    else:
                        r=get(uid,cid)
                        if not r or r['rev']!=state['rev']:raise ValueError('چک تغییر کرده است؛ آن را دوباره باز کنید.')
                        f=dict(r);f.update(status=state['status'],changed=state['changed'],recipient=state.get('recipient',''),reason=state['reason'])
                        if f['status']==r['status'] and f['recipient']==r['recipient']:raise ValueError('وضعیت تغییری نکرده است.')
                        for a in r['alerts'].split(','):f['a'+a]=1
                        save(uid,f,cid)
                    con.execute('update users set mode=null where id=?',(uid,))
                views.pop(prior,None);audit(uid,'تلگرام • '+state['status'],cid)
                if op=='swap':return tell(chat,msg,pad([btn('رسید تعویض PDF','receipt:'+cid),btn('دفتر چک','nav:book')]))
                return tell(chat,msg,pad([btn('مشاهده چک','show:'+cid)] if op!='delete' else [btn('زباله‌دان','bin:0')]))
        except Review as err:
            state.update(error='⚠️ '+str(err)+' • در صورت پذیرش دوباره تأیید کنید.',ack=err.key)
        except ValueError as err:
            if step=='confirm' and state.get('delay')=='custom':state['step']='custom'
            else:return retry(chat,str(err)+'\nبرای لغو /cancel بفرستید.')
            state['error']=str(err)
    step=state['step'];key=remember(uid,chat,'manage',state)
    if step=='confirm':views[key]=(time.monotonic()+90,*views[key][1:])
    with db() as c:c.execute('update users set mode=? where id=? and chat=?',('manage:'+key,uid,chat))
    views.pop(prior,None)
    hint=dict(partial='مبلغ جزئی به ریال؛ مانده: '+money(state.get('left',0)),number='شماره چک جایگزین '+fa(len(state.get('kids',[]))+1)+' را بفرستید.',sayad35='شناسه صیادی ۱۶ رقمی یا بدون شناسه',amount35='مبلغ به ریال؛ برای تقسیم، کمتر از مانده وارد کنید.',issued35='تاریخ صدور جایگزین • سال/ماه/روز',newdue='سررسید جدید شمسی • نمونه ۱۴۰۶/۰۳/۲۰',why35='دلیل عملیات را وارد کنید.',date='تاریخ شمسی تغییر • نمونه ۱۴۰۵/۰۶/۰۵',reason='دلیل یا توضیحات تغییر را بنویسید',recipient='نام گیرنده واگذاری را بفرستید',clock='زمان یادآوری را انتخاب کنید',custom='زمان تهران • نمونه ۱۴۰۶/۰۱/۰۵ ۱۵:۳۰',confirm='تأیید نهایی • مهلت ۹۰ ثانیه')[step]
    keys=[]
    if op in ('renew','swap'):
        if op=='swap':
            left=state['amount']-sum(int(x['amount']) for x in state['kids'])
            hint+='\nمانده: '+money(left)+' ریال • مشخصات طرف حساب و پروژه حفظ می‌شود. تصویر اصل فقط در بایگانی می‌ماند.'
            if step=='sayad35':keys=[[btn('بدون شناسه','do:empty')]]
            if step=='amount35':keys=[[btn('کل مانده','do:left')]]
            if step=='issued35':keys=[[btn('امروز','do:today')]]
            for k in state['kids']:hint+='\n'+fa(k['num'])+' • '+fa(k['sayad'] or '—')+' • '+money(int(k['amount']))+' ریال • '+fa(k['issued'])+' ← '+fa(k['due'])
        elif state.get('newday'):hint+='\nموعد جدید: '+fa(state['newday'])+' • در انتظار وصول'
    if step=='clock':keys=[[btn('یک ساعت بعد','do:1'),btn('سه ساعت بعد','do:3')],[btn('فردا','do:24'),btn('زمان دلخواه','do:custom')],[btn('توقف این چک','do:stop','danger'),btn('تنظیم اصلی','do:reset')]]
    if step=='date':keys=[[btn('امروز','do:today')]]
    if step=='reason':keys=[[btn('بدون توضیح','do:skip')]]
    if step=='confirm':keys=[[btn('تأیید نهایی '+key[:5],'do:confirm','danger' if op=='delete' else 'success')]]
    keys.append([btn('انصراف','do:cancel')]);desc=' • '.join(state[k] for k in ('recipient','changed','reason','error') if state.get(k))
    return tell(chat,state['summary']+'\n'+state['status']+' '+desc+'\n'+hint,pad(*keys,hint=hint,wizard=True))


from collections import OrderedDict
_chat_windows=OrderedDict()

def allow_message(chat):
    # The long-poll loop processes messages serially. Bound memory even for unpaired chats.
    now_s=time.monotonic()
    end,count=_chat_windows.pop(chat,(now_s+30,0))
    if now_s>=end:end,count=now_s+30,0
    _chat_windows[chat]=(end,count+1)
    if len(_chat_windows)>4096:_chat_windows.popitem(last=False)
    return count<90

def handle(update):
    legacy=update.get('callback_query')
    if legacy:
        return api('answerCallbackQuery',callback_query_id=legacy['id'],text='این دکمه قدیمی است. /menu را بفرستید.')
    m=update.get('message',{})
    ch=m.get('chat',{});chat=ch.get('id')
    if not chat or ch.get('type')!='private' or chat!=m.get('from',{}).get('id'):return
    if not allow_message(chat):return
    t=m.get('text','').strip()
    with db() as c:
        if t.startswith('/start '):
            c.execute('update users set chat=?,pair=null,mode=null where pair=? and expiry>? and chat is null and not exists(select 1 from users where chat=?)',(chat,digest(t[7:].strip().encode()),int(time.time()),chat))
        u=one(c,'select * from users where chat=?',chat)
    if not u:return api('sendMessage',chat_id=chat,text='دستور اتصال را از تنظیمات چک‌یار تیسا بگیرید.',reply_markup=json.dumps({'remove_keyboard':True}))
    token=current.set((u['id'],chat))
    try:return dispatch(u,chat,m,t)
    finally:current.reset(token)


def dispatch(u,chat,m,t):
    uid=u['id'];mode=u['mode'];active=(mode or '').startswith('draft:')
    entry=menus.get(current.get());action='';crumb=None
    if entry:
        if entry[0]>time.monotonic() and entry[1]==mode:
            action=entry[3].get(t,'');crumb=entry[4]
        else:
            menus.pop(current.get(),None)
            if t in entry[3] and not active:return tell(chat,'مهلت منو تمام شده است. دوباره انتخاب کنید.')
    if t.startswith('📌 تعیین نتیجه ') and not mode:
        token=t.split()[-1]
        with db(uid) as c:r=one(c,'select id from checks where substr(rev,1,16)=? and status=?',token,statuses[0])
        if not r:return tell(chat,'این پیگیری به‌روز نیست. دفتر را بررسی کنید.')
        return manage(uid,chat,m,'manage:menu:'+r['id'],None)
    if t in ('/menu','/cancel','/start') and (mode or '').startswith('manage:'):
        views.pop(mode[7:],None)
        with db() as c:c.execute('update users set mode=null where id=? and chat=? and mode=?',(uid,chat,mode))
        return panel(uid,chat,'home') if t!='/cancel' else tell(chat,'عملیات لغو شد.')
    if not active and (action.startswith('manage:') or (mode or '').startswith('manage:')):
        return manage(uid,chat,m,action,mode)
    if action.startswith(('receipt:','receipts:')):return exchange_menu(uid,chat,action)
    if action.startswith('bin:'):return bin_menu(uid,chat,int(action[4:]))
    if action=='nav:follow':return listing(uid,chat,dict(end=today(),status=statuses[0],_label='پیگیری امروز و معوق'))
    if active and t not in ('/cancel','/menu','/start'):
        if not recall(uid,chat,'draft',mode[6:]):
            with db() as c:c.execute('update users set mode=null where id=? and mode=?',(uid,mode))
            if t not in ('/new','➕ ثبت چک'):return tell(chat,'این مرحله فعال نیست. برای شروع دوباره /new را بزنید.')
            return draft(uid,chat,None,m,'',False)
        if not action and (t in (HOME,BACK,'تأیید و ثبت چک','عبور از همه موارد اختیاری') or t.startswith(('بدون تصویر','بدون پروژه','بدون توضیحات','بدون موبایل','بدون شناسه صیادی'))):return retry(chat,'این گزینه مربوط به مرحله فعلی نیست. برای ورود متن مشابه، ابتدا = بگذارید.')
        if t in tabs or t in ('/backup','/help') or (t.startswith('/') and t!='/new'):
            return retry(chat,'ثبت چک هنوز تمام نشده؛ ادامه دهید یا /cancel بفرستید.')
        return draft(uid,chat,mode,m,action,bool(action))
    if not mode and t=='📷 اسکن چک':return tell(chat,'تصویر چک را به شکل عکس یا فایل JPG، PNG یا WebP در همین گفتگو ارسال کنید. برای خوانایی بهتر، فایل اصلی را بفرستید.')
    if not mode and (m.get('photo') or m.get('document')):
        from smart import scan
        file=(m.get('photo') or [m.get('document')])[-1]
        if file.get('file_size',0)>12582912 or file.get('mime_type','image/jpeg') not in ('image/jpeg','image/webp','image/png'):return tell(chat,'تصویر تا ۱۲ مگابایت بفرستید.')
        try:x=scan(uid,fetch_photo(file['file_id']))
        except ValueError as exc:return tell(chat,str(exc))
        except Exception:return tell(chat,'دریافت تصویر انجام نشد. دوباره تلاش کنید.')
        if user(uid)['chat']!=chat:return
        f={k:'' for k in fields};f.update({k:v for k,v in x['values'].items() if x['votes'][k]>1 or (k in ('num','bank') and x['scores'][k]>=65)});f.update(image=file['file_id'],status=statuses[0],submission=ident(),alarm=choices['alarm'][0])
        key=remember(uid,chat,'draft',dict(i=0,last=0,f=f,scanned=True))
        with db() as c:
            if not c.execute('update users set mode=? where id=? and chat=? and mode is null',('draft:'+key,uid,chat)).rowcount:return
        tell(chat,'اسکن چندمرحله‌ای • ارقام و تاریخ را با اصل مقایسه کنید.\n'+x['warning']+'\n'+'\n'.join(x['labels'][k]+' : '+v+(' • چند خوانش' if x['votes'][k]>1 else ' • تک‌خوانش؛ بررسی کنید') for k,v in x['values'].items()),None)
        return draft(uid,chat,'draft:'+key,m,'add:'+key+':open',True)
    if not action and not t and mode in ('گزارش روزانه','جستجوی صیادی'):return retry(chat,'لطفاً به‌جای فایل، عدد را به‌صورت متن بفرستید.')
    if t in ('/new','ثبت چک','➕ ثبت چک'):return draft(uid,chat,mode,m,'',False)
    if not action and (t.startswith(('تأیید جایگزینی','تأیید قطع','تأیید و ثبت چک')) or t==BACK):
        return retry(chat,'این درخواست منقضی شده است. از منوی فعلی انتخاب کنید.')
    if t==HOME:action='nav:home'
    if not action and t.startswith('=') and 1<len(t)<=121 and not mode:return listing(uid,chat,{'q':t[1:]})
    nav=action[4:] if action.startswith('nav:') else ''
    cb=bool(action)
    if nav in commands:t=commands[nav];cb=False
    elif not action:t=labels.get(t,t)
    next_mode=t if not cb and t in buttons[2]+['گزارش روزانه'] else None
    if mode!=next_mode:
        with db() as c:c.execute('update users set mode=? where id=? and chat=?',(next_mode,uid,chat))
    if active:views.pop(mode[6:],None)
    if t=='/cancel':return tell(chat,'عملیات متوقف شد.')
    if t=='/menu' or t.startswith('/start'):return panel(uid,chat,'home')
    section=nav if nav else (tabs.get(t) if not cb else None)
    if section in ('book','home','dates','search','account','reports'):
        return panel(uid,chat,section,m.get('message_id') if cb else None)
    if nav in ('star','recent','today'):
        return listing(uid,chat,{'star':dict(star=True,_label='نشان‌شده‌ها'),'recent':dict(sort='latest',_label='آخرین ثبت‌ها'),'today':dict(start=today(),end=today(),status=statuses[0],_label='سررسید امروز')}[nav])
    if not cb and t in ('/help','📖 راهنما','راهنما'):return tell(chat,'چک‌یار تیسا | راهنمای سریع\nدفتر چک ← نام چک ← مدیریت برای ویرایش، سوابق، تغییر وضعیت و حذف. بازیابی از حساب و راهنما ← زباله‌دان. سررسیدها ← پیگیری برای تعویق یا توقف. برای چک در انتظار یا برگشتی، در «مدیریت» روی «تمدید سررسید» یا «تعویض چک» بزنید. در تعویض مبلغ کمتر از مانده یعنی چک دیگری هم اضافه می‌شود. در پایان دلیل را بنویسید و تأیید کنید. تنظیم قالب چاپ در تنظیمات پنل است. دریافت رسید از گزارش‌ها ← رسیدهای تعویض.\nهمه گزینه‌ها در منوی پایین هستند. برای تایپ، نماد صفحه‌کلید کنار کادر پیام را بزنید. اگر متن دقیقاً هم‌نام دکمه ثبت است، ابتدای آن = بگذارید.\n/new ثبت چک با مبلغ ریالی و تاریخ شمسی\nتا تأیید نهایی چیزی ثبت نمی‌شود. هر مرحله ۱۵ دقیقه فرصت دارد. خروج به منو یا ارسال /cancel پیش‌نویس را لغو می‌کند.\n/cancel انصراف\n/menu منوی اصلی\n/backup پشتیبان‌گیری\nبرای جست‌وجو نام یا شماره چک را بفرستید. هنگام بازگردانی ابتدا در امنیت پنل مجوز بگیرید.')
    if not cb and t in ('پشتیبان‌گیری','پشتیبانگیری','/backup'):
        state='فعال' if zip_enabled(uid) else 'خاموش'
        return tell(chat,'پشتیبان‌گیری  •  ارسال خودکار: '+state+'\nفایل شامل اطلاعات و عکس‌های چک‌هاست و رمزگذاری شده است. تنظیم ارسال در پنل قرار دارد.',pad([btn('ساخت و دریافت بکاپ','vault:new','success')],[btn('بازگردانی نسخه قبلی','vault:list')],parent='nav:account'))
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
        if op not in ('show','pdf','pic','number'): return
        r = get(uid, cid)
        if not r:
            return tell(chat, "چک پیدا نشد.")
        if op=='number' and user(uid)['chat']==chat:
            return tell(chat,r['sayad'] or 'شناسه موجود نیست.',None)
        if op == "pdf":
            if quota('bill:'+uid,12,60):return tell(chat,'کمی بعد دوباره درخواست فاکتور بدهید.')
            data=pdf([r],uid)
            if user(uid)["chat"]==chat: return document(chat,"Tisa.pdf",data)
            return
        if op == "pic":
            with db(uid) as c:
                b = one(c, "select coalesce(preview,original) from pics where hash=?", r["pic"])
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
            + f"\nبانک: {r['bank'] or '—'}\nصیادی: {fa(r['sayad'])}\nصدور: {fa(r['issued'])} • {r['medium']} • {r['owner']}\nموبایل: {fa(r['phone'])}\nپروژه: {r['project']}\nواگذاری: {r['recipient']}\n{r['note']}",
            pad([btn('📄 فاکتور PDF','pdf:'+cid)]+([btn('🖼 تصویر','pic:'+cid,'success')] if r['pic'] else []),
                *([[btn('🔢 دریافت شناسه صیادی','number:'+cid)]] if r['sayad'] else []),
                [btn('مدیریت','manage:menu:'+cid)]+([btn('پیگیری','manage:delay:'+cid)] if r['status']==statuses[0] else []),[btn('دفتر چک','nav:book'),btn('جست‌وجو','nav:search')],parent=crumb or 'nav:book'),
        )
    if t == "قطع اتصال":
        key=remember(uid,chat,'unlink',True)
        return tell(chat,'با قطع اتصال، هشدار و گزارش روزانه متوقف می‌شوند. ادامه می‌دهید؟',pad([btn('انصراف','cancel:'+key),btn('تأیید قطع اتصال '+key[:4],'unlink:'+key,'danger')]))
    if t == 'گزارش روزانه':
        d=daily_pref(uid)
        state='فعال • '+fa(d['at']) if d and d['enabled'] else 'خاموش'
        return tell(chat,'گزارش روزانه: '+state+'\nبرای فعال‌سازی یا تغییر ساعت، زمان تهران را مثل ۰۸:۳۰ بفرستید. برای لغو بنویسید «خاموش». پیوست پشتیبان گزارش در پنل قابل تنظیم است.',pad([btn(fa(x),'clock:'+x) for x in ('08:00','12:00','18:00')],[btn('خاموش کردن گزارش','clock:off','danger')],parent='nav:reports',hint='ساعت تهران • نمونه ۰۸:۳۰'))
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
            return retry(chat,str(err))
        return tell(chat,'گزارش روزانه ساعت '+fa(norm(t))+' به وقت تهران فعال شد.')
    if t in buttons[2]:
        return tell(
            chat,
            "شناسه ۱۶ رقمی را بفرستید."
            if t == buttons[2][1]
            else "شماره چک، نام، موبایل یا پروژه را وارد کنید.",pad(parent="nav:search",hint="شناسه ۱۶ رقمی" if t==buttons[2][1] else "نام یا شماره چک"),
        )
    if t in kinds:
        f = {"kind": t}
    elif t in buttons[1]:
        f = {"time": "near" if t == buttons[1][0] else "late"}
    elif t not in buttons[3]:
        if not t or t.startswith('/') or len(t)>120: return tell(chat,'از منو انتخاب کنید یا عبارت کوتاه‌تری بنویسید.')
        if mode=='جستجوی صیادی' and not re.fullmatch('[0-9]{16}',norm(t)):
            with db() as c: c.execute('update users set mode=? where id=? and chat=?',(mode,uid,chat))
            return retry(chat,'شناسه باید دقیقاً ۱۶ رقم باشد. دوباره بفرستید.')
        f={'sayad' if mode=='جستجوی صیادی' else 'q':t}
    if t=='گزارش': return report(uid,chat)
    if t=='فاکتور PDF':
        if quota('bill:'+uid,12,60):return tell(chat,'کمی بعد دوباره درخواست فاکتور بدهید.')
        rs=rows(uid,{})
        if not rs: return tell(chat,'هنوز چکی ثبت نشده است.')
        data=pdf(rs,uid)
        if user(uid)['chat']==chat: return document(chat,'Tisa.pdf',data)
        return
    return listing(uid,chat,f)


def stamp(path):
    dt=datetime.fromtimestamp(int(path.stem.split('-')[-1])/1e9,ZoneInfo('Asia/Tehran'))
    return fa(jal(dt)+dt.strftime('  %H:%M:%S'))


def ship(uid,chat,path):
    with export_zip(uid,path) as stream:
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
            if quota('make:'+uid,4,60):return tell(chat,'کمی بعد دوباره برای بکاپ تلاش کنید.')
            return ship(uid,chat,backup(uid,notify=False))
        if action=='list' or action in ('list:1','list:2','list:3'):
            paths=archives(uid)[:3]
            if not paths: return tell(chat,'هنوز نسخه‌ای ندارید. ابتدا یک بکاپ بسازید.')
            page=min(int(action.partition(':')[2] or 1),(len(paths)+3)//4)
            start=(page-1)*4
            keys=[[btn(fa(i)+' • '+stamp(p),'vault:pick:'+remember(uid,chat,'pick',p))] for i,p in enumerate(paths[start:start+4],start+1)]
            if len(paths)>4:keys.append([btn(label,'vault:list:'+str(n)) for label,n in [('قبلی',page-1),('بعدی',page+1)] if 1<=n<=(len(paths)+3)//4])
            return tell(chat,'ابتدا از بخش امنیت پنل مجوز بازگردانی بگیرید. نسخه را از منوی پایین انتخاب کنید • ساعت تهران، جدیدترین در ابتدا. برای فایل قدیمی‌تر از پنل استفاده کنید.',pad(*keys,parent='nav:backup'))
        op,_,key=action.partition(':')
        if op not in ('pick','apply','stop'): return
        path=recall(uid,chat,'pick' if op=='pick' else 'apply',key)
        if not path or path not in archives(uid): return tell(chat,stale)
        views.pop(key,None)
        if op=='stop': return tell(chat,'بازگردانی لغو شد.')
        if op=='pick':
            token=remember(uid,chat,'apply',path)
            return tell(chat,'بازگردانی '+stamp(path)+'؟\nهمه چک‌ها، تصاویر و سوابق فعلی جایگزین می‌شوند. ابتدا یک نسخه ایمنی می‌سازیم. مهلت تأیید: ۹۰ ثانیه.',pad([btn('انصراف','vault:stop:'+token),btn('تأیید جایگزینی '+token[:4],'vault:apply:'+token,'danger')]))
        with db() as c:
            authorized=c.execute('delete from grants where uid=? and chat=? and until>?',(uid,chat,int(time.time()))).rowcount
        if not authorized:return tell(chat,'ابتدا در پنل ← امنیت، مجوز سه‌دقیقه‌ای بازگردانی را بگیرید و دوباره نسخه را انتخاب کنید.')
        with export_zip(uid,path) as source:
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
                    tell(chat,text,None)
                    mark('reported')
            if valid('delivered'):
                path=backup(uid,notify=False)
                if not valid('delivered'): continue
                ship(uid,chat,path)
                mark('delivered')
        except Exception as exc:
            log.error('Daily delivery failed: %s',type(exc).__name__)


def daily_loop():
    while True:
        try: report_tick(now())
        except Exception as exc: log.error('Daily scheduler: %s',type(exc).__name__)
        time.sleep(20)



def follow_tick(uid,chat,clock,cfg):
    ts=int(clock.timestamp());day=jal(clock);gap=cfg['gap']*3600
    with db(uid) as c:
        if cfg['enabled'] and clock.hour>=8:
            # Start at a full interval after the first observation, not at midnight.
            c.execute("""insert or ignore into follow select id,due,?,-1,0 from checks
                     where status=? and due<=? and alerts!=''""",(ts+gap,statuses[0],day))
        candidates=c.execute('''select checks.*,f.at,f.n from checks join follow f on f.cid=id
            where f.at>0 and f.at<=? and not f.muted and checks.status=? and checks.due=f.due and (f.n=0 or ?) order by f.at limit 30''',(ts,statuses[0],int(cfg['enabled']))).fetchall()
    for r in candidates:
        with db(uid) as c:
            c.execute('begin immediate')
            if not one(c,'select 1 from checks where id=? and rev=?',r['id'],r['rev']):continue
            if r['n']>=cfg['limit']:
                c.execute('update follow set at=0 where cid=? and n=?',(r['id'],r['n']));continue
            n=max(0,r['n'])+1
            nxt=ts+gap if cfg['enabled'] and n<cfg['limit'] and r['due']<=day else 0
            live=user(uid)
            if not live or live['chat']!=chat or not live['alerts']:break
            if not c.execute('update follow set n=?,at=? where cid=? and at=? and n=? and muted=0',(n,nxt,r['id'],r['at'],r['n'])).rowcount:continue
        try:
            text='⏰ نتیجه این چک چه شد؟\n'+line(r)+'\nبرای ثبت نتیجه از منوی پایین یا دفتر چک ← مدیریت استفاده کنید.'
            if live['mode']:tell(chat,text,None)
            else:
                keyboard41={'keyboard':[[{'text':'📌 تعیین نتیجه '+r['rev'][:16]}],[{'text':'🏠 خانه'}]],'resize_keyboard':True,'is_persistent':True}
                ctx=current.set((uid,chat))
                try:tell(chat,text,keyboard41)
                finally:current.reset(ctx)
        except Exception:
            with db(uid) as c:c.execute('update follow set n=?,at=? where cid=? and at=? and n=? and muted=0',(r['n'],ts+180,r['id'],nxt,n))
            raise
        if r['due']>day:
            with db(uid) as c:
                c.execute('delete from follow where cid=? and at=0 and n=? and muted=0',(r['id'],n))
                distance=(jd.date(*map(int,r['due'].split('/')))-jd.date(*map(int,day.split('/')))).days
                if distance in periods and one(c,'select 1 from checks where id=? and rev=?',r['id'],r['rev']):c.execute('insert or ignore into sent values(?,?,?)',(r['id'],r['due'],distance))
        time.sleep(1.1)

def pledge_tick(uid,chat,clock):
    day=jal(clock)
    with db(uid) as c:records=c.execute("select * from pledges where alarm=1 and returned='' and due<=? and notified!=?",(jal(clock+jd.timedelta(days=7)),day)).fetchall()
    for r in records:
        distance=day_number(r['due'])-day_number(day)
        if distance not in periods and (distance>0 or r['notified']>=r['due']):continue
        if user(uid)['chat']!=chat:return
        with db(uid) as c:
            if not c.execute('update pledges set notified=? where id=? and rev=? and notified=?',(day,r['id'],r['rev'],r['notified'])).rowcount:continue
        try:tell(chat,'موعد استرداد ضمانت • '+r['person']+' • '+fa(r['num'])+' • '+fa(r['due']),None)
        except Exception:
            with db(uid) as c:c.execute('update pledges set notified=? where id=? and notified=?',(r['notified'],r['id'],day))
            raise

def tick(task):
    with db() as c:
        selector = "schedule!='خاموش'" if task=='backup' else 'chat is not null and alerts=1'
        users = c.execute('select id,chat,alerts,schedule,last from users where '+selector).fetchall()
    ok=True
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
            elif u["alerts"] and u["chat"] and env("BOT_TOKEN"):
                clock=now();cfg=follow_config(uid)
                if silent(cfg,clock):continue
                if clock.hour<8:
                    follow_tick(uid,u['chat'],clock,cfg);continue
                pledge_tick(uid,u['chat'],clock)
                with db(uid) as con:
                    pending=[]
                    for d in sorted(periods):
                        due=jal(clock+jd.timedelta(days=d))
                        pending.extend((d,r) for r in con.execute("""select id,rev,due,kind,person,num,amount,status,alerts from checks
                            where status=? and due=? and instr(','||alerts||',',?)>0
                            and not exists(select 1 from follow where cid=checks.id and (muted=1 or (n=0 and at>0) or (checks.due=? and n>0)))
                            and not exists(select 1 from sent where cid=checks.id and sent.due=checks.due and period=?)""",(statuses[0],due,f',{d},',jal(clock),d)))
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
                            + line(r)+"\nبرای جزئیات، شماره چک را از خانه جست‌وجو کنید.",None,
                        )
                        c.execute("insert or ignore into sent values(?,?,?)", key)
                    time.sleep(1.1)
                follow_tick(uid,u['chat'],clock,cfg)
        except Exception as e:
            ok=False;log.error("%s failed for %s: %s", task, uid, type(e).__name__)
    return ok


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
                    if len(archives(u[0]))>3:
                        try:
                            with pool_lock(u[0]) as folder:prune_locked(u[0],folder)
                        except Exception:log.error('Backup validation failed; retention postponed')
                    if (home/(u[0]+'.db')).exists():
                        with db(u[0]) as c:sweep(c)
                last=time.time()
            push_tick()
        except Exception as e:log.error('Maintenance: %s',type(e).__name__)
        time.sleep(180)


if __name__ == "__main__":
    task = sys.argv[1]
    import monitor
    if task=='monitor':monitor.loop()
    if task=='backup':
        import threading
        import growth
        threading.Thread(target=growth.loop,daemon=True).start()
        threading.Thread(target=housekeeping,daemon=True).start()
    if task=='alerts' and env('BOT_TOKEN'):
        import threading
        threading.Thread(target=daily_loop,daemon=True).start()
    while True:
        try:
            if task == "bot":
                poll();monitor.beat(task)
            else:
                if task=='backup':
                    import showcase
                    try:showcase.purge()
                    except OSError:log.warning('Trial cleanup delayed')
                monitor.beat(task,tick(task))
                if task=="backup" and env("BOT_TOKEN"): drain()
                time.sleep(30)
        except Exception as e:
            monitor.beat(task,False);log.error("%s: %s", task, type(e).__name__)
            time.sleep(10)
