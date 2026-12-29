import unittest,os,json
import test_release as tr
from test_system import c,w,web,patch,seed
class Update(unittest.TestCase):
    setUp=tr.Release.setUp
    tearDown=tr.Release.tearDown
    msg=tr.Release.msg
    tap=tr.Release.tap
    menu=tr.Release.menu
    def test_menu(self):
        for tab in w.tabs:
            r=self.msg(tab);self.assertEqual(self.menu(r)[-1][-1]['text'],w.HOME)
        self.tap(w.HOME);self.assertEqual(self.api.call_args.args[0],'sendMessage')
        self.msg('🔎 جست‌وجو');self.assertIn('۱۶',self.tap('شناسه صیادی  •  ۱۶ رقم')['text']);self.assertEqual(c.user(self.uid)['mode'],'جستجوی صیادی')
        self.msg('📊 گزارش‌ها');self.tap('🕘 گزارش روزانه');self.msg('۱۳:۳۵');self.assertEqual(c.daily_pref(self.uid)['at'],'13:35')
        self.msg('⚙️ حساب و راهنما');self.assertIn('ساخت و دریافت',self.tap('🗂 پشتیبان‌گیری')['reply_markup'])
        self.tap(w.BACK);self.assertIn('/new',self.tap('📖 راهنمای ربات')['text'])
    def test_details(self):
        cid=c.save(self.uid,seed());c.save(self.uid,seed(2,status=c.statuses[1]))
        self.msg('📅 سررسیدها');r=self.tap('امروز');self.assertIn('۱ چک',r['text'])
        rows=self.menu(self.tap(self.menu(r)[0][0]['text']));self.assertEqual(self.tap(rows[1][0]['text'])['text'],seed()['sayad'])
        self.assertIn('۱ چک',self.tap(w.BACK)['text']);self.msg('📚 دفتر چک');self.assertIn('۲ چک',self.tap('آخرین ثبت‌ها')['text'])
        self.tap(w.BACK);self.assertIn('پیدا نشد',self.tap('⭐ نشان‌شده‌ها')['text'])
    def test_draft(self):
        r=self.msg('/new');key=self.menu(r)[0][0]['text'];mode=c.user(self.uid)['mode']
        for a in ('/backup','/help','📚 دفتر چک'):self.assertIn('/cancel',self.tap(a)['text'])
        self.assertEqual(c.user(self.uid)['mode'],mode);self.tap(key);self.assertNotEqual(c.user(self.uid)['mode'],mode)
    def test_address(self):
        for site,ok in [('https://192.0.2.1',False),('https://[2001:db8::1]',False),('https://tisa.example.org',True),('http://tisa.example.org',False),('http://localhost:9020',True)]:
            with patch.object(web,'base',site),web.app.test_request_context('/',base_url=site):
                self.assertEqual(not web.key_issue(),ok)
                if not ok:self.assertRaises(ValueError,web.credential,'create')
        with patch.object(web,'base','https://192.0.2.1'):
            self.assertNotIn('data-pass="get"',web.app.test_client().get('/login').text)
    def test_email(self):
        with web.app.test_request_context('/',headers={'User-Agent':'iPhone Safari/600'}),patch.dict(os.environ,SMTP_FROM='t@example.org',SMTP_HOST='example.org',SMTP_PORT='587'),patch.object(web.smtplib,'SMTP') as smtp:
            for mode in ('signup','security','forgot','device'):
                web.sendmail(self.email,'1405/10/08 12:35' if mode=='device' else '001234',mode)
                mail=smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
                for kind in ['plain','html']:
                    body=mail.get_body(preferencelist=(kind,)).get_content()
                    if mode=='device':
                        for token in ('iPhone','Safari','۱۲:۳۵','تهران','نشست'):self.assertIn(token,body)
                        self.assertNotIn('اعتبار کد',body)
                    else:self.assertIn('001234',body)
if __name__=='__main__':unittest.main()
