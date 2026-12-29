import unittest,io,json,os
from pathlib import Path
import test_system as ts,test_release as tr
from test_system import c,w,seed,patch,post
def photo():
    b=io.BytesIO();c.Image.new("RGB",(100,60),"gray").save(b,"PNG");return b.getvalue()
from pypdf import PdfReader
class Ops(unittest.TestCase):
    setUp=tr.Release.setUp
    tearDown=tr.Release.tearDown
    msg=tr.Release.msg
    menu=tr.Release.menu
    def start(self):
        self.cid=c.save(self.uid,seed());label=self.menu(self.msg('دریافتی'))[0][0]['text'];self.msg(label)
    def confirm(self,r):
        text=self.menu(r)[0][0]['text'];assert text.startswith('تأیید نهایی'),r;return self.msg(text)
    def test_manage(self):
        self.start();self.msg('مدیریت');self.msg('واگذاری');self.msg('رضا');self.msg('امروز');self.confirm(self.msg('تحویل'))
        self.assertEqual(c.get(self.uid,self.cid)['recipient'],'رضا');self.msg('مشاهده چک');self.msg('مدیریت');self.msg('سوابق');self.assertIn('تحویل',self.api.call_args.kwargs['text'])
        self.confirm(self.msg('حذف'));self.assertIsNone(c.get(self.uid,self.cid));r=self.msg('زباله‌دان');self.confirm(self.msg(self.menu(r)[0][0]['text']));self.assertEqual(c.get(self.uid,self.cid)['recipient'],'رضا')
    def test_edit(self):
        self.start();self.msg('مدیریت');self.msg('✏️ ویرایش');self.msg('اصلاح طرف حساب');r=self.msg('غزل');self.msg('ذخیره تغییرات');self.assertEqual(c.get(self.uid,self.cid)['person'],'غزل')
        self.assertEqual(len(c.rows(self.uid,{})),1)
    def test_delay(self):
        self.start();self.msg('پیگیری');self.confirm(self.msg('یک ساعت بعد'));self.assertEqual(len(c.follow_list(self.uid)),1)
        self.msg('مشاهده چک');self.msg('مدیریت');self.msg('✅ وصول شد');self.msg('امروز');self.confirm(self.msg('بدون توضیح'));self.assertFalse(c.follow_list(self.uid));self.assertEqual(c.get(self.uid,self.cid)['status'],c.statuses[1])
    def test_follow(self):
        self.start();cfg=dict(c.follow_defaults,enabled=True,gap=1,limit=2);base=c.now().replace(hour=10)
        with patch.object(w,'tell') as reply,patch.object(w.time,'sleep'):
            for h in (0,1,1,2,3,4):w.follow_tick(self.uid,779,base+c.jd.timedelta(hours=h),cfg)
            self.assertEqual(reply.call_count,2)
        self.assertTrue(c.silent(cfg,base.replace(hour=23)));self.assertFalse(c.silent(cfg,base))
    def test_stop(self):
        self.start();c.snooze(self.uid,self.cid,'stop')
        with patch.object(w,'now',return_value=c.now().replace(hour=10)),patch.object(w,'tell') as sent:w.tick('alerts');sent.assert_not_called()
        self.assertRaises(ValueError,c.snooze,self.uid,self.cid,'custom','۱۴۰۰/۰۱/۰۸ ۱۲:۱۲')
    def test_receipt(self):
        cid=c.save(self.uid,seed(0,amount='100'));r=c.get(self.uid,cid)
        items=[(seed(2,amount='100'),None)]
        try:c.exchange(self.uid,cid,r['rev'],'reason',items)
        except c.Review as e:c.exchange(self.uid,cid,r['rev'],'reason',items,e.key)
        self.msg('📊 گزارش‌ها');r=self.msg('رسیدهای تعویض');m=self.msg(self.menu(r)[0][0]['text']);self.assertTrue(m['files']['document'][1].startswith(b'%PDF'))
    def test_stale(self):
        self.start();self.msg('مدیریت');r=self.msg('حذف');x=c.get(self.uid,self.cid);c.save(self.uid,dict(x,person='دیگر'),self.cid);self.assertIn('تغییر',self.confirm(r)['text']);self.assertTrue(c.get(self.uid,self.cid))

