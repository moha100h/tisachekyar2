import unittest,test_30 as t
from test_system import w,c
class Bot33(unittest.TestCase):
    setUp=t.Ops.setUp
    tearDown=t.Ops.tearDown
    msg=t.Ops.msg
    menu=t.Ops.menu
    start=t.Ops.start
    def test_back(self):
        self.start()
        for cmd in ['/start','/menu','/cancel']:
            self.msg('دریافتی');self.msg(self.menu(self.msg('دریافتی'))[0][0]['text']);self.msg('مدیریت');self.msg('واگذاری');self.menu(self.msg(cmd));self.assertIsNone(c.user(self.uid)['mode']);self.assertFalse(c.get(self.uid,self.cid)['recipient'])
    def test_long(self):
        s='🧾'*4300
        w.tell(779,s,None);parts=[x.kwargs['text'] for x in self.api.call_args_list];assert ''.join(parts)==s and all(len(x.encode('utf-16-le'))<=8192 for x in parts)
