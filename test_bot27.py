import test_release as tr
from test_system import c,w,patch,io
import unittest
class Wizard(unittest.TestCase):
 setUp=tr.Release.setUp
 tearDown=tr.Release.tearDown
 menu=tr.Release.menu
 def msg(self,t):
    self.event['message_id']+=1
    return tr.Release.msg(self,t)
 def tap(self,pos=0,n=0):
    return tr.Release.tap(self,self.menu(self.api.call_args.kwargs)[pos][n]['callback_data'])
 def begin(self):
    self.msg('/new');self.tap(0,1);self.tap();self.tap();self.msg('۰۰۲');self.assertIn('مثبت',self.msg('0')['text']);self.msg('۱٬۲۰۰');self.msg('باران');self.tap();self.assertIn('صدور',self.msg('۱۳۸۸/۰۱/۰۱')['text']);self.tap()
 def test_create(self):
    self.begin()
    for _ in range(6):self.tap()
    self.assertFalse(c.rows(self.uid,{}));self.tap(3);r=self.msg('3456');self.assertIn('۳٬۴۵۶',r['text']);key=self.menu(r)[0][0]['callback_data'];self.tap();tr.Release.tap(self,key)
    rs=c.rows(self.uid,{});self.assertEqual(len(rs),1);self.assertEqual(rs[0]['amount'],3456);self.assertEqual(rs[0]['kind'],c.kinds[1]);self.assertTrue(rs[0]['alerts'])
 def test_picture(self):
    self.begin();self.assertIn('۱۶',self.msg('123')['text']);self.msg('1'*16);self.msg('09123000000');self.msg('بهار');self.msg('یادداشت');self.event['message_id']+=1
    w.handle({'message':dict(self.event,photo=[{'file_id':'abc'}])});self.tap(0,1)
    b=io.BytesIO();c.Image.new('RGB',(50,20)).save(b,'PNG')
    with patch.object(w,'fetch_photo',return_value=b.getvalue()):self.tap()
    r=c.rows(self.uid,{})[0];self.assertEqual(r['pic'],c.digest(b.getvalue()));self.assertFalse(r['alerts']);self.assertEqual(r['project'],'بهار')
 def test_cancel(self):
    self.msg('➕ ثبت چک');self.tap();self.tap(-1,0);self.tap(-1);self.assertFalse(c.user(self.uid)['mode']);self.msg('/new');self.msg('/cancel');self.assertFalse(c.user(self.uid)['mode']);self.assertIn('/new',self.msg('📖 راهنما')['text'])
 def test_fast(self):
    self.begin();self.tap(1);self.tap();self.tap();self.assertEqual(len(c.rows(self.uid,{})),1)
 def test_expiry(self):
    self.msg('/new');key=c.user(self.uid)['mode'][6:];w.views.pop(key);self.assertIn('فعال نیست',self.tap()['text']);self.msg('/new');self.assertNotEqual(c.user(self.uid)['mode'][6:],key)
if __name__=='__main__':unittest.main()
