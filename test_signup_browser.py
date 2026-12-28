from test_system import c,web
from werkzeug.serving import make_server
from threading import Thread
from playwright.sync_api import sync_playwright
with c.db() as db:db.execute('insert into users(id,email) values(?,?)',(c.ident(),'old@example.org'))
server=make_server('127.0.0.1',0,web.app)
Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as pl:
    b=pl.chromium.launch(args=['--no-sandbox','--disable-dev-shm-usage'])
    p=b.new_page(viewport={'width':390,'height':850})
    p.goto(f'http://127.0.0.1:{server.server_port}/signup')
    p.fill('[name=email]','OLD@example.org');p.click('form button');p.wait_for_url('**/login')
    assert 'قبلاً ثبت شده' in p.locator('.notice').inner_text()
    p.evaluate('document.fonts.ready');p.screenshot(path='duplicate.png')
    p.click('a[href="/forgot"]');p.wait_for_url('**/forgot')
    print('PASS signup duplicate -> login notice -> recovery 390px')
    b.close()
server.shutdown()
