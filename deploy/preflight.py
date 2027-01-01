import os, smtplib, ssl, sys, tempfile, secrets, io
from pathlib import Path
from email_validator import validate_email
from PIL import Image

def check():
    e = os.environ
    validate_email(e['SMTP_FROM'],check_deliverability=False,allow_smtputf8=False)
    port=int(e['SMTP_PORT'])
    ctx=ssl.create_default_context()
    host=e['SMTP_HOST']
    with (smtplib.SMTP_SSL(host, port, timeout=20, context=ctx) if port==465 else smtplib.SMTP(host, port, timeout=20)) as server:
        if port!=465: server.starttls(context=ctx)
        if e['SMTP_USER']: server.login(e['SMTP_USER'],e['SMTP_PASS'])
    print('SMTP TLS and connection OK')
    if e.get('BOT_TOKEN'):
        import worker
        if not worker.api('getMe')['is_bot'] or worker.api('getWebhookInfo')['url']:
            raise RuntimeError('Bot unavailable or webhook enabled')
        print('Telegram identity and polling configuration OK')

def smoke():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(TISA_DATA=tmp,TISA_SECRET=secrets.token_hex(32))
        import app, core, worker
        with core.db() as conn:
            assert conn.execute('pragma integrity_check').fetchone()[0]=='ok'
        uid=core.ident()
        pic=io.BytesIO(); Image.new('RGB',(20,20)).save(pic,'PNG')
        core.save(uid,dict(kind=core.kinds[0],owner='خودم',medium='کاغذی',status=core.statuses[0],num='1',person='آزمایش',issued=core.today(),due=core.today(),amount='1000'),image=pic.getvalue())
        core.restore(uid,core.backup(uid))
        assert core.pdf(core.rows(uid,{})).startswith(b'%PDF')
        assert app.app.test_client().get('/login',base_url=os.environ['BASE_URL']).status_code==200
        client=app.app.test_client()
        for path in ('/', '/blog','/download','/download/calendar','/guide','/studio','/demo','/sitemap.xml','/robots.txt','/llms.txt','/tools','/tools/ras','/academy','/blog/cash-gap','/social/academy.jpg','/learn/accounting','/blog/weighted-date'):
            assert client.get(path,base_url=os.environ['BASE_URL']).status_code==200,path
        demo=client.get('/demo',base_url=os.environ['BASE_URL'])
        assert b'trialbar' in demo.data and b'/demo/check/new' in demo.data
        assert b'samplePrint' in demo.data
        err=client.get('/demo/missing-page',base_url=os.environ['BASE_URL'])
        assert err.status_code==404 and 'noindex' in err.headers['X-Robots-Tag']
        assert b'sitePanel' in client.get('/features',base_url=os.environ['BASE_URL']).data
        assert b'trialbar' not in client.get('/',base_url=os.environ['BASE_URL']).data
        assert 'noindex' in client.get('/studio',base_url=os.environ['BASE_URL']).headers['X-Robots-Tag']
        import monitor,smart,subprocess
        for name in ('pledges','monitor','hub','google_account','google_admin','mail_admin','welcome','identity_email','exchanges','swap','renew'):
            app.app.jinja_env.get_template(name+'.html')
        routes={r.rule for r in app.app.url_map.iter_rules()}
        assert {'/google/start','/google/manage','/google/callback','/exchanges','/check/<cid>/renew','/check/<cid>/swap'}<=routes
        assert 'v=422' in (core.root/'templates/base.html').read_text()
        print('SQLite, WebP, restore, PDF, exchange routes and login OK')

if __name__=='__main__':
    smoke()
    if '--offline' not in sys.argv:
        try: check()
        except Exception as error:
            sys.exit('Check SMTP settings or bot token, network and webhook: '+type(error).__name__)
