import unittest,json
from test_system import w,c,seed,patch
import test_release as tr
class Bottom(unittest.TestCase):
    setUp=tr.Release.setUp
    tearDown=tr.Release.tearDown
    menu=tr.Release.menu
    def msg(self,t):
        r=tr.Release.msg(self,t)
        if 'reply_markup' in r:
            self.menu(r);self.assertNotIn('callback_data',r['reply_markup'])
        return r
    def test_text(self):
        for t in ('/new','دریافتی','خودم','دیجیتال','۰۰۰۳','۵٬۰۰۰','گزارش روزانه','۱۴۰۵/۰۲/۰۱','۱۴۰۵/۰۳/۰۱','بدون شناسه صیادی','بدون موبایل','=انصراف','قطع اتصال','بدون تصویر','خاموش','تأیید و ثبت چک'):self.msg(t)
        if 'پذیرش هشدار' in self.api.call_args.kwargs['text']:self.msg('تأیید و ثبت چک')
        r=c.rows(self.uid,{})[0];self.assertEqual((r['person'],r['project'],r['note']),('گزارش روزانه','انصراف','قطع اتصال'))
    def test_old(self):
        self.msg('/new');mode=c.user(self.uid)['mode']
        w.handle({'callback_query':dict(id='1',data='nav:home',message=self.event)})
        self.assertEqual(self.api.call_args.args[0],'answerCallbackQuery');self.assertEqual(c.user(self.uid)['mode'],mode)
    def test_silent(self):
        self.msg('/new');key=(self.uid,779);before=w.menus[key]
        w.tell(779,'report');self.assertNotIn('reply_markup',self.api.call_args.kwargs);self.assertEqual(w.menus[key],before)
        self.assertIn('مالک',self.msg('دریافتی')['text'])
    def test_restore_pages(self):
        for i in range(6):c.save(self.uid,seed(i));c.backup(self.uid,notify=False)
        self.msg('/backup');r=self.msg('بازگردانی نسخه قبلی');self.assertEqual(len(self.menu(r)),6)
        self.assertEqual(len(self.menu(self.msg('بعدی'))),4)
    def test_interruption(self):
        self.msg('📊 گزارش‌ها');self.msg('🕘 گزارش روزانه');self.msg('۲۵:۷۰');self.msg('۱۸:۰۰');self.assertEqual(c.daily_pref(self.uid)['at'],'18:00')
        self.msg('/new');self.msg('پرداختی');mode=c.user(self.uid)['mode'];w.handle({'message':dict(self.event,text='پرداختی')});self.assertEqual(mode,c.user(self.uid)['mode'])
    def test_expired_unlink(self):
        r=self.msg('قطع اتصال');label=self.menu(r)[0][1]['text']
        with patch.object(w.time,'monotonic',return_value=w.time.monotonic()+100):self.msg(label)
        self.assertEqual(c.user(self.uid)['chat'],779)
