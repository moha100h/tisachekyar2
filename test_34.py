import unittest, json
from concurrent.futures import ThreadPoolExecutor
import test_system as t
from test_system import c,w,web,patch,seed,post

class Release34(unittest.TestCase):
    setUp=t.Test.setUp
    def test_large_totals(self):
        n=999999999999999999
        for i in range(12):c.save(self.uid,seed(i,kind=c.kinds[0],amount=str(n)))
        a=c.rows(self.uid,{},1)
        self.assertEqual(a[2],[12*n,0]);self.assertEqual(a[1],12)
        for key in ('person','project'):
            group=next(iter(c.directory(self.uid,key).values()))
            self.assertEqual(group['incoming'],12*n)
        self.assertIn(c.money(n*12),self.client.get('/').text)
    def test_latest_phone(self):
        for i,phone in enumerate(['09123456789','09999999999','']):c.save(self.uid,seed(i,phone=phone))
        self.assertEqual(c.directory(self.uid,'person')[seed()['person']]['phone'],'09999999999')
    def test_keys_survive(self):
        f=seed(sayad='',submission=c.ident());cid=c.save(self.uid,f);key=c.ident()
        with c.db(self.uid) as d:d.execute('insert into batches values(?)',(key,))
        p=c.backup(self.uid);c.restore(self.uid,p)
        self.assertEqual(c.save(self.uid,f),cid)
        self.assertEqual(len(c.rows(self.uid,{})),1)
        with c.db(self.uid) as d:self.assertFalse(d.execute('insert or ignore into batches values(?)',(key,)).rowcount)
    def test_archived_form(self):
        f=seed(submission=c.ident());cid=c.save(self.uid,f)
        self.assertTrue(c.to_trash(self.uid,cid,c.get(self.uid,cid)['rev']))
        with self.assertRaises(ValueError):c.save(self.uid,f)
        self.assertEqual(c.rows(self.uid,{}),[])
    def test_concurrent_quota(self):
        with ThreadPoolExecutor(4) as pool:
            r=list(pool.map(lambda _:c.quota(self.uid,3,60),range(10)))
        self.assertEqual(r.count(0),3)
        self.assertEqual(c.quota(c.ident(),3,60),0)
    def test_wait(self):
        with patch.object(c.time,'time',return_value=100000):
            self.assertEqual(c.quota('wait',1,30),0);self.assertEqual(c.quota('wait',1,30),30)
        with patch.object(c.time,'time',return_value=100030):self.assertEqual(c.quota('wait',1,30),0)
    def test_response(self):
        with patch.object(web,'quota',return_value=17):
            r=self.client.get('/invoice/pdf',headers={'X-Tisa':'1'})
            self.assertEqual(r.status_code,429);self.assertEqual(r.headers['Retry-After'],'17');self.assertIn('۱۷',r.json['error'])
        r=self.client.get('/');self.assertIn('no-store',r.headers['Cache-Control']);self.assertEqual(r.headers['X-Frame-Options'],'DENY')
    def test_bot_window(self):
        with patch.object(w.time,'monotonic',return_value=1111):
            for _ in range(90):self.assertTrue(w.allow_message(571))
            self.assertFalse(w.allow_message(571));self.assertTrue(w.allow_message(572))
        with patch.object(w.time,'monotonic',return_value=1142):self.assertTrue(w.allow_message(571))
    def test_simultaneous_save(self):
        f=seed(submission=c.ident(),sayad='');uid=self.uid
        with c.db(uid):pass
        with ThreadPoolExecutor(4) as pool:
            ids=list(pool.map(lambda _:c.save(uid,f),range(8)))
        self.assertEqual(len(set(ids)),1);self.assertEqual(len(c.rows(uid,{})),1)
    def test_cooldown(self):
        client=web.app.test_client();client.get('/signup');email=self.uid+'@sample.net'
        with patch.object(web,'sendmail') as sender:
            self.assertEqual(post(client,'/signup',email=email).location,'/verify')
            self.assertEqual(post(client,'/signup',email=email).status_code,429)
            self.assertEqual(sender.call_count,1)
    def test_search_equivalence(self):
        for i in range(43):c.save(self.uid,seed(i,person='علی' if i!=0 else 'رضا'))
        for filt in ({'q':'علي'},{'q':'علی','kind':c.kinds[1]},{'q':'۰۰۰','person':'علی'},{'q':'ندارد'}):
            full=c.rows(self.uid,filt);found,n,sums,page,last=c.rows(self.uid,filt,1)
            self.assertEqual(len(full),n);self.assertEqual(sum(sums),sum(x['amount'] for x in full))
            self.assertEqual([x['id'] for x in full[:40]],[x['id'] for x in found])