class Web(unittest.TestCase):
    setUp=ts.Test.setUp
    def test_review(self):
        f=seed(1,amount='500',sayad='',issued='۱۴۰۰/۰۱/۰۱',due='۱۴۰۰/۰۱/۰۱');c.save(self.uid,f,image=photo());f['image']=(io.BytesIO(photo()),'pic.png')
        a=post(self.client,'/check/new',**f);self.assertEqual(a.status_code,422);self.assertIn('تصویر',a.json['error']);self.assertIn('شماره، مبلغ',a.json['error']);self.assertIn('تعطیلی',a.json['error']);self.assertEqual(len(c.rows(self.uid,{})),1)
        f['image']=(io.BytesIO(photo()),'pic.png');self.assertEqual(post(self.client,'/check/new',ack=a.json['review'],**f).status_code,302)
        f.pop('image');f['amount']='5000';self.assertIn('میانگین',post(self.client,'/check/new',**f).json['error'])
    def test_exchange(self):
        uid=self.uid;cid=c.save(uid,seed(amount='500'),image=photo());r=c.get(uid,cid);url='/check/'+cid+'/swap';self.assertEqual(self.client.get(url).status_code,200)
        f={'row':['1','2'],'reason':'تقسیط','rev':r['rev']}
        for i in ('1','2'):
            for k,v in seed(int(i),amount='250').items():f[k+i]=v
        res=post(self.client,url,**f)
        if res.status_code==422:res=post(self.client,url,ack=res.json['review'],**f)
        self.assertTrue(res.json['url']);self.assertIsNone(c.get(uid,cid));self.assertEqual(sum(x['amount'] for x in c.rows(uid,{})),500)
        self.assertTrue(self.client.get('/exchanges/'+cid+'?pdf=1').data.startswith(b'%PDF'));self.assertIn('جایگزین',self.client.get('/exchanges/'+cid).text)
        self.assertRaises(ValueError,c.save,uid,seed());p=c.backup(uid);c.restore(uid,p)
        self.assertEqual(photo(),self.client.get('/exchanges/'+cid+'?pic='+r['pic']+'&download=1').data)
        child=c.rows(uid,{})[0];self.assertRaises(ValueError,c.save,uid,dict(child,amount='123'),child['id'])
        self.assertEqual(self.client.get('/exchanges/'+c.ident()).status_code,404)
    def test_abort(self):
        uid=self.uid;cid=c.save(uid,seed(amount='500'));rev=c.get(uid,cid)['rev']
        self.assertRaises(ValueError,c.exchange,uid,cid,rev,'test',[(seed(2,amount='450'),None)])
        self.assertEqual(c.rows(uid,{})[0]['id'],cid);self.assertEqual(len(c.rows(uid,{})),1)
    def test_pages(self):
        for path in ['/branding','/settings','/help','/exchanges','/alerts','/?page=reports']:self.assertEqual(self.client.get(path).status_code,200)
        self.assertEqual(post(self.client,'/branding',company='تیسا',size='A4',layout='portrait',color='#112233',design='formal',logo=(io.BytesIO(photo()),'pic.png')).status_code,302)
        self.assertEqual(self.client.get('/branding/logo').status_code,200);self.assertEqual(c.option(self.uid,'brand')['company'],'تیسا')
    def test_layouts(self):
        for i in range(5):c.save(self.uid,seed(i,amount='999999999999999999'))
        for style in ['formal','minimal','eco']:
            for paper in ['A4','A5']:
                for direction in ['portrait','landscape']:
                    c.setoption(self.uid,'brand',dict(company='گروه بازرگانی بهین',signature=True,color='#af8032',size=paper,layout=direction,design=style))
                    b=self.client.get('/invoice/pdf').data
                    doc=PdfReader(io.BytesIO(b));self.assertTrue(all(len(x.extract_text().strip())>45 for x in doc.pages));self.assertEqual(doc.pages[0].mediabox.width>doc.pages[0].mediabox.height,direction=='landscape')
                    if os.getenv('TEST_OUT'):Path(os.environ['TEST_OUT'],style+paper+direction+'.pdf').write_bytes(b)
    def test_renew(self):
        uid=self.uid;cid=c.save(uid,seed());r=c.get(uid,cid);c.snooze(uid,cid,'stop');new=c.jal(c.now()+c.jd.timedelta(days=15));url='/check/'+cid+'/renew';f=dict(rev=r['rev'],due=new,reason='تمدید طرفین')
        self.assertEqual(self.client.get(url).status_code,200)
        a=post(self.client,url,**f)
        if a.status_code==422:a=post(self.client,url,ack=a.json['review'],**f)
        newr=c.get(uid,cid);self.assertEqual((newr['due'],newr['sayad']),(new,r['sayad']));self.assertIn('تمدید',newr['history']);self.assertFalse(c.follow_list(uid))
    def test_isolated(self):
        uid=c.ident();cid=c.save(uid,seed());c.setoption(uid,'brand',dict(company='xyz-foreign-123'))
        for url in ['/check/'+cid+'/swap','/check/'+cid+'/delay','/check/'+cid+'/renew','/exchanges/'+cid,'/exchanges/'+cid+'?pdf=1']:
            self.assertEqual(self.client.get(url).status_code,404)
        self.assertNotIn('xyz-foreign-123',self.client.get('/branding').text);self.assertRaises(ValueError,c.snooze,self.uid,cid,'3')
    def test_migrate(self):
        cid=c.save(self.uid,seed())
        with c.db(self.uid) as con:con.executescript('drop trigger reset_follow;drop table options30;drop table follow;drop table exchanges;')
        self.assertEqual(c.get(self.uid,cid)['num'],seed()['num']);self.assertEqual(c.follow_list(self.uid),[])
if __name__=='__main__':unittest.main(verbosity=2)
