from core import *
import csv,subprocess,base64
from PIL import ImageFilter,ImageStat,ImageChops
from flask import request,render_template,g,abort,redirect,send_file,flash

names={'num':'شماره چک','sayad':'صیادی','amount':'مبلغ ریال','due':'سررسید','bank':'بانک'}
import math,unicodedata
from collections import defaultdict

def parse(lines):
    hits=defaultdict(dict)
    for text,conf in lines:
        s=''.join(ch for ch in unicodedata.normalize('NFKC',norm(text).replace('\u200c',' ')) if unicodedata.category(ch)!='Cf')
        s=' '.join(s.replace('٬',',').replace('،',',').replace('ي','ی').replace('ك','ک').split())
        s=re.sub(r'(?<=\d)\s*([/,-])\s*(?=\d)',r'\1',s)
        def take(k,v):
            if v:hits[k][v]=max(hits[k].get(v,0),min(99,int(conf)))
        if not re.search('کارت|شبا|حساب|card|iban',s):
            for n in re.finditer(r'(?<![0-9])(?:[0-9]{4}[ -]?){3}[0-9]{4}(?![0-9])',s):
                if re.search(r'\d[ -]$',s[:n.start()]) or re.match(r'[ -]\d',s[n.end():]):continue
                v=re.sub(r'\D','',n.group());
                if len(set(v))>1:take('sayad',v)
        for d in re.findall(r'(?<!\d)1[34]\d\d[./-]\d{1,2}[./-]\d{1,2}(?!\d)',s):
            if not re.search('صدور|تولد|افتتاح|چاپ|issue',s):
                try:take('due',date(d.replace('.','/')))
                except ValueError:pass
        for b in re.findall(r'بانک\s+(ملی|ملت|تجارت|صادرات|سپه|مسکن|پاسارگاد|کشاورزی|رفاه|سامان|پارسیان|اقتصاد نوین|شهر|دی|سینا|کارآفرین|گردشگری|آینده|رسالت|مهر ایران|صنعت و معدن|پست بانک|توسعه تعاون|توسعه صادرات|سرمایه|خاورمیانه|ایران زمین|گردشگری|قرض الحسنه مهر ایران|قرض الحسنه رسالت)(?![آ-ی])',s):take('bank',b)
        tag=r'(?:شماره\s*چک|سریال(?: چک)?|cheque|check|serial|no\.)'
        if not re.search('حساب|تلفن|کارت|شبا|شعبه|موبایل|ملی|صیاد|پیگیری|account',s):
            for n in re.findall(tag+r'\s*[:#-]?\s*([0-9]{4,12})(?![\d/,-])',s):take('num',n)
            for n in re.findall(r'(?<![\d/,-])([0-9]{4,12})\s*[:#]?\s*'+tag,s):take('num',n)
            
        if not re.search('تومان|تومن|toman|شماره|سریال|صیاد|حساب|کارت|check|serial',s) and re.search('مبلغ|ریال|amount|rial',s):
            for a in re.findall(r'(?<![\d,./-])(?:[0-9]{1,3}(?:[, ][0-9]{3}){1,5}|[0-9]{4,15})(?![\d,./-])',s):
                v=re.sub('[, ]','',a)
                if 0<int(v)<10**18:take('amount',str(int(v)))
    return hits

def extract(lines):
    hits=parse(lines);values={k:next(iter(h)) for k,h in hits.items() if len(h)==1}
    return values,{k:hits[k][v] for k,v in values.items()}

