import os, tempfile, io, zipfile, unittest, re
from unittest.mock import patch, Mock
from pathlib import Path

sandbox = tempfile.TemporaryDirectory()
os.environ.update(
    TISA_DATA=sandbox.name,
    TISA_SECRET="only-used-by-tests",
    BASE_URL="",
    BOT_TOKEN="mock",
    GOOGLE_ID="",
    GOOGLE_SECRET="",
    PREVIEW="0",
)
import app as web, core as c, worker as w
from PIL import Image
from pypdf import PdfReader
from datetime import timedelta

web.app.testing = True
pw = "Test_password_72"


def post(client, path, **f):
    with client.session_transaction() as s:
        csrf = s["csrf"]
    result = client.post(path, data=dict(f, csrf=csrf))
    result.request.close()
    result.request.environ["wsgi.input"].close()
    return result


def seed(i=0, **kw):
    d = dict(
        num="000" + str(i),
        sayad=str(1000000000000000 + i),
        person="سارا راد",
        phone="09121234567",
        project="بهار",
        status=c.statuses[0],
        owner="مشتری",
        medium="کاغذی",
        kind=c.kinds[i % 2],
        issued=c.today(),
        due=c.today(),
        amount="۹٬۰۰۰٬۰۰۰٬۰۰۰٬۰۰۰٬۰۰۱",
        a7="1",
        a3="1",
        a1="1",
        a0="1",
    )
    d.update(kw)
    return d


def photo():
    im = Image.effect_noise((1200, 670), 20)
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


