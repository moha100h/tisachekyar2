from test_system import c,w,web,seed,post,pw,patch,io,zipfile
import unittest,json,os
class Pro(unittest.TestCase):
 def setUp(self):
    self.uid=c.ident();self.email=self.uid+'@example.com';self.a=web.app.test_client();self.a.get('/login')
    with c.db() as d:d.execute('insert into users(id,email,pw) values(?,?,?)',(self.uid,self.email,web.hashpw(pw)))
    self.assertEqual(post(self.a,'/login',email=self.email,password=pw).location,'/')
 def test_trash(self):
    uid=self.uid;buf=io.BytesIO();c.Image.new('RGB',(15,25)).save(buf,'PNG');img=buf.getvalue()
    cid=c.save(uid,seed(),extra=[img]);url='/photo/'+cid+'?extra='+c.digest(img)+'&download=1'
    self.assertEqual(self.a.get(url).data,img);post(self.a,'/mark/'+cid,on='1');self.assertEqual(len(c.rows(uid,dict(star='1'))),1)
    post(self.a,'/delete/'+cid,rev=c.get(uid,cid)['rev']);self.assertEqual(self.a.get(url).status_code,404);self.assertEqual(c.reminders(uid),[])
    p=c.backup(uid)
    with zipfile.ZipFile(p) as z:self.assertTrue(all(x.flag_bits & 1 for x in z.infolist()))
    c.restore(uid,p);post(self.a,'/bin',cid=cid);self.assertEqual(self.a.get(url).data,img)
    post(self.a,'/delete/'+cid,rev=c.get(uid,cid)['rev'])
    with c.db(uid) as d:
        d.execute('update trash set ts=ts-2592000');c.sweep(d);self.assertFalse(c.one(d,'select * from pics'))
 def test_sheet(self):
    f=seed();f['amount']='999999999999999999';f['note']='=2+2';f['num']='0004'
    def batch(records):return post(self.a,'/batch',key=c.ident(),items=json.dumps(records))
    self.assertFalse(batch([f,f]).is_json);self.assertEqual(c.rows(self.uid,{}),[])
    self.assertEqual(batch([f]).json['count'],1);data=self.a.get('/excel').data;rs=web.read_sheet(io.BytesIO(data));self.assertEqual(rs[0]['amount'],f['amount']);self.assertEqual(rs[0]['note'],f['note']);self.assertEqual(rs[0]['num'],'0004')
    with c.db(self.uid) as d:d.execute('delete from checks')
    self.assertEqual(post(self.a,'/batch',key=c.ident(),excel=(io.BytesIO(data),'t.xlsx')).json['count'],1)
 def test_otp(self):
    a=self.a
    with patch.object(web,'sendmail') as mail:
        post(a,'/security',op='code');code=mail.call_args.args[1];post(a,'/security',op='save',idle='5',otp_on='1',otp=code);post(a,'/logout');a.get('/login');self.assertEqual(post(a,'/login',password=pw,email=self.email).location,'/second');self.assertEqual(a.get('/security').location,'/login');self.assertEqual(post(a,'/second',otp=mail.call_args.args[1]).location,'/')
    self.assertEqual(a.get('/security').status_code,200)
    with c.db() as d:d.execute('update sessions set seen=seen-310 where uid=?',(self.uid,))
    self.assertEqual(a.get('/').location,'/login')
 def test_notifications(self):
    from py_vapid import Vapid
    Vapid.from_string(c.push_key()[0]);c.save(self.uid,seed());self.assertEqual(self.a.get('/alerts').status_code,200)
    for url in ['/batch','/security','/settings','/bin','/sw.js','/static/app.webmanifest']:
        res=self.a.get(url);self.assertEqual(res.status_code,200);res.close()
    post(self.a,'/filters',label='الف',q='42');self.assertIn('الف',self.a.get('/?page=ledger').text)
    post(self.a,'/security',op='all');self.assertEqual(self.a.get('/').location,'/login')
 def test_restore_proof(self):
    p=c.backup(self.uid);c.save(self.uid,seed());post(self.a,'/restore',agree='on',file=(io.BytesIO(p.read_bytes()),'old.zip'));self.assertEqual(len(c.rows(self.uid,{})),1)
if __name__=='__main__':unittest.main(verbosity=2)