def rectify(im):
    # Estimate four corners only for a light sheet against a darker border.
    small=im.copy();small.thumbnail((220,220));w,h=small.size
    if min(w,h)<50:return im,False
    px=small.load();border=[px[i,j] for i in range(w) for j in (0,h-1)]+[px[i,j] for j in range(h) for i in (0,w-1)]
    bg=sorted(border)[len(border)*3//4];light=ImageStat.Stat(small).extrema[0][1]
    if light-bg<55:return im,False
    mask=small.point(lambda v:255 if v>bg+(light-bg)*.55 else 0).filter(ImageFilter.MedianFilter(5));p=mask.load()
    pts=[(i,j) for i in range(w) for j in range(h) if p[i,j]]
    if len(pts)<.13*w*h:return im,False
    corners=[max(pts,key=lambda q:a*q[0]+b*q[1]) for a,b in [(-1,-1),(1,-1),(1,1),(-1,1)]]
    if len(set(corners))!=4:return im,False
    cx=sum(x for x,y in corners)/4;cy=sum(y for x,y in corners)/4
    q=[((cx+(x-cx)*1.065)*im.width/w,(cy+(y-cy)*1.065)*im.height/h) for x,y in corners]
    a,b,c,d=q;u,v,r,t=[math.dist(q[i],q[(i+1)%4]) for i in range(4)]
    if min(u,v,r,t)<80 or not (.6<u/r<1.65 and .6<v/t<1.65):return im,False
    W,H=round(max(u,r)),round(max(v,t))
    if W*H>6000000 or not 1.35<max(W,H)/min(W,H)<4.5:return im,False
    x1,y1=b[0]-c[0],b[1]-c[1];x2,y2=d[0]-c[0],d[1]-c[1];det=x1*y2-x2*y1
    if abs(det)<.55*W*H:return im,False
    X,Y=a[0]-b[0]+c[0]-d[0],a[1]-b[1]+c[1]-d[1]
    g=(X*y2-Y*x2)/det;k=(x1*Y-y1*X)/det
    if min(1+g,1+k,1+g+k)<.4:return im,False
    coeff=tuple(z for i in range(2) for z in (((1+g)*b[i]-a[i])/W,((1+k)*d[i]-a[i])/H,a[i]))+(g/W,k/H)
    return im.transform((W,H),Image.Transform.PERSPECTIVE,coeff,Image.Resampling.BICUBIC,fillcolor=255),True

def normalize(im):
    # Divide by smoothly varying paper brightness; limit noise amplification.
    s=im.resize((max(2,im.width//24),max(2,im.height//24)),Image.Resampling.BOX)
    bg=s.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(1.3)).resize(im.size,Image.Resampling.BILINEAR)
    diff=ImageChops.subtract(bg,im)
    return ImageOps.invert(ImageOps.autocontrast(diff,cutoff=(0,.05))).filter(ImageFilter.UnsharpMask(1.1,105,4))

def straighten(im):
    small=im.copy();small.thumbnail((640,450));small=normalize(small).point(lambda x:0 if x<150 else 255)
    def score(deg):
        img=small.rotate(deg,expand=True,fillcolor=255);v=list(img.resize((1,img.height),Image.Resampling.BOX).getdata());return sum((a-b)**2 for a,b in zip(v,v[1:]))
    angle=max(range(-20,21),key=score)
    angle=max((angle+i/4 for i in range(-3,4)),key=score)
    if angle and score(angle)>score(0)*1.22:return im.rotate(angle,Image.Resampling.BICUBIC,expand=True,fillcolor=255)
    return im

from functools import lru_cache
from PIL import ImageDraw,ImageFont

def glyphs(ink):
    cols=ink.getprojection()[0];start=None
    for i,on in enumerate(cols+[0]):
        if on and start is None:start=i
        if not on and start is not None:
            piece=ink.crop((start,0,i,ink.height));start=None;piece=piece.crop(piece.getbbox())
            if piece.height>=ink.height*.19:yield piece

def shape(g):
    return g.resize((22,32),Image.Resampling.LANCZOS)

@lru_cache(maxsize=1)
def templates412():
    patterns=[]
    for name in ('Regular','Bold'):
        font=ImageFont.truetype(str(root/'static'/('Vazirmatn-'+name+'.ttf')),66)
        for i,symbol in enumerate('۰۱۲۳۴۵۶۷۸۹'):
            tile=Image.new('L',(100,130));ImageDraw.Draw(tile).text((15,10),symbol,255,font=font);tile=tile.crop(tile.getbbox())
            patterns.append((i,shape(tile),tile.width/tile.height))
    return patterns

def verify_digits(frame,row):
    # Independent shape check: can veto a suggestion, never synthesize an ID.
    x,y,w,h=(int(row[k]) for k in ('left','top','width','height'))
    if h<16 or not 4<w/h<25:return True
    ink=ImageOps.invert(ImageOps.autocontrast(frame.crop((x,y,x+w,y+h)))).point(lambda p:255 if p>=135 else 0)
    digits=list(glyphs(ink))
    if len(digits)!=16:return True
    for expected,piece in zip(norm(row['text']),digits):
        scores={};img=shape(piece)
        for n,template,ratio in templates412():
            diff=ImageStat.Stat(ImageChops.difference(img,template)).mean[0]+min(35,abs(ratio-piece.width/piece.height)*35)
            scores[n]=min(scores.get(n,999),diff)
        best=min(scores.values())
        if best<41 and scores[int(expected)]>best+18:return False
    return True

def ocr(im,mode,lang,deadline,veto):
    buf=io.BytesIO();im.save(buf,'PNG',compress_level=1);lines={}
    left=deadline-time.monotonic()
    if left<.45:return []
    out=subprocess.run(['tesseract','stdin','stdout','-l',lang,'--psm',str(mode),'tsv'],input=buf.getvalue(),capture_output=True,timeout=min(left,8),env={'PATH':'/usr/bin:/bin','OMP_THREAD_LIMIT':'1'},check=True)
    for x in csv.DictReader(io.StringIO(out.stdout.decode()),delimiter='\t',quoting=csv.QUOTE_NONE):
        if re.fullmatch('[۰-۹]{16}',x.get('text') or '') and not verify_digits(im,x):veto.add('sayad')
        if x.get('text'):lines.setdefault((x['block_num'],x['par_num'],x['line_num']),[]).append((x['text'],float(x['conf'])))
    return [(' '.join(x for x,_ in a),sum(y for _,y in a)/len(a)) for a in lines.values()]

def scan(uid,raw,target='',manual=False):
    if target and target not in names:raise ValueError('نوع فیلد معتبر نیست.')
    if quota('ocr:'+uid,12,60) or quota('ocr:all',45,60):raise ValueError('ظرفیت اسکن تکمیل است؛ یک دقیقه بعد دوباره تلاش کنید.')
    try:
        with (home/'ocr.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            return process(uid,raw,target,manual)
    except BlockingIOError:raise ValueError('اسکن دیگری در حال اجراست؛ چند ثانیه بعد دوباره تلاش کنید.')
    except FileNotFoundError:raise ValueError('موتور خواندن متن نصب نیست؛ با مدیر سامانه تماس بگیرید.')
    except (OSError,subprocess.SubprocessError):raise ValueError('اسکن در دسترس نیست؛ دوباره تلاش کنید یا دستی ثبت کنید.')

def process(uid,raw,target,manual):
    original=photo(raw);warning=[];deadline=time.monotonic()+18
    with db(uid) as c:
        if one(c,'select 1 from pics where hash=?',digest(original)):warning.append('این تصویر قبلاً ذخیره شده است.')
    with Image.open(io.BytesIO(raw)) as src:
        src.thumbnail((2500,2500),Image.Resampling.LANCZOS,reducing_gap=2)
        im=ImageOps.exif_transpose(src)
        if im.has_transparency_data:
            layer=im.convert('RGBA');im=Image.new('L',layer.size,255);im.paste(layer.convert('L'),mask=layer.getchannel('A'))
        else:im=im.convert('L')
    if min(im.size)<14:raise ValueError('تصویر بسیار کوچک است. عکس را از نزدیک بگیرید.')
    if not manual and not target:
        im,warped=rectify(im)
        if warped:warning.append('قاب چک اصلاح شد؛ کامل بودن لبه‌ها را بررسی کنید.')
    if im.height>im.width*1.15 and not manual:im=im.transpose(Image.Transpose.ROTATE_270)
    if not manual:
        ink=im.point(lambda p:255 if p<195 else 0).getbbox()
        if ink and ink[2]-ink[0]>=300 and ink[3]-ink[1]>=120 and (ink[2]-ink[0])*(ink[3]-ink[1])<im.width*im.height*.55:
            im=im.crop((max(0,ink[0]-48),max(0,ink[1]-48),min(im.width,ink[2]+48),min(im.height,ink[3]+48)))
    thumb=im.copy();thumb.thumbnail((600,400));stat=ImageStat.Stat(thumb)
    if stat.stddev[0]<2:
        warning.append('تصویر تقریباً یکنواخت است؛ نور و فوکوس را بررسی کنید.')
    elif stat.mean[0]<90:warning.append('نور کم است؛ ارقام را کنترل کنید.')
    if max(src.size)<800 and not target:warning.append('وضوح پایین است؛ عکس نزدیک‌تر کمک می‌کند.')
    scale=min(3,(1150 if target else 1500)/max(im.size))
    if scale>1:im=im.resize(tuple(round(v*scale) for v in im.size),Image.Resampling.LANCZOS)
    im=straighten(im);im.thumbnail((2400,1800));im=ImageOps.autocontrast(im,cutoff=(0,1))
    groups=defaultdict(lambda:defaultdict(list));passes=0;best=-1;preview=im;veto=set()
    def read(frame,mode,lang):
        nonlocal best,preview,passes
        if time.monotonic()>=deadline-.5:return 0
        try:lines=ocr(frame,mode,lang,deadline,veto)
        except subprocess.TimeoutExpired:return 0
        passes+=1;hits=parse(lines)
        if target:
            hits={target:hits.get(target,{})}
            if target!='bank':
                for text,conf in lines:
                    t=norm(text).strip().replace('٬',',').replace('،',',')
                    if target=='due' and re.fullmatch(r'1[34]\d{2}[./-]\d{1,2}[./-]\d{1,2}',t):
                        try:hits[target][date(t.replace('.','/'))]=int(conf)
                        except ValueError:pass
                    if target=='num' and re.fullmatch(r'\d{4,12}',t):hits[target][t]=int(conf)
                    if target=='amount' and re.fullmatch(r'(?:\d{1,3}(?:[, ]\d{3}){1,5}|\d{1,18})',t):
                        v=int(re.sub('[, ]','',t))
                        if v:hits[target][str(v)]=int(conf)
        for key,options in hits.items():
            for val,confidence in options.items():groups[key][val].append(max(0,min(99,confidence)))
        quality=sum(bool(o) for o in hits.values())
        if quality>best:best=quality;preview=frame
        return quality
    if stat.stddev[0]>=2:
        a=read(im,7 if target else 6,'fas+eng')
        if not manual and a<2:
            rotated=im.transpose(Image.Transpose.ROTATE_180)
            if read(rotated,6,'fas+eng')>a:im=rotated
        enhanced=normalize(im)
        read(enhanced,7 if target else 11,'eng+fas')
        if target or len(groups)<5 or any(len(cs)==1 for k in ('sayad','amount','due') for cs in groups.get(k,{}).values()):
            read(enhanced.point(lambda v:255 if v>165 else 0),7 if target else 6,'fas+eng')
        if not target and 'num' not in groups:read(im,11,'eng')
        if not manual and not groups and not target:
            for orient in (Image.Transpose.ROTATE_90,Image.Transpose.ROTATE_270):
                if read(im.transpose(orient),6,'fas+eng')>=2:break
    if not passes and stat.stddev[0]>=2:raise ValueError('خواندن تصویر طول کشید؛ عکس را نزدیک‌تر و بدون حاشیه بگیرید.')
    values={};scores={};votes={};conflicts=[]
    for k,options in groups.items():
        if k in veto or len(options)!=1:conflicts.append(k);continue
        v,cs=next(iter(options.items()));values[k]=v;scores[k]=max(cs);votes[k]=len(cs)
    if conflicts:warning.append('خوانش متفاوت؛ دستی بررسی کنید: '+'، '.join(names[k] for k in conflicts)+' .')
    if not values:warning.append('موردی خوانده نشد؛ محدودهٔ نوشته را انتخاب کنید یا دستی وارد کنید.')
    buf=io.BytesIO();preview=preview.copy();preview.thumbnail((1100,650));preview.save(buf,'WEBP',quality=90)
    return dict(values=values,labels=names,scores=scores,votes=votes,conflicts=conflicts,passes=passes,warning=' '.join(warning),preview=base64.b64encode(buf.getvalue()).decode())

categories=['ضمانت قرارداد','حسن انجام کار','امانی','تضمین تخلیه','تضمین اقساط','تضمین استخدام']
def bind(app):
    @app.post('/scan')
    def scan41():
        if not request.files.get('image'):abort(400)
        return scan(g.u['id'],request.files['image'].read(12582913),request.form.get('field',''),request.form.get('manual')=='1')

    @app.route('/pledges',methods=['GET','POST'])
    def pledges():
        uid=g.u['id'];f=request.form
        if request.method=='POST':
            pid=f.get('id','');ret=f.get('op')=='return';file=request.files.get('proof');blob=photo(file.read()) if file else None
            if not re.fullmatch('[a-f0-9]{32}',pid):abort(400)
            with db(uid) as c:
                c.execute('begin immediate');r=one(c,'select * from pledges where id=?',pid)
                if (r and (r['returned'] or r['rev']!=f.get('rev'))) or (not r and (ret or f.get('rev'))):raise ValueError('وضعیت سند تغییر کرده است.')
                pic=store_photo(c,blob) if blob else None
                if ret:
                    day=date(f.get('changed',''))
                    if not r['issued']<=day<=today():raise ValueError('تاریخ استرداد باید بین تحویل و امروز باشد.')
                    c.execute('update pledges set returned=?,receipt=?,rev=? where id=?',(day,pic,ident(),pid))
                else:
                    day=date(f.get('issued',''));due=date(f.get('due',''));amount=re.sub('[,٬ ]','',norm(f.get('amount','')))
                    items=[f.get(k,'').strip() for k in ['num','kind','person','contract','reason']]
                    if not all(items[:3]) or items[1] not in categories or any(len(x)>160 for x in items) or day>due or day>today() or not re.fullmatch('[0-9]{1,18}',amount) or not int(amount):raise ValueError('شماره، طرف قرارداد، مبلغ و ترتیب تاریخ‌ها را بررسی کنید.')
                    items[0]=norm(items[0]);pic=pic or (r['pic'] if r else None)
                    if r:c.execute('delete from pledges where id=?',(pid,))
                    try:c.execute('insert into pledges values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(pid,*items,int(amount),day,due,pic,'',None,int('alarm' in f),r['notified'] if r and r['due']==due else '',ident()))
                    except sqlite3.IntegrityError:raise ValueError('این چک برای همین شخص فعال است.')
                    if r:clean(c)
            audit(uid,'استرداد ضمانت' if ret else 'ثبت یا اصلاح ضمانت',pid);flash('استرداد ثبت شد.' if ret else 'ضمانت ذخیره شد.');return redirect('/pledges')
        with db(uid) as c:
            q=norm(request.args.get('q',''))[:100];page=max(1,request.args.get('p',1,type=int));page=min(page,100000)
            records=c.execute("select * from pledges where instr(norm(num||' '||person||' '||contract),?) order by returned!='',due,id limit 31 offset ?",(q,(page-1)*30)).fetchall()
            row=one(c,"select * from pledges where id=? and returned=''",request.args.get('edit',''))
        return render_template('pledges.html',page='pledges',records=records[:30],more=len(records)>30,q=q,n=page,r=row or {},categories=categories)
    @app.get('/pledges/<pid>/<what>')
    def proof41(pid,what):
        with db(g.u['id']) as c:
            row=one(c,'select * from pledges where id=?',pid)
            if not row or what not in ('pic','receipt') or not row[what]:abort(404)
            b=one(c,'select original from pics where hash=?',row[what])[0]
        return send_file(io.BytesIO(b),mimetype='image/webp')
