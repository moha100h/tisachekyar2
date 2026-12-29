from test_system import c,seed,post,Test as Base
from test_30 import photo
import unittest,json
class Hub(unittest.TestCase):
    setUp=Base.setUp
    def test_guard(self):
        for i in (1,3,4):
            cid=c.save(self.uid,seed(i,status=c.statuses[i],recipient='تست'))
            r=c.get(self.uid,cid)
            self.assertNotIn(cid,self.client.get('/exchanges').text)
            for act in ('renew','swap'):
                res=post(self.client,'/check/'+cid+'/'+act,rev=r['rev'],reason='تست',due=c.today())
                self.assertGreaterEqual(res.status_code,300);self.assertEqual(r['rev'],c.get(self.uid,cid)['rev'])
    def test_renew_chain_restore(self):
        uid=self.uid;cid=c.save(uid,seed(0,amount='1200'),image=photo());r=c.get(uid,cid);url='/check/'+cid+'/renew'
        for i in (2,5):
            f=dict(reason='تمدید آزمایشی',due=c.jal(c.now()+c.jd.timedelta(days=i)),rev=c.get(uid,cid)['rev']);a=post(self.client,url,**f)
            if a.status_code==422:a=post(self.client,url,ack=a.json['review'],**f)
            self.assertEqual(a.status_code,200);self.assertEqual(c.get(uid,cid)['due'],f['due'])
            post(self.client,url,rev=r['rev'],reason='آزمون',due=c.jal(c.now()+c.jd.timedelta(days=15)));self.assertEqual(c.get(uid,cid)['due'],f['due'])
        self.assertEqual(self.client.get('/exchanges?tab=renew').text.count('تمدید آزمایشی'),2)
        for n,(item,qty) in enumerate([(cid,12),(None,1)]):
            if n:item=kids[0]['id']
            items=[(seed(j+1+n*12,amount='100'),None) for j in range(qty)]
            args=(uid,item,c.get(uid,item)['rev'],'تبدیل',items)
            try:kids=c.exchange(*args)
            except c.Review as e:kids=c.exchange(*args,e.key)
            self.assertRaises(ValueError,c.exchange,*args)
        c.restore(uid,c.backup(uid));self.assertEqual(sum(r['amount'] for r in c.rows(uid,{})),1200)
        self.assertEqual(self.client.get('/exchanges?tab=renew').text.count('تمدید آزمایشی'),2)
        self.assertIn('تعویض بعدی',self.client.get('/exchanges/'+cid).text);self.assertIn('مرحله قبل',self.client.get('/exchanges/'+item).text)
        self.assertIn(cid,self.client.get('/exchanges?tab=archive',query_string=None).text)
        self.assertEqual(self.client.get('/exchanges/'+cid+'?pic='+r['pic']+'&download=1').data,photo())
        with c.db(uid) as d:self.assertFalse(d.execute('pragma foreign_key_check').fetchall())
    def test_pages(self):
        for i in range(24):c.save(self.uid,seed(i))
        foreign=c.save(c.ident(),seed(50));body=self.client.get('/exchanges').text
        self.assertNotIn(foreign,body);self.assertEqual(body.count('data-check='),20);self.assertEqual(self.client.get('/exchanges?p=2').text.count('data-check='),4)
        self.assertEqual(self.client.get('/exchanges',query_string=dict(q=c.fa(seed(20)['sayad']))).text.count('data-check='),1)
del Base
