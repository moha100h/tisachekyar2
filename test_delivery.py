from test_system import c,w,web,seed,patch,post,pw
import test_pro
import unittest,json,io,zipfile
class Delivery(unittest.TestCase):
 setUp=test_pro.Pro.setUp
 def test_one_push(self):
    c.save(self.uid,seed());a=self.a
    sub=dict(endpoint='https://web.push.apple.com/demo',keys=dict(auth='test',p256dh='test'))
    self.assertTrue(post(a,'/push',sub=json.dumps(sub)).json['ok'])
    with patch.object(w,'now',return_value=c.now().replace(hour=10)),patch('pywebpush.webpush') as send:
        w.push_tick();w.push_tick();self.assertEqual(send.call_count,1)
    post(a,'/logout')
    with c.db() as d:self.assertFalse(c.one(d,'select * from pushes where uid=?',self.uid))
 def test_previous(self):
    u=self.uid;c.save(u,seed());raw=json.dumps(dict(owner=u,v=1,checks=[dict(r) for r in c.rows(u,{})],sent=[])).encode();b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:z.writestr('data.json',raw);z.writestr('signature',c.sign(raw))
    c.save(u,seed(1));c.restore(u,b);self.assertEqual(len(c.rows(u,{})),1)
 def test_bot_auth(self):
    with c.db() as d:d.execute('update users set chat=115 where id=?',(self.uid,))
    path=c.backup(self.uid,notify=False);c.save(self.uid,seed())
    with patch.object(w,'tell') as reply:
        w.vault(self.uid,115,'apply:'+w.remember(self.uid,115,'apply',path));self.assertEqual(len(c.rows(self.uid,{})),1)
        post(self.a,'/security',op='grant',proof=pw);w.vault(self.uid,115,'apply:'+w.remember(self.uid,115,'apply',path));self.assertFalse(c.rows(self.uid,{}))
if __name__=='__main__':unittest.main(verbosity=2)
