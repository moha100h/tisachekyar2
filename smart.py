from core import *
from flask import request,render_template,g,abort,redirect,send_file,flash
categories=['ضمانت قرارداد','حسن انجام کار','امانی','تضمین تخلیه','تضمین اقساط','تضمین استخدام']
def bind(app):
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