class Test(unittest.TestCase):
    def setUp(self):
        remote = patch('requests.post')
        self.addCleanup(remote.stop)
        web._identity = (0,None)
        self.getme = remote.start()
        self.getme.return_value.json.return_value = {'result':dict(is_bot=True, username='FixtureTisaBot')}
        self.uid = c.ident()
        self.client = web.app.test_client()
        with c.db() as db:
            db.execute(
                "insert into users(id,email) values(?,?)",
                (self.uid, self.uid + "@example.org"),
            )
        with self.client.session_transaction() as s:
            s.update(uid=self.uid,v=0,csrf='test',sid=self.uid)
        with c.db() as d:d.execute('insert into sessions values(?,?,?,?,?)',(self.uid,self.uid,'test',int(c.time.time()),0))

    def test_repeat_and_stale(self):
        uid = self.uid
        f = seed(submission=c.ident(), sayad="")
        cid = c.save(uid, f)
        assert c.save(uid, f) == cid and len(c.rows(uid, {})) == 1
        r = c.get(uid, cid)
        c.save(uid, dict(f, rev=r["rev"], amount="800"), cid)
        with self.assertRaises(ValueError):
            c.save(uid, dict(f, rev=r["rev"], amount="1000"), cid)
        assert post(self.client, "/delete/" + cid, rev=r["rev"]).status_code == 409
        assert c.get(uid, cid)["amount"] == 800

    def test_order_and_legacy_history(self):
        uid = self.uid
        cid = c.save(uid, seed(1, amount="20", due=c.jal(c.now() + timedelta(days=3))))
        c.save(uid, seed(2, amount="50"))
        for sort, value in [
            ("latest", 50),
            ("low", 20),
            ("high", 50),
            ("far", 20),
            ("", 50),
        ]:
            assert c.rows(uid, {"sort": sort})[0]["amount"] == value
        with c.db(uid) as db:
            db.execute(
                "update checks set history=? where id=?",
                (c.json.dumps([[c.stamp(), c.statuses[0], ""]]), cid),
            )
        assert self.client.get("/check/" + cid).status_code == 200
        r = c.get(uid, cid)
        post(
            self.client,
            "/check/" + cid + "/status",
            rev=r["rev"],
            status=c.statuses[2],
            changed=c.today(),
            reason="بررسی تاریخچه",
        )
        obj = c.get(uid, cid)
        assert c.json.loads(obj["history"])[-1][3] == "بررسی تاریخچه"
        assert obj["alerts"] == r["alerts"]

    def test_date_limits(self):
        self.assertEqual(c.date('۱۴۰۳-۱۲-۳۰'),'1403/12/30')
        self.assertEqual(c.date('١٤٠٤/١/١'),'1404/01/01')
        for text in ['1404/12/30','1404/7/31','1404/-1/1','14_04/01/01']:
            with self.assertRaises(ValueError): c.date(text)
        with self.assertRaises(ValueError): c.rows(self.uid,dict(start='1404/02/01',end='1404/01/01'))

    def test_accounting_bounds(self):
        for i in range(12): c.save(self.uid,seed(i,amount='۹۹۹٬۹۹۹٬۹۹۹٬۹۹۹٬۹۹۹٬۹۹۹'))
        rs=c.rows(self.uid,{})
        self.assertEqual(sum(x['amount'] for x in rs),11999999999999999988)
        self.assertIn(c.fa('11,999,999,999,999,999,988'),self.client.get('/?page=reports').get_data(as_text=True))
        with self.assertRaises(ValueError): c.save(self.uid,seed(23,amount='1'+'0'*18))

    def test_schedule_limits(self):
        for schedule,seconds in [('روزانه',86400),('هفتگی',604800)]:
            with c.db() as db: db.execute('update users set schedule=?,last=? where id=?',(schedule,100000,self.uid))
            with patch.object(w,'backup') as b, patch.object(w.time,'time',return_value=100000+seconds-1) as clock:
                w.tick('backup')
                self.assertNotIn((self.uid,),[x.args for x in b.call_args_list]); clock.return_value+=1
                w.tick('backup');w.tick('backup')
                self.assertEqual([x.args for x in b.call_args_list].count((self.uid,)),1)

    def test_archive_retention_cli(self):
        import subprocess,sys
        c.save(self.uid,seed())
        for i in range(14): path=c.backup(self.uid)
        self.assertEqual(len(c.archives(self.uid)),12)
        c.save(self.uid,seed(1))
        subprocess.run([sys.executable,'restore_cli.py',self.uid+'@example.org',str(path)],input='RESTORE\n',text=True,capture_output=True,check=True)
        self.assertEqual(len(c.rows(self.uid,{})),1)

    def test_daily(self):
        uid=self.uid
        with c.db() as db: db.execute('update users set chat=328,alerts=0 where id=?',(uid,))
        def msg(t):w.handle({'message':{'from':{'id':328},'chat':{'id':328,'type':'private'},'text':t}})
        with patch.object(w,'tell'):
            msg('گزارش روزانه'); msg('۲۵:۷۱'); assert not c.daily_pref(uid)
            msg('۰۹:۴۵'); assert c.daily_pref(uid)['at']=='09:45'
        post(self.client,'/daily',hour='09:45',enabled='on',archive='on')
        c.save(uid,seed())
        at=c.now().replace(hour=9,minute=45)
        sent=[]
        def doc(chat,name,data):sent.append(data.read())
        with patch.object(w,'tell') as tell,patch.object(w,'document',side_effect=doc):
            w.report_tick(at-timedelta(minutes=1));assert not tell.called
            w.report_tick(at);w.report_tick(at);assert tell.call_count==1 and len(sent)==1
            assert c.money(9000000000000001) in tell.call_args.args[1]
            w.report_tick(at+timedelta(days=1,hours=2));assert len(sent)==2
            msg('گزارش روزانه');msg('خاموش');assert not c.daily_pref(uid)['enabled']
        c.restore(uid,io.BytesIO(sent[0]));assert len(c.rows(uid,{}))==1
        post(self.client,'/unlink');assert not c.daily_pref(uid)

    def test_daily_retry(self):
        uid=self.uid
        with c.db() as db: db.execute('update users set chat=329,alerts=0 where id=?',(uid,))
        c.configure_daily(uid,329,'00:00',True,True)
        with patch.object(w,'tell') as tell,patch.object(w,'document',side_effect=[RuntimeError(),True]) as docs:
            w.report_tick(c.now());w.report_tick(c.now());w.report_tick(c.now())
            assert tell.call_count==1 and docs.call_count==2
        post(self.client,'/unlink')

    def test_mail_html(self):
        with web.app.app_context(),patch.dict(os.environ,SMTP_FROM='sample@example.org',SMTP_HOST='example.org',SMTP_PORT='587'),patch.object(web.smtplib,'SMTP') as smtp:
            for mode,title in [('signup','تأیید حساب'),('forgot','بازیابی رمز')]:
                web.sendmail('user@example.org','000019',mode)
                mail=smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
                assert title in mail['Subject']
                for part in ['html','plain']:
                    content=mail.get_body(preferencelist=(part,)).get_content()
                    assert title in content and '000019' in content and '۱۰ دقیقه' in content

    def test_pages_lookup(self):
        uid=self.uid
        for i in range(41):c.save(uid,seed(i))
        rs,count,totals,n,pages=c.rows(uid,{},2)
        assert count==41 and len(rs)==1 and pages==2 and sum(totals)==41*9000000000000001
        assert self.client.get('/?page=ledger&n=2').text.count('tr data-id=')==1
        assert len(c.rows(uid,{'q':'سارا'}))==41
        r=c.get(uid,rs[0]['id']);c.save(uid,dict(r,person='مينا'),r['id']);assert len(c.rows(uid,{'q':'مینا'}))==1
        assert self.client.get('/practice').status_code==404
        body=self.client.get('/check/new',headers={'X-Tisa-Fragment':'1'}).text
        assert 'data-save=' in body and 'id="tour"' not in body and '<header>' not in body
        assert 'تمرین' not in self.client.get('/').text
        assert len(c.rows(uid,{}))==41

    def test_auth(self):
        a = web.app.test_client()
        email = "tisa@example.org"
        a.get("/signup")
        for path in ["/signup", "/forgot"]:
            with patch.object(web, "sendmail") as mail:
                assert post(a, path, email=email).location == "/verify"
                code = mail.call_args.args[1]
            assert (
                post(a, "/verify", code="xxxxxx", password=pw, confirm=pw).location
                == "/verify"
            )
            new = pw + path
            assert (
                post(a, "/verify", code=code, password=new, confirm=new).location
                == "/login"
            )
            a.get("/login")
            assert post(a, "/login", email=email, password=new).location == "/"
            if path == "/signup":
                assert 'data-auto' in a.get('/').text
                assert post(a,'/tour/done').json['done']
                assert 'data-auto' not in a.get('/').text
                post(a, "/logout")
                a.get("/login")
        assert (
            post(a, "/password", current=new, password=pw, confirm=pw).location
            == "/login"
        )
        a.get("/login")
        assert post(a, "/login", email=email, password=pw).location == "/"

    def test_google_callback_mock(self):
        a = web.app.test_client()
        google = Mock()
        google.authorize_access_token.return_value = {
            "userinfo": dict(email="g@example.org", email_verified=True, sub="subject")
        }
        with patch.object(web, "google", google):
            assert a.get("/google/callback").location == "/"
            assert "data-auto" in a.get("/").text
            assert b"g@example.org" in a.get("/").data

    def test_routes_status_search(self):
        a = self.client
        for path in ["/", "/check/new", "/settings"]:
            assert a.get(path).status_code == 200
        url = post(a, "/check/new", **seed()).location
        cid = url.split("/")[-1]
        assert a.get(url).status_code == a.get(url + "/edit").status_code == 200
        for i, status in enumerate(c.statuses[1:]):
            r = c.get(self.uid, cid)
            f = seed(status=status, recipient="نوید", rev=r["rev"])
            assert post(a, url + "/edit", **f).location == url
        for k, v in [
            ("num", "۰۰۰۰"),
            ("sayad", seed()["sayad"]),
            ("q", "سارا"),
            ("q", "۰۹۱۲۱۲۳۴۵۶۷"),
            ("project", "بهار"),
            ("recipient", "نوید"),
            ("start", c.today()),
            ("end", c.today()),
        ]:
            assert cid.encode() in a.get("/", query_string={k: v}).data
        assert cid.encode() not in a.get("/?q=other").data
        r = c.get(self.uid, cid)
        assert len(c.json.loads(r["history"])) == 5 and r["amount"] == 9000000000000001
        assert post(a, "/delete/" + cid, rev=r["rev"]).status_code == 302 and not c.get(
            self.uid, cid
        )

    def test_validate(self):
        for kw in [
            dict(amount="0"),
            dict(issued="1402/12/30"),
            dict(due="1300/02/01"),
            dict(status="واگذارشده"),
            dict(sayad="123"),
        ]:
            with self.assertRaises(ValueError):
                c.save(self.uid, seed(**kw))
        cid = c.save(self.uid, seed())
        with self.assertRaises(ValueError):
            c.save(self.uid, seed())
        with self.assertRaises(ValueError):
            c.save(self.uid, seed(rev="stale"), cid)
        assert c.date("۱۳۹۹/۱۲/۳۰") == "1399/12/30"

    def test_photo_and_separation(self):
        a = self.client
        b = photo()
        url = post(a, "/check/new", **seed(), image=(io.BytesIO(b), "a.png")).location
        cid = url.split("/")[-1]
        p = "/photo/" + cid
        prev = a.get(p).data
        print("Original bytes, preview bytes:", len(b), len(prev))
        assert (
            len(prev) < len(b)
            and Image.open(io.BytesIO(prev)).format == "WEBP"
            and a.get(p + "?download=1").data == b
        )
        archive = c.backup(self.uid)
        other = c.ident()
        with c.db() as db:
            db.execute(
                "insert into users(id,email) values(?,?)", (other, "other@example.org")
            )
        with a.session_transaction() as s:
            s["uid"] = other;s['sid']=other
        with c.db() as d:d.execute('insert into sessions values(?,?,?,?,?)',(other,other,'test',int(c.time.time()),0))
        for path in [
            url,
            p,
            p + "?download=1",
            url + "/edit",
            "/archive/" + archive.name,
        ]:
            assert a.get(path).status_code == 404
        assert cid.encode() not in a.get("/").data and not c.rows(other, {"id": cid})
        with self.assertRaises(ValueError):
            c.restore(other, archive)

    def test_pdf(self):
        cid = c.save(self.uid, seed(0, status=c.statuses[-1], recipient="رضا"))
        for i in range(1, 36):
            c.save(self.uid, seed(i, person="نیما", project="پاییز"))
        for args in (
            {"id": cid},
            {"kind": "پرداختی"},
            {"kind": "دریافتی"},
            {"person": "سارا راد"},
            {"recipient": "رضا"},
            {"project": "پاییز"},
            {},
        ):
            b = self.client.get("/invoice/pdf", query_string=args).data
            doc = PdfReader(io.BytesIO(b))
            assert all(len(p.extract_text().strip()) > 45 for p in doc.pages)
            print("PDF", args.keys(), len(doc.pages))
            if not args:
                assert len(doc.pages) > 1
                if os.getenv("TEST_OUT"):
                    Path(os.getenv("TEST_OUT"), "many.pdf").write_bytes(b)

    def test_guide_and_bot_failure(self):
        a = self.client
        assert 'data-auto' not in a.get('/').text
        assert a.post('/tour/done').status_code == 400
        self.getme.side_effect = __import__('requests').Timeout()
        post(a,'/pair')
        page = a.get('/settings').text
        assert '/start ' in page and 'https://t.me/' not in page
        assert '/start ' not in a.get('/settings').text

    def test_bot(self):
        a = self.client
        r = post(a, "/pair")
        page = a.get(r.location).text
        token = re.search(r"/start ([\w-]+)", page)[1]
        assert 'https://t.me/FixtureTisaBot?start=' + token in page
        cid = c.save(self.uid, seed(), image=photo())
        event = {"from": {"id": 91}, "chat": {"type": "private", "id": 91}}
        with patch.object(w, "api") as api, patch.object(w.time, "sleep"):
            for t in [
                "/start " + token,
                "دریافتی",
                "جستجوی صیادی",
                seed()["sayad"],
                "گزارش",
                "فاکتور PDF",
            ]:
                w.handle({"message": dict(event, text=t)})
                if t.startswith('/start '):
                    assert 'باز کردن ربات در تلگرام' in a.get('/settings').text
            assert c.user(self.uid)["chat"] == 91 and api.call_args.kwargs["files"][
                "document"
            ][1].startswith(b"%PDF")
            w.handle({'message':dict(event,text='دریافتی')})
            import json
            label=json.loads(api.call_args.kwargs['reply_markup'])['keyboard'][0][0]['text']
            w.handle({'message':dict(event,text=label)})
            assert 'جزئیات' in api.call_args.kwargs['text']
            for op in ['🖼 تصویر','📄 فاکتور PDF']:
                api.reset_mock()
                w.handle({'message':dict(event,text=op)})
                assert api.call_args.args[0] == 'sendDocument'
            post(a, "/unlink")
            assert not c.user(self.uid)["chat"]

    def test_reminders(self):
        with c.db() as db:
            db.execute("update users set chat=81 where id=?", (self.uid,))
        for i, d in enumerate([0, 1, 3, 7, 4]):
            c.save(self.uid, seed(i, due=c.jal(c.now() + timedelta(days=d))))
        with (
            patch.object(w, "now", return_value=c.now().replace(hour=9)),
            patch.object(w, "tell") as tell,
            patch.object(w.time, "sleep"),
        ):
            w.tick("alerts")
            w.tick("alerts")
            assert tell.call_count == 4

    def test_backup(self):
        a = self.client
        uid = self.uid
        b = photo()
        c.save(uid, seed(), image=b)
        c.save(uid, seed(1), image=b)
        post(a, "/settings", schedule="ساعتی", name="کاوه")
        assert not c.user(uid)["alerts"]
        w.tick("backup")
        w.tick("backup")
        assert len(c.archives(uid)) == 1
        with c.db() as db:
            db.execute("update users set last=last-3601 where id=?", (uid,))
        w.tick("backup")
        assert len(c.archives(uid)) == 2
        archive = c.archives(uid)[0]
        assert len(zipfile.ZipFile(archive).namelist()) == 3
        c.save(uid, seed(2))
        assert len(c.rows(uid, {})) == 3
        with self.assertRaises(ValueError):
            c.restore(uid, io.BytesIO(archive.read_bytes()[:-50]))
        assert len(c.rows(uid, {})) == 3
        with c.db() as d:d.execute('update users set pw=? where id=?',(web.hashpw(pw),uid))
        post(
            a, "/restore", proof=pw,agree="on", file=(io.BytesIO(archive.read_bytes()), "b.zip")
        )
        assert len(c.rows(uid, {})) == 2
        with c.db(uid) as db:
            assert c.one(db, "select original from pics")[0] == b


if __name__ == "__main__":
    unittest.main(verbosity=2)
