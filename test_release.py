from test_system import c,w,web,seed,post,pw,patch,io,zipfile
import json,unittest,time

class Release(unittest.TestCase):
    def setUp(self):
        w._chat_windows.clear()  # Each test is a separate virtual bot process.
        self.uid=c.ident()
        self.email=self.uid+'@example.org'
        with c.db() as db:
            db.execute('insert into users(id,email,chat) values(?,?,?)',(self.uid,self.email,779))
        self.event={'message_id':42,'from':{'id':779},'chat':{'id':779,'type':'private'}}
        stub=patch.object(w,'api');self.api=stub.start();self.addCleanup(stub.stop)
    def tearDown(self):
        with c.db() as db: db.execute('delete from users where id=?',(self.uid,))
    def msg(self,text):
        self.event['message_id']+=1
        w.handle({'message':dict(self.event,text=text)})
        return self.api.call_args.kwargs
    def tap(self,data):
        return self.msg(data)
    def menu(self,r):
        markup=json.loads(r['reply_markup'])
        self.assertNotIn('inline_keyboard',markup);self.assertTrue(markup['is_persistent'])
        return markup['keyboard']
    def test_duplicate(self):
        a=web.app.test_client();a.get('/signup')
        with patch.object(web,'sendmail') as mail:
            with a.session_transaction() as s:s['pending']=['old','signup']
            r=post(a,'/signup',email=' '+self.email.upper()+' ')
            self.assertEqual(r.location,'/login');self.assertIn('قبلاً ثبت شده',a.get('/login').text)
            self.assertFalse(mail.called)
            with a.session_transaction() as s: self.assertNotIn('pending',s)
            post(a,'/forgot',email=self.email);self.assertEqual(mail.call_count,1)
    def test_paging(self):
        for i in range(12):c.save(self.uid,seed(i))
        self.assertEqual(len(json.loads(self.msg('/menu')['reply_markup'])['keyboard']),3)
        self.api.reset_mock();r=self.msg('📥 دریافتی');self.assertEqual(self.api.call_count,1)
        self.assertIn('۶ چک',r['text']);n=self.menu(r)[-2][0]['text'];self.assertLessEqual(len(n.encode()),64)
        r=self.tap(n);self.assertEqual(self.api.call_args.args[0],'sendMessage');self.assertIn('۲ از ۲',r['text'])
        self.assertIsNone(w.recall(c.ident(),779,'page',next(k for k,v in w.views.items() if v[1]==self.uid and v[3]=='page')))
        self.assertIn('۱۲ چک',self.msg('سارا')['text'])
        self.msg('🔢 جستجوی صیادی');self.assertIn('۱۶ رقم',self.msg('123')['text'])
        self.assertIn('۱ چک',self.msg(c.fa(seed()['sayad']))['text'])
        r=self.msg('📊 گزارش');self.assertIn(c.money(6*9000000000000001),r['text']);self.assertIn('۶ چک',self.tap('📤 پرداختی')['text'])
        self.api.reset_mock();w.handle({'message':dict(self.event,chat={'id':779,'type':'group'},text='گزارش')});self.assertFalse(self.api.called)
    def test_clock_unlink(self):
        self.msg('🕘 گزارش روزانه');self.tap('۱۲:۰۰');self.assertEqual(c.daily_pref(self.uid)['at'],'12:00')
        self.msg('🕘 گزارش روزانه');self.tap('خاموش کردن گزارش');self.assertFalse(c.daily_pref(self.uid)['enabled'])
        options=self.menu(self.msg('🔌 قطع اتصال'))[0];self.tap(options[0]['text']);self.tap(options[1]['text']);self.assertEqual(c.user(self.uid)['chat'],779)
        self.tap(self.menu(self.msg('قطع اتصال'))[0][1]['text']);self.assertIsNone(c.user(self.uid)['chat'])
    def test_compact(self):
        uid=self.uid
        with c.db(uid) as db:
            db.executemany('insert into checks(id,num,person,project,kind,amount,status,due,issued,phone,sayad,recipient,rev,history) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',[(c.ident(),str(i),'کاربر '+str(i),'بهار',c.kinds[i%2],950000,c.statuses[0],c.today(),c.today(),'','','',c.ident(),'[]') for i in range(1500)])
            data={'owner':uid,'v':1,'checks':[dict(r) for r in db.execute('select * from checks order by rowid')],'sent':[]}
        buf=io.BytesIO();raw=json.dumps(data,ensure_ascii=False).encode()
        with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
            z.writestr('data.json',raw);z.writestr('signature',c.sign(raw))
        p=c.backup(uid);self.assertLess(p.stat().st_size,len(buf.getvalue()))
        print('1500 checks, no photos, old/new bytes:',len(buf.getvalue()),p.stat().st_size,flush=True)
        self.assertTrue(p.samefile(c.backup(uid)))
        c.restore(uid,p);self.assertEqual(len(c.rows(uid,{})),1500)
        self.msg('📥 دریافتی');self.assertEqual(self.api.call_count,1)
        print('750 incoming checks, first page API calls:',self.api.call_count,flush=True)
if __name__=='__main__': unittest.main(verbosity=2)
