import test_release as base
from test_system import c,w,web,seed,post,patch
import unittest,io,os

class Vault(unittest.TestCase):
    setUp=base.Release.setUp
    tearDown=base.Release.tearDown
    msg=base.Release.msg
    tap=base.Release.tap
    menu=base.Release.menu
    def test_bot(self):
        uid=self.uid
        c.save(uid,seed(1))
        self.assertIn('پشتیبان',self.msg('🗂 پشتیبان‌گیری')['text'])
        self.tap('ساخت و دریافت بکاپ');self.assertEqual(self.api.call_args.args[0],'sendDocument')
        self.api.reset_mock();w.drain();self.api.assert_not_called()
        c.save(uid,seed(2))
        k=self.menu(self.tap('بازگردانی نسخه قبلی'))[0][0]['text']
        apply=self.menu(self.tap(k))[0][1]['text']
        self.assertIsNone(w.recall(c.ident(),779,'apply',next(k for k,v in w.views.items() if v[1]==uid and v[3]=='apply')))
        self.assertEqual(len(c.rows(uid,{})),2)
        with c.db() as d:d.execute('insert into grants values(?,?,?)',(uid,779,int(c.time.time())+180))
        self.assertIn('بازگردانی شد',self.tap(apply)['text'])
        self.assertEqual(len(c.rows(uid,{})),1)
        self.assertIn('منقضی',self.tap(apply)['text'])
        c.restore(uid,c.archives(uid)[0]);self.assertEqual(len(c.rows(uid,{})),2)
    def test_abort(self):
        c.save(self.uid,seed(1));path=c.backup(self.uid)
        def cmd():self.msg("/backup");return self.menu(self.tap(self.menu(self.tap('بازگردانی نسخه قبلی'))[0][0]['text']))[0]
        x,y=cmd();self.assertIn('لغو',self.tap(x['text'])['text']);self.assertIn('منقضی',self.tap(y['text'])['text'])
        with c.db() as d:d.execute('insert into grants values(?,?,?)',(self.uid,779,int(c.time.time())+180))
        x,y=cmd();path.write_bytes(b'broken');self.assertIn('کامل نشد',self.tap(y['text'])['text']);self.assertEqual(len(c.rows(self.uid,{})),1)
    def test_queue(self):
        uid=self.uid
        with c.db() as d:d.execute("update users set schedule='ساعتی',last=0 where id=?",(uid,))
        w.tick('backup');self.assertTrue(c.archives(uid))
        self.api.side_effect=RuntimeError('test');w.drain();self.api.side_effect=None
        with c.db() as d:
            self.assertEqual(c.one(d,'select tries from outbox where uid=?',uid)[0],1)
            d.execute('update outbox set due=0 where uid=?',(uid,))
        w.drain();self.assertEqual(self.api.call_args.kwargs['chat_id'],779)
        self.api.reset_mock();w.drain();self.api.assert_not_called()
        c.backup(uid)
        with c.db() as d:d.execute('update users set chat=null where id=?',(uid,))
        w.drain();self.api.assert_not_called()
    def test_panel(self):
        uid=self.uid;a=web.app.test_client()
        with a.session_transaction() as s:s.update(uid=uid,v=0,csrf='x',sid=uid)
        with c.db() as d:d.execute('insert into sessions values(?,?,?,?,?)',(uid,uid,'test',int(c.time.time()),0))
        post(a,'/delivery');self.assertFalse(c.zip_enabled(uid));c.backup(uid);w.drain();self.api.assert_not_called()
        post(a,'/delivery',send='on');self.assertTrue(c.zip_enabled(uid));r=post(a,'/backup');self.assertEqual(r.status_code,200);r.close();w.drain();self.assertEqual(self.api.call_args.args[0],'sendDocument')
    def test_upgrade(self):
        with c.db() as d:d.executescript('drop trigger discard_zip; drop trigger silence_zip; drop table outbox; drop table mute_zip; pragma user_version=23;')
        self.assertTrue(c.zip_enabled(self.uid));self.assertEqual(c.user(self.uid)['chat'],779)
if __name__=='__main__':unittest.main()
