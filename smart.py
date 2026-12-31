from core import *
import csv,subprocess,base64
from PIL import ImageFilter,ImageStat,ImageChops
from flask import request,render_template,g,abort,redirect,send_file,flash

names={'num':'شماره چک','sayad':'صیادی','amount':'مبلغ ریال','due':'سررسید','bank':'بانک'}
def extract(lines):
    found={};scores={};conflicts=set()
    def take(k,v):
        if k in found and found[k]!=v:conflicts.add(k)
        found[k]=v;scores[k]=max(0,min(99,int(conf)))
    for text,conf in lines:
        s=norm(text).replace('\u200c',' ').replace('٬',',');s=re.sub(r'(?<=\d)\s*([/,-])\s*(?=\d)',r'\1',s)
        for n in re.findall(r'(?<!\d)(?:\d{4}[ -]?){3}\d{4}(?!\d)',s):take('sayad',re.sub(r'\D','',n))
        for d in re.findall(r'(?<!\d)1[34]\d\d[/-]\d{1,2}[/-]\d{1,2}(?!\d)',s):
            if 'صدور' not in s:
                try:take('due',date(d))
                except ValueError:pass
        for b in re.findall(r'بانک\s+(ملی|ملت|تجارت|صادرات|سپه|مسکن|پاسارگاد|کشاورزی|رفاه|سامان|پارسیان|اقتصاد نوین|شهر|دی|سینا|کارآفرین|گردشگری|آینده|رسالت|مهر ایران|صنعت و معدن)',s):take('bank',b)
        for n in re.findall(r'(?:شماره(?: چک)?|سریال|cheque|check|serial|no\.)\s*[:#-]?\s*(\d{4,12})(?!\d)',s):take('num',n)
        if 'تومان' not in s and re.search('مبلغ|ریال|ريال|amount|rial',s):
            for a in re.findall(r'(?<![\d,/-])(?:\d{1,3}(?:,\d{3}){1,5}|\d{5,15})(?![\d,/-])',s):
                if int(a.replace(',','')):take('amount',a.replace(',',''))
    return {k:v for k,v in found.items() if k not in conflicts},scores

def scan(uid,raw):
    if quota('ocr:'+uid,12,60) or quota('ocr:all',45,60):raise ValueError('ظرفیت اسکن تکمیل است؛ یک دقیقه بعد دوباره تلاش کنید.')
    original=photo(raw);warning=[]
    with db(uid) as c:
        if one(c,'select 1 from pics where hash=?',digest(original)):warning.append('این تصویر قبلاً ذخیره شده است.')
    im=ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert('L');im.thumbnail((2600,2600));thumb=im.copy();thumb.thumbnail((600,600));w,h=thumb.size
    if h>w*1.2:im=im.transpose(Image.Transpose.ROTATE_270);thumb=thumb.transpose(Image.Transpose.ROTATE_270);w,h=thumb.size;warning.append('عکس عمودی است؛ جهت متن را کنترل کنید.')
    edge=ImageStat.Stat(thumb.crop((0,0,w,max(1,h//22)))).mean[0]
    if edge<165:
        box=thumb.filter(ImageFilter.MedianFilter(5)).point(lambda x:255 if x>edge+42 else 0).getbbox()
        if box and (box[2]-box[0])*(box[3]-box[1])>.4*w*h:
            im=im.crop(tuple(max(0,min(dim,round((x+(-6 if i<2 else 6))*dim/(w if i%2==0 else h)))) for i,(x,dim) in enumerate(zip(box,im.size*2))))
    im=ImageOps.autocontrast(im,cutoff=(0,1));small=im.copy();small.thumbnail((620,360))
    if ImageStat.Stat(small.filter(ImageFilter.FIND_EDGES)).mean[0]<10:warning.append('احتمال تاری یا کمبود جزئیات؛ تصویر را بررسی کنید.')
    def score(deg):
        v=list(small.rotate(deg,fillcolor=255).resize((1,small.height)).getdata());return sum((a-b)**2 for a,b in zip(v,v[1:]))
    angle=max(range(-8,9),key=score)
    if angle and score(angle)>score(0)*1.16:im=im.rotate(angle,Image.Resampling.BICUBIC,expand=True,fillcolor=255)
    buf=io.BytesIO();im.save(buf,'PNG',compress_level=1);lines={}
    try:
        with (home/'ocr.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            out=subprocess.run(['tesseract','stdin','stdout','-l','fas+eng','--psm','6','tsv'],input=buf.getvalue(),capture_output=True,timeout=14,env={'PATH':'/usr/bin:/bin','OMP_THREAD_LIMIT':'1'},check=True)
        for x in csv.DictReader(io.StringIO(out.stdout.decode()),delimiter='\t',quoting=csv.QUOTE_NONE):
            if x.get('text'):lines.setdefault((x['block_num'],x['par_num'],x['line_num']),[]).append((x['text'],float(x['conf'])))
    except (OSError,subprocess.SubprocessError):raise ValueError('اسکن در دسترس نیست یا مشغول است؛ دوباره تلاش کنید یا دستی ثبت کنید.')
    values,scores=extract([(' '.join(x for x,_ in a),sum(y for _,y in a)/len(a)) for a in lines.values()]);preview=io.BytesIO();im.thumbnail((840,500));im.save(preview,'WEBP',quality=84)
    if not values:warning.append('اطلاعات مطمئنی پیدا نشد؛ فرم را دستی کامل کنید.')
    return dict(values=values,labels=names,scores=scores,warning=' '.join(warning),preview=base64.b64encode(preview.getvalue()).decode())

categories=['ضمانت قرارداد','حسن انجام کار','امانی','تضمین تخلیه','تضمین اقساط','تضمین استخدام']
def bind(app):
    @app.post('/scan')
    def scan41():
        if not request.files.get('image'):abort(400)
        return scan(g.u['id'],request.files['image'].read())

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
